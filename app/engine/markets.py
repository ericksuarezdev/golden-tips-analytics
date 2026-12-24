from math import isfinite

def implied_probability(decimal_odds: float) -> float:
    odds = float(decimal_odds)
    if not isfinite(odds) or odds <= 1:
        raise ValueError("Las cuotas decimales deben ser mayores que 1.")
    return 1.0 / odds

def remove_overround(odds):
    probs = [implied_probability(x) for x in odds]
    total = sum(probs)
    if total <= 0:
        raise ValueError("No se pudo calcular el margen.")
    return [p / total for p in probs]

def expected_value(probability: float, decimal_odds: float) -> float:
    p, odds = float(probability), float(decimal_odds)
    if not isfinite(p) or not 0 <= p <= 1:
        raise ValueError("La probabilidad debe estar entre 0 y 1.")
    if not isfinite(odds) or odds <= 1:
        raise ValueError("La cuota debe ser mayor que 1.")
    return p * (odds - 1) - (1 - p)

def analyze_price(probability: float, decimal_odds: float):
    implied = implied_probability(decimal_odds)
    ev = expected_value(probability, decimal_odds)
    return {
        "model_probability": round(probability, 6),
        "implied_probability": round(implied, 6),
        "edge": round(probability - implied, 6),
        "expected_value": round(ev, 6),
        "positive_ev": ev > 0
    }
