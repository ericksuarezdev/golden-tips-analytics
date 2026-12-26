import psycopg
from flask import Blueprint, current_app, request, jsonify, g
from .models import history, replay, simulate, ev

api = Blueprint("intelligence", __name__, url_prefix="/api/intelligence/v1")


@api.before_request
def private():
    if g.get("role") != "admin" or request.headers.get("X-Data-Mode") == "demo":
        return jsonify(error="private_only"), 403


@api.errorhandler(psycopg.Error)
def unavailable(error):
    return jsonify(error="store_unavailable"), 503


def connect():
    return psycopg.connect(
        current_app.config["DI_DSN"],
        connect_timeout=4,
        options="-c statement_timeout=5000 -c default_transaction_read_only=on",
    )


@api.get("/coverage")
def coverage():
    with connect() as db:
        rows = db.execute(
            """SELECT c.id,c.name,count(r.game),max(g.day) FILTER (WHERE r.game IS NOT NULL) FROM di.competitions c
    LEFT JOIN di.recent s ON s.competition=c.id LEFT JOIN di.games g USING(competition,yr)
    LEFT JOIN di.latest r ON r.game=g.id AND g.source IN (SELECT id FROM di.sources WHERE allow_results)
    GROUP BY c.id ORDER BY c.id"""
        ).fetchall()
        return jsonify(
            items=[
                dict(id=i, name=n, games=k, last=str(d) if k else None)
                for i, n, k, d in rows
            ]
        )


@api.get("/<comp>/teams")
def teams(comp):
    with connect() as db:
        return jsonify(items=sorted({t for row in history(db, comp) for t in row[1:3]}))


@api.get("/<comp>/forecast")
def forecast(comp):
    x, y = request.args.get("home"), request.args.get("away")
    if not x or not y or x == y:
        return jsonify(error="invalid_teams"), 400
    with connect() as db:
        rows = history(db, comp)
    if not rows:
        return jsonify(error="insufficient_data"), 422
    model, report = replay(rows, comp == "nba")
    if not model.ready(x, y) or not report or report["base"]["n"] < 30:
        return jsonify(error="insufficient_data"), 422
    p = model.forecast(x, y)[0]["calibrated"]
    try:
        value = (
            ev(p[0], float(request.args["home_odds"]))
            if "home_odds" in request.args
            else None
        )
    except ValueError:
        return jsonify(error="invalid_odds"), 400
    return jsonify(
        status="experimental",
        through=str(rows[-1][0]),
        order=["home", "away"] if model.nba else ["home", "draw", "away"],
        probabilities=p,
        simulation=simulate(p),
        home_ev=value,
        backtest=report,
    )
