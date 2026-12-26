"""Online experiments. Outcomes ordered home, [draw], away."""

from collections import Counter, defaultdict
from itertools import groupby
from math import exp, log, sqrt, isfinite
from random import Random


def normalize(v):
    s = sum(v)
    return [x / s for x in v]


def poisson(home, away, rho=0):
    if not (0 < home <= 8 and 0 < away <= 8):
        raise ValueError("rates")

    def mass(mu):
        p = [exp(-mu)]
        for k in range(1, 32):
            p.append(p[-1] * mu / k)
        return p

    x, y = mass(home), mass(away)
    tau = {
        (0, 0): 1 - home * away * rho,
        (0, 1): 1 + home * rho,
        (1, 0): 1 + away * rho,
        (1, 1): 1 - rho,
    }
    if min(tau.values()) < 0:
        raise ValueError("rho")
    p = [0.0, 0.0, 0.0]
    below = 0.0
    for i, u in enumerate(x):
        p[0] += u * below
        p[1] += u * y[i]
        below += y[i]
    p[2] = max(0.0, sum(x) * sum(y) - sum(p))
    for (i, j), factor in tau.items():
        p[1 + (i < j) - (i > j)] += x[i] * y[j] * (factor - 1)
    return normalize(p)


def simulate(p, n=10000, seed=17):
    if n < 100 or min(p) < 0 or abs(sum(p) - 1) > 1e-9:
        raise ValueError
    counts = Counter(Random(seed).choices(range(len(p)), weights=p, k=n))
    out = []
    for i in range(len(p)):
        v = counts[i] / n
        z = 1.96
        center = (v + z * z / (2 * n)) / (1 + z * z / n)
        half = z * sqrt(v * (1 - v) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        out.append(
            dict(frequency=v, mc95=[max(0, center - half), min(1, center + half)])
        )
    return out


def ev(p, decimal):
    if not 0 <= p <= 1 or not isfinite(decimal) or decimal <= 1:
        raise ValueError
    return p * decimal - 1


def basketball(
    points, against, possessions, minutes, player_points, player_minutes, fga, fta
):
    if (
        not all(isfinite(x) and x >= 0 for x in locals().values())
        or min(possessions, minutes, player_minutes, fga + 0.44 * fta) <= 0
        or player_minutes > minutes
        or player_points > points
    ):
        raise ValueError
    return dict(
        pace=48 * possessions / minutes,
        ortg=100 * points / possessions,
        drtg=100 * against / possessions,
        net=100 * (points - against) / possessions,
        per36=36 * player_points / player_minutes,
        true_shooting=player_points / (2 * (fga + 0.44 * fta)),
    )


class League:
    def __init__(self, nba=False):
        self.nba = nba
        self.k = 2 if nba else 3
        self.count = [1] * self.k
        self.rating = Counter()
        self.n = Counter()
        self.form = defaultdict(lambda: [1.35, 1.35])
        self.beta = [[0.0, 0.0] for _ in self.count]
        self.bins = defaultdict(Counter)

    def forecast(self, x, y):
        d = (self.rating[x] - self.rating[y]) / 400
        q = 1 / (1 + 10 ** (-d))
        base = normalize(self.count)
        draw = 0 if self.nba else base[1]
        elo = [q, 1 - q] if self.nba else [q * (1 - draw), draw, (1 - q) * (1 - draw)]
        logistic = normalize([exp(a + b * d) for a, b in self.beta])
        out = dict(base=base, elo=elo, logistic=logistic)
        if not self.nba:
            u, v = self.form[x], self.form[y]
            rates = [
                min(6, max(0.1, (u[0] + v[1]) * 0.55)),
                min(6, max(0.1, (v[0] + u[1]) * 0.45)),
            ]
            out.update(poisson=poisson(*rates), dc=poisson(*rates, rho=-0.07))
        mix = [
            sum(p[j] for k, p in out.items() if k != "base") / (len(out) - 1)
            for j in range(self.k)
        ]
        out["mix"] = mix
        out["calibrated"] = normalize(
            [
                (20 * p + self.bins[j, int(5 * p)][1])
                / (20 + self.bins[j, int(5 * p)]["n"])
                for j, p in enumerate(mix)
            ]
        )
        return out, d, q

    def learn(self, x, y, h, a, label, forecast):
        pred, d, q = forecast
        delta = 20 * ((1 if h > a else 0.5 if h == a else 0) - q)
        self.rating[x] += delta
        self.rating[y] -= delta
        self.count[label] += 1
        for j, p in enumerate(pred["logistic"]):
            err = (j == label) - p
            self.beta[j][0] += 0.035 * err
            self.beta[j][1] += 0.035 * err * d
            bin = self.bins[j, int(5 * pred["mix"][j])]
            bin["n"] += 1
            bin[1] += int(j == label)
        for team, s, t in [(x, h, a), (y, a, h)]:
            self.n[team] += 1
            self.form[team] = [
                0.9 * v + 0.1 * w for v, w in zip(self.form[team], [s, t])
            ]

    def ready(self, x, y):
        return sum(self.count) - self.k >= 100 and min(self.n[x], self.n[y]) >= 5


def metrics(pairs):
    bins = defaultdict(list)
    brier = loss = 0
    for p, label in pairs:
        brier += sum((v - (j == label)) ** 2 for j, v in enumerate(p))
        loss -= log(max(p[label], 1e-15))
        top = max(range(len(p)), key=p.__getitem__)
        bins[min(9, int(p[top] * 10))].append(p[top] - (top == label))
    n = len(pairs)
    return dict(
        n=n,
        brier=brier / n,
        log_loss=loss / n,
        ece=sum(abs(sum(b)) for b in bins.values()) / n,
    )


def replay(rows, nba=False):
    league = League(nba)
    scores = defaultdict(list)
    for day, group in groupby(sorted(rows), key=lambda r: r[0]):
        batch = []
        for _, x, y, h, a in group:
            if nba and h == a:
                raise ValueError("NBA final")
            label = 0 if h > a else league.k - 1 if h < a else 1
            forecast = league.forecast(x, y)
            if league.ready(x, y):
                for name, p in forecast[0].items():
                    scores[name].append((p, label))
            batch.append((x, y, h, a, label, forecast))
        for args in batch:
            league.learn(*args)
    return league, {k: metrics(v) for k, v in scores.items()}


def history(db, comp):
    return db.execute(
        """SELECT day,home,away,h,a FROM di.games g JOIN di.recent USING(competition,yr)
 JOIN di.latest ON game=g.id JOIN di.permitted s ON s.id=g.source
 WHERE competition=%s AND allow_results AND day<current_date ORDER BY day,g.id""",
        (comp,),
    ).fetchall()


if __name__ == "__main__":
    import os, json, psycopg

    with psycopg.connect(os.environ["DI_DSN"]) as db:
        report = {}
        for (c,) in db.execute(
            "SELECT DISTINCT competition FROM di.games ORDER BY 1"
        ).fetchall():
            rows = history(db, c)
            report[c] = (
                dict(
                    rows=len(rows),
                    last=str(rows[-1][0]),
                    models=replay(rows, c == "nba")[1],
                )
                if rows
                else {}
            )
        print(json.dumps(report, indent=2))


def point_in_time(db, comp, day):
    """Only versions observed before midnight UTC of target day."""
    return db.execute(
        """WITH known AS (
    SELECT DISTINCT ON (g.id) day,home,away,h,a,yr FROM di.games g
    JOIN di.results r ON r.game=g.id JOIN di.permitted s ON s.id=g.source
    WHERE competition=%s AND allow_results AND day<%s AND seen<(%s::date::timestamp AT TIME ZONE 'UTC')
    ORDER BY g.id, seen DESC)
    SELECT day,home,away,h,a FROM known WHERE yr IN
    (SELECT DISTINCT yr FROM known ORDER BY yr DESC LIMIT 3) ORDER BY day""",
        (comp, day, day),
    ).fetchall()


def prospective(db, comp):
    """Score only when true pre-event snapshots are available."""
    scores = defaultdict(list)
    first = db.execute(
        "SELECT min((r.seen AT TIME ZONE 'UTC')::date) FROM di.results r JOIN di.games g ON g.id=r.game WHERE g.competition=%s",
        (comp,),
    ).fetchone()[0]
    for day, batch in groupby(history(db, comp), key=lambda row: row[0]):
        if first is None or day <= first:
            continue
        league, _ = replay(point_in_time(db, comp, day), comp == "nba")
        for _, x, y, h, a in batch:
            if league.ready(x, y):
                label = 0 if h > a else league.k - 1 if h < a else 1
                for name, p in league.forecast(x, y)[0].items():
                    scores[name].append((p, label))
    return {k: metrics(v) for k, v in scores.items()}
