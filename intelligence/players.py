"""Match lineups only against verified scores. Identities scoped by team."""

import json, hashlib
from collections import Counter


def canonical(comp, name):
    if comp == "en.1":
        return {
            "Bournemouth": "AFC Bournemouth",
            "Sunderland": "Sunderland AFC",
            "Chelsea FC": "Chelsea FC",
        }.get(name, name + " FC")
    return {
        "Bayer Leverkusen": "Bayer 04 Leverkusen",
        "Borussia M'gladbach": "Borussia Mönchengladbach",
        "Heidenheim": "1. FC Heidenheim 1846",
        "St. Pauli": "FC St. Pauli 1910",
        "Union Berlin": "1. FC Union Berlin",
        "Werder Bremen": "SV Werder Bremen",
        "Wolfsburg": "VfL Wolfsburg",
    }.get(name, name)


def enrich(db, comp, year, raw):
    origin = comp + "/lineups/" + hashlib.sha256(raw).hexdigest()
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (comp,))
        if not db.execute(
            "SELECT 1 FROM di.permitted WHERE id='openfootball' FOR SHARE"
        ).fetchone():
            raise PermissionError
        games = {
            (str(d), x, y): (i, t, u, h, a)
            for d, x, y, i, t, u, h, a in db.execute(
                """SELECT day,t.name,u.name,g.id,home,away,h,a FROM di.games g JOIN di.latest ON game=g.id JOIN di.teams t ON t.id=home JOIN di.teams u ON u.id=away WHERE competition=%s AND yr=%s AND g.source='openfootball'""",
                (comp, year),
            )
        }
        players = {}
        lines = []
        stats = []
        skipped = 0
        for m in json.loads(raw)["matches"]:
            row = games.get(
                (m["date"], canonical(comp, m["team1"]), canonical(comp, m["team2"]))
            )
            score = m.get("score")
            if isinstance(score, dict):
                score = score.get("ft")
            if not row or list(row[-2:]) != score or len(m.get("lineup", [])) != 2:
                skipped += 1
                continue
            for j, team in enumerate(row[1:3]):
                roster = m["lineup"][j]
                starters = [p["name"] for p in roster["starter"]]
                bench = [p["name"] for p in roster.get("bench", [])]
                if len(starters) != 11 or len(set(starters + bench)) != 11 + len(bench):
                    skipped += 1
                    continue
                goals = m.get("goals" + str(j + 1), [])
                counts = Counter(g["name"] for g in goals if not g.get("owngoal"))
                for name in starters + bench:
                    pid = json.dumps([team, name])
                    players[pid] = name
                    lines.append((row[0], pid, team, name in starters))
                    if len(goals) == score[j] and counts[name]:
                        stats.append((row[0], team, pid, counts[name]))
        with db.cursor() as cur:
            cur.executemany(
                "INSERT INTO di.players VALUES(%s,'openfootball',%s) ON CONFLICT DO NOTHING",
                players.items(),
            )
            cur.executemany(
                """INSERT INTO di.lineups SELECT %s,%s,%s,%s,'openfootball',r.seen FROM di.results r WHERE game=%s AND r.seen=(SELECT max(s.seen) FROM di.results s WHERE s.game=r.game) ON CONFLICT DO NOTHING""",
                [(*r, r[0]) for r in lines],
                returning=False,
            )
            changed = cur.rowcount
            cur.executemany(
                """INSERT INTO di.stats(game,team,player,metric,value,source,seen) SELECT %s,%s,%s,'goals',%s,'openfootball',r.seen FROM di.results r WHERE game=%s AND r.seen=(SELECT max(s.seen) FROM di.results s WHERE s.game=r.game) ON CONFLICT DO NOTHING""",
                [(*r, r[0]) for r in stats],
            )
            cur.execute(
                "INSERT INTO di.runs(source,origin,changed) VALUES('openfootball',%s,%s)",
                (origin, changed),
            )
        return changed, skipped
