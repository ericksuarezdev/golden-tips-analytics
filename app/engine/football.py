from math import exp, factorial
from app.engine.advanced import number, poisson_match

def poisson_probability(lam, goals):
    lam=number(lam,0,10,"Goles esperados")
    if not isinstance(goals,int) or not 0<=goals<=100: raise ValueError("Goles enteros entre 0 y 100.")
    return exp(-lam)*lam**goals/factorial(goals)

def football_1x2(home_expected_goals,away_expected_goals,max_goals=10):
    if not isinstance(max_goals,int) or not 1<=max_goals<=20: raise ValueError("max_goals debe estar entre 1 y 20.")
    return poisson_match(home_expected_goals,away_expected_goals)
