"""Golden Lab: auditable evaluation of pre-event binary predictions.

This module evaluates supplied records; it does not fit a model, validate
provider rights, certify data provenance, or issue instructions to wager.
"""
from datetime import datetime, timezone
from math import isfinite, log

SPORTS = {"football", "nba", "nfl", "nhl", "mlb", "tennis", "table_tennis"}
MIN_SAMPLE = 200  # Initial reporting threshold, not a guarantee of predictive quality.
MAX_QUOTE_AGE_SECONDS = 24 * 3600


def _timestamp(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field}: fecha ISO 8601 con zona horaria requerida.")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.utcoffset() is None:
            raise ValueError()
        return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError(f"{field}: fecha ISO 8601 con zona horaria inválida.") from None


def _number(value, field, low, high):
    if type(value) not in {int, float}:
        raise ValueError(f"{field}: número inválido.")
    if not low <= value <= high or not isfinite(value):
        raise ValueError(f"{field}: valor fuera de rango.")
    return float(value)


def _label(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 150:
        raise ValueError(f"{field}: identificador obligatorio.")
    return value.strip()


def _logloss(p, y):
    p = min(max(p, 1e-15), 1 - 1e-15)
    return -(y * log(p) + (1 - y) * log(1 - p))


def _market_probability(odds, selection):
    # A complete 2- or 3-outcome market from ONE source and timestamp.
    # No mixing of alternative lines/bookmakers, and no treatment of pushes.
    if not isinstance(odds, list) or len(odds) not in (2, 3):
        raise ValueError("market_odds: mercado completo de 2 o 3 resultados requerido.")
    if type(selection) is not int or not 0 <= selection < len(odds):
        raise ValueError("selection_index: índice inválido.")
    prices = [_number(x, "Cuota decimal", 1.000001, 10000) for x in odds]
    implied = [1 / price for price in prices]
    return implied[selection] / sum(implied)


def evaluate_signal_history(records, *, sport, market, model_version, as_of):
    """Evaluate a single sport/market/model using supplied chronological records.

    Each event appears once. A model fit cutoff, forecast, event start, result
    observation and odds observation are required. The caller is responsible for
    truthful timestamps, correct settlement and same-line complete market odds.
    Voids/pushes are not scored as binary losses. No live predictions are emitted.
    """
    if not isinstance(sport, str) or sport not in SPORTS:
        raise ValueError("Deporte no admitido.")
    market = _label(market, "market")
    version = _label(model_version, "model_version")
    cutoff = _timestamp(as_of, "as_of")
    if not isinstance(records, list) or not 1 <= len(records) <= 10000:
        raise ValueError("Se requieren de 1 a 10.000 registros.")
    seen = set()
    evaluated = []
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Cada registro debe ser un objeto.")
        key = _label(row.get("event_id"), "event_id")
        if key in seen:
            raise ValueError("Evento duplicado: no inflar la muestra.")
        seen.add(key)
        source = _label(row.get("source"), "source")
        p = _number(row.get("probability"), "probability", 0, 1)
        y = row.get("outcome")
        if type(y) is not int or y not in {0, 1}:
            raise ValueError("Solo resultados binarios liquidados 0/1; excluir push/void.")
        trained = _timestamp(row.get("trained_until"), "trained_until")
        forecast = _timestamp(row.get("forecast_at"), "forecast_at")
        start = _timestamp(row.get("event_start"), "event_start")
        resolved = _timestamp(row.get("result_observed_at"), "result_observed_at")
        observed = _timestamp(row.get("odds_observed_at"), "odds_observed_at")
        if not trained < forecast < start < resolved <= cutoff:
            raise ValueError("Secuencia temporal inválida o posible fuga de información.")
        if observed > forecast:
            raise ValueError("Cuota observada después del pronóstico.")
        if (forecast - observed).total_seconds() > MAX_QUOTE_AGE_SECONDS:
            raise ValueError("Instantánea de cuotas demasiado antigua para esta evaluación.")
        market_p = _market_probability(row.get("market_odds"),
                                               row.get("selection_index"))
        evaluated.append((forecast, p, y, market_p, source))
    evaluated.sort(key=lambda row: row[0])
    n = len(evaluated)
    model_brier = sum((p - y) ** 2 for _, p, y, _, _ in evaluated) / n
    market_brier = sum((m - y) ** 2 for _, _, y, m, _ in evaluated) / n
    model_logloss = sum(_logloss(p, y) for _, p, y, _, _ in evaluated) / n
    market_logloss = sum(_logloss(m, y) for _, _, y, m, _ in evaluated) / n
    buckets = [[] for _ in range(10)]
    for _, p, y, _, _ in evaluated:
        buckets[min(9, int(p * 10))].append((p, y))
    calibration = [
        {"lower": i / 10, "upper": (i + 1) / 10, "n": len(bucket),
         "mean_probability": sum(p for p, _ in bucket) / len(bucket),
         "observed_frequency": sum(y for _, y in bucket) / len(bucket)}
        for i, bucket in enumerate(buckets) if bucket
    ]
    return {
        "sport": sport, "market": market, "model_version": version,
        "samples": n, "first_forecast": evaluated[0][0].isoformat(),
        "last_forecast": evaluated[-1][0].isoformat(),
        "sources": sorted({row[-1] for row in evaluated}),
        "status": "insufficient_sample" if n < MIN_SAMPLE else "evaluated",
        "minimum_reporting_sample": MIN_SAMPLE,
        "model_brier": model_brier, "market_brier": market_brier,
        "brier_improvement_vs_market": market_brier - model_brier,
        "model_log_loss": model_logloss, "market_log_loss": market_logloss,
        "observed_frequency": sum(y for _, _, y, _, _ in evaluated) / n,
        "calibration": calibration,
        "qualification": "not_certified",
        "warning": ("Evaluación descriptiva de metadatos aportados; no verifica permisos, "
                    "entrenamiento real o independencia entre partidos. "
                    "Superar una muestra mínima no acredita confianza alta ni ganancias."),
    }
