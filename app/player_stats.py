"""Normalize only explicitly reported boxscore fields; absent values stay absent."""
import math
from app.professional import parse_time
from app.db import db_session
from app.v4data import put_log
from app.analytics import timestamp
from app.providers.public_sports import PublicSportsProvider
from app.providers.football_api import APIFootballProvider
from app.providers.base import ProviderError
from app.team_logos import image_url

SOURCES={"football":"api_football","nfl":"espn_nfl","nhl":"nhl_public_api","mlb":"mlb_stats_api"}

def obj(value): return value if isinstance(value,dict) else {}
def items(value): return value if isinstance(value,list) else []

def number(value, allow_negative=False):
    # No conversion of composite fields, missing statistics or booleans.
    if isinstance(value,bool) or value is None: return None
    try: v=float(value)
    except (TypeError,ValueError,OverflowError): return None
    return v if math.isfinite(v) and (-10000 if allow_negative else 0)<=v<=10000 else None

def mapped(raw, mapping):
    return {metric:raw.get(key) for key,metric in mapping.items() if key in raw}

def normalize(sport,data,event):
    rows={}
    conflicting=set()
    def player(name,team,metrics,minutes=None):
        if not isinstance(name,str) or not name.strip() or not isinstance(team,str) or not team.strip(): return
        opponent = event["away_team"] if team==event["home_team"] else event["home_team"] if team==event["away_team"] else ""
        for metric,value in metrics.items():
            v=number(value,metric in {"passing_yards","rushing_yards","receiving_yards"})
            if v is None:continue
            key=(name,metric)
            entry=(sport,name,metric,event["external_id"],event["start_time"],opponent,team,number(minutes),v,event["source"])
            if key in rows and rows[key]!=entry: conflicting.add(key)
            else: rows[key]=entry
    if sport=="football" and event.get("source")=="espn_football":
        soccer={"totalGoals":"goals","goals":"goals","goalAssists":"assists","assists":"assists",
                "totalShots":"shots","shotsOnTarget":"shots_on_target","saves":"saves",
                "totalPasses":"passes","accuratePasses":"accurate_passes","totalTackles":"tackles",
                "yellowCards":"yellow_cards","redCards":"red_cards","foulsCommitted":"fouls_committed"}
        for t in items(obj(data).get("rosters")):
            t=obj(t); team=obj(t.get("team")).get("displayName") or obj(t.get("team")).get("name")
            if team not in (event["home_team"],event["away_team"]):continue
            for a in items(t.get("roster")):
                a=obj(a); name=obj(a.get("athlete")).get("displayName")
                if a.get("didNotPlay") or a.get("inactive"):continue
                raw={}
                for st in items(a.get("stats") or a.get("statistics")):
                    st=obj(st)
                    if st.get("name"): raw[st["name"]]=st.get("value") if st.get("value") is not None else st.get("displayValue")
                minutes=number(raw.get("minutesPlayed"))
                values=mapped(raw,soccer)
                # Unused substitutes can carry placeholder zero rows. Require
                # actual participation evidence, not a roster membership alone.
                if not (a.get("starter") is True or a.get("subbedIn") or (minutes or 0)>0 or any((number(v) or 0)>0 for v in values.values())):continue
                player(name,team,values,minutes)
    elif sport=="football":
        for t in items(data):
            team=obj(obj(t).get("team")).get("name")
            for p in items(obj(t).get("players")):
                p=obj(p); name=obj(p.get("player")).get("name")
                for stat in items(p.get("statistics")):
                    stat=obj(stat)
                    if number(obj(stat.get("games")).get("minutes")) in (None,0):continue
                    player(name,team,{"goals":obj(stat.get("goals")).get("total"),"assists":obj(stat.get("goals")).get("assists"),
                                      "shots":obj(stat.get("shots")).get("total"),"shots_on_target":obj(stat.get("shots")).get("on"),"saves":obj(stat.get("goals")).get("saves"),
                                      "passes":obj(stat.get("passes")).get("total"),"tackles":obj(stat.get("tackles")).get("total"),"yellow_cards":obj(stat.get("cards")).get("yellow"),"red_cards":obj(stat.get("cards")).get("red")},
                           obj(stat.get("games")).get("minutes"))
    elif sport=="nfl":
        nfl={"passing":{"YDS":"passing_yards","TD":"passing_touchdowns","INT":"interceptions_thrown"},
             "rushing":{"YDS":"rushing_yards","TD":"rushing_touchdowns","CAR":"rushing_attempts"},
             "receiving":{"YDS":"receiving_yards","REC":"receptions","TD":"receiving_touchdowns","TGTS":"targets"}}
        for t in items(obj(obj(data).get("boxscore")).get("players")):
            t=obj(t);team=obj(t.get("team")).get("displayName")
            for st in items(t.get("statistics")):
                st=obj(st); keys=st.get("labels"); mapping=nfl.get(str(st.get("name","")).lower())
                if not mapping or not isinstance(keys,list):continue
                for a in items(st.get("athletes")):
                    a=obj(a)
                    if a.get("didNotPlay") or a.get("inactive"):continue
                    player(obj(a.get("athlete")).get("displayName"),team,mapped(dict(zip(keys,items(a.get("stats")))),mapping))
    elif sport=="nhl":
        by_team=obj(obj(data).get("playerByGameStats"))
        for side in ("home","away"):
            team=event[side+"_team"]
            for group in ("forwards","defense","goalies"):
                for a in items(obj(by_team.get(side+"Team")).get(group)):
                    a=obj(a)
                    if a.get("toi")=="00:00":continue
                    name=obj(a.get("name")).get("default")
                    mapping={"saves":"saves"} if group=="goalies" else {"goals":"goals","assists":"assists","sog":"shots","hits":"body_checks","blockedShots":"blocked_shots"}
                    player(name,team,mapped(a,mapping))
    elif sport=="mlb":
        for side in ("home","away"):
            team=event[side+"_team"]
            for a in obj(obj(obj(obj(data).get("teams")).get(side)).get("players")).values():
                a=obj(a); stats=obj(a.get("stats")); name=obj(a.get("person")).get("fullName")
                batting=obj(stats.get("batting")); pitching=obj(stats.get("pitching"))
                player(name,team,mapped(batting,{"hits":"hits","homeRuns":"home_runs","rbi":"rbi","baseOnBalls":"walks","strikeOuts":"batting_strikeouts","atBats":"at_bats","runs":"runs","totalBases":"total_bases"}))
                player(name,team,mapped(pitching,{"strikeOuts":"strikeouts","earnedRuns":"earned_runs","hits":"hits_allowed","numberOfPitches":"pitches","baseOnBalls":"walks_allowed"}))
    return [row for key,row in rows.items() if key not in conflicting]

def profile_images(sport,data,event,records):
    """Only use explicit feed image URLs for athletes with observed rows."""
    valid={(r[1],r[6]) for r in records}
    result={}
    def record(athlete,team):
        athlete=obj(athlete)
        name=athlete.get("displayName") or athlete.get("fullName") or athlete.get("name")
        if not isinstance(name,str) or (name,team) not in valid:return
        logo=image_url(athlete.get("headshot")) or image_url(athlete.get("photo"))
        if logo:result[(name,team)]=logo
    if sport=="football" and event.get("source")=="espn_football":
        for t in items(obj(data).get("rosters")):
            team=obj(obj(t).get("team")); team=team.get("displayName") or team.get("name")
            for a in items(obj(t).get("roster")):record(obj(a).get("athlete"),team)
    elif sport=="football":
        for t in items(data):
            team=obj(obj(t).get("team")).get("name")
            for a in items(obj(t).get("players")):record(obj(a).get("player"),team)
    elif sport=="nfl":
        for t in items(obj(obj(data).get("boxscore")).get("players")):
            team=obj(obj(t).get("team")).get("displayName")
            for st in items(obj(t).get("statistics")):
                for a in items(obj(st).get("athletes")):record(obj(a).get("athlete"),team)
    return result

def ingest(app,sport,source_override=None):
    target=app.config["DATABASE_TARGET"];source=SOURCES[sport]
    if source_override:
        if sport!="football" or source_override!="espn_football":raise ValueError("Fuente no permitida.")
        source=source_override
    with db_session(target) as con:
        rows=[dict(r) for r in con.execute("""SELECT e.* FROM events e WHERE e.sport=? AND e.source=?
          AND e.home_score IS NOT NULL AND e.away_score IS NOT NULL
          AND (LOWER(e.status) IN ('finished','ft','aet','pen','off','game over','completed') OR LOWER(e.status) LIKE ? OR LOWER(e.status) LIKE ?)
          AND NOT EXISTS (SELECT 1 FROM sync_processed p WHERE p.source=e.source AND p.event_key=e.external_id)
          ORDER BY e.start_time DESC LIMIT 50""",(sport,source,"final%","status_final%")).fetchall() if parse_time(r["start_time"]) and str(r["external_id"] or "").isdigit()]
        if not rows:return f"{sport.upper()}: sin partidos finalizados pendientes."
        name="player_cursor:"+source
        cursor=con.execute("SELECT data FROM model_cache WHERE name=?",(name,)).fetchone()
        i=int(cursor["data"]) if cursor else 0
        event=rows[i%len(rows)]
        con.execute("INSERT INTO model_cache VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data",(name,timestamp(),str(i+1)))
    with app.app_context():
        if source=="api_football":data=APIFootballProvider().get_fixture_players(event["external_id"])
        elif source=="espn_football":data=PublicSportsProvider(timeout=10).event_statistics("football",event["external_id"],league=event["league"])
        elif sport=="nhl": data=PublicSportsProvider(timeout=10)._get_dict(f"{PublicSportsProvider.NHL}/gamecenter/{event['external_id']}/boxscore")
        else:data=PublicSportsProvider(timeout=10).event_statistics(sport,event["external_id"])
    records=normalize(sport,data,event)
    if not records:return f"{sport.upper()}: sin campos válidos devueltos; se reintentará."
    with db_session(target) as con:
        for record in records:put_log(con,*record)
        for (name,team),logo in profile_images(sport,data,event,records).items():
            con.execute("INSERT INTO player_profiles VALUES(?,?,?,?,?,?) ON CONFLICT(sport,player,source) DO UPDATE SET headshot=excluded.headshot,team=excluded.team,updated=excluded.updated",(sport,name,source,logo,team,timestamp()))
        con.execute("INSERT INTO sync_processed VALUES(?,?) ON CONFLICT DO NOTHING",(source,event["external_id"]))
    return f"{sport.upper()}: {len(records)} observaciones almacenadas."
