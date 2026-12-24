"""Transparent, input-driven statistical models. No automatic claims of predictive accuracy."""
import math
from collections import defaultdict


def number(value, lower, upper, label):
    if isinstance(value, bool):
        raise ValueError(f"{label}: valor numérico inválido.")
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}: introduce un número.") from None
    if not math.isfinite(x) or not lower <= x <= upper:
        raise ValueError(f"{label}: debe estar entre {lower} y {upper}.")
    return x


def poisson_match(home, away):
    h = number(home, 0, 10, "Goles esperados local")
    a = number(away, 0, 10, "Goles esperados visitante")
    def distribution(x):
        result = [math.exp(-x)]
        for i in range(1, 51):
            result.append(result[-1] * x / i)
        return result
    ph, pa = distribution(h), distribution(a)
    total = sum(ph) * sum(pa)
    home_win = draw = away_win = btts = over = 0.0
    top = []
    matrix = [[0.0 for _ in range(6)] for _ in range(6)]
    for i, p in enumerate(ph):
        for j, q in enumerate(pa):
            v = p * q / total
            if i > j: home_win += v
            elif i == j: draw += v
            else: away_win += v
            if i and j: btts += v
            if i+j >= 3: over += v
            if i < 6 and j < 6: matrix[i][j] = v
            top.append({"score": f"{i}-{j}", "probability": v})
    top.sort(key=lambda x: x["probability"], reverse=True)
    return {"model": "Poisson independiente", "home_win": home_win, "draw": draw,
            "away_win": away_win, "both_score": btts, "over_2_5": over,
            "under_2_5": 1-over, "score_matrix": matrix, "most_likely": top[:5],
            "matrix_mass": sum(map(sum, matrix)), "expected_total": h+a,
            "warning": "Modelo hipotético con parámetros ingresados. Independencia de goles; sin calibración automática."}


def elo_match(home, away, advantage=0):
    h = number(home, 0, 4000, "Elo local")
    a = number(away, 0, 4000, "Elo visitante")
    adv = number(advantage, -400, 400, "Ventaja local")
    p = 1/(1+10**((a-h-adv)/400))
    return {"model": "Elo binario", "home_win": p, "away_win": 1-p,
            "warning": "Usa ratings comparables del mismo deporte y escala. Solo eventos con dos resultados; no modela empates."}


def normal_margin(mean, sd, threshold=0):
    m = number(mean, -1000, 1000, "Diferencia media local − visitante")
    s = number(sd, 0.01, 1000, "Desviación estándar")
    t = number(threshold, -1000, 1000, "Umbral")
    greater = .5 * math.erfc((t-m)/(s*math.sqrt(2)))
    return {"model": "Margen normal", "above": greater, "below": 1-greater,
            "warning": "Aproximación continua; no contempla empates, pushes ni distribuciones discretas."}


def calibration(rows):
    if not isinstance(rows, list) or not rows or len(rows) > 10000:
        raise ValueError("Introduce entre 1 y 10.000 predicciones resueltas.")
    buckets = defaultdict(list)
    brier = acc = logloss = 0.0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Cada predicción debe ser un objeto.")
        p = number(row.get("probability"), 0, 1, "Probabilidad")
        y = number(row.get("outcome"), 0, 1, "Resultado")
        if y not in (0, 1): raise ValueError("Resultado debe ser 0 o 1.")
        brier += (p-y)**2
        acc += int((p >= .5) == bool(y))
        safe = min(max(p, 1e-15), 1-1e-15)
        logloss -= y*math.log(safe)+(1-y)*math.log(1-safe)
        buckets[min(9, int(p*10))].append((p,y))
    n = len(rows)
    bins = [{"range": f"{i*10}–{(i+1)*10}%", "n": len(v),
             "predicted": sum(x for x,y in v)/len(v), "observed": sum(y for x,y in v)/len(v)}
            for i,v in sorted(buckets.items())]
    return {"samples": n, "brier_score": brier/n, "accuracy": acc/n, "log_loss": logloss/n,
            "calibration": bins, "warning": "No prueba eficacia futura. Valida cronológicamente fuera de muestra y evita fuga de información."}
