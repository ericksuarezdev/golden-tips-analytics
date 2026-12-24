"""Store only provider-supplied sports identity images, never guessed logo URLs."""
import re
import unicodedata
from urllib.parse import urlsplit
from collections import defaultdict
from datetime import datetime, timezone

ALLOWED_HOSTS = {
    "a.espncdn.com", "a1.espncdn.com", "a2.espncdn.com", "a3.espncdn.com", "a4.espncdn.com",
    "media.api-sports.io", "assets.nhle.com", "www.mlbstatic.com", "img.mlbstatic.com",
}
def image_url(value):
    if isinstance(value, dict):
        value=value.get("href") or value.get("url")
    if not isinstance(value,str) or len(value)>1500 or any(c in value for c in ('"', "'", "<", ">", "\\", "\n", "\r")):
        return None
    try:
        u=urlsplit(value)
        if u.scheme=="https" and u.hostname in ALLOWED_HOSTS and not u.username and not u.password and u.port in (None,443):
            return value
    except ValueError:
        pass
    return None

def key(name):
    return " ".join(re.sub(r"[^\w]+"," ",unicodedata.normalize("NFKC",str(name or "")).casefold()).split())

def espn_identity(competitor):
    team=competitor.get("team") or {}
    athlete=competitor.get("athlete") or {}
    candidates=[team.get("logo"),*(team.get("logos") or []),athlete.get("headshot")]
    return next((x for v in candidates if (x:=image_url(v))),None)

def nhl_identity(team):
    return image_url(team.get("logo")) or image_url(team.get("darkLogo"))

def catalog_rows(payload,sport):
    """ESPN public teams result. Avoid ambiguous short names."""
    teams=[]
    for entry in payload.get("sports",[]):
        for league in entry.get("leagues",[]):
            for entry2 in league.get("teams",[]):
                t=entry2.get("team") or entry2
                if not isinstance(t,dict): continue
                logo=espn_identity({"team":t})
                canonical=t.get("displayName") or t.get("name")
                if not canonical or not logo: continue
                names={key(t.get(x)) for x in (("displayName",) if sport=="football" else ("displayName","shortDisplayName","abbreviation","name"))} - {""}
                teams.append((canonical,logo,names))
    counts=defaultdict(set)
    for canon,logo,aliases in teams:
        for alias in aliases: counts[alias].add((canon,logo))
    result=[]
    for alias,matches in counts.items():
        if len(matches)==1:
            canon,logo=next(iter(matches))
            result.append((sport,alias,canon,logo,"espn_catalog"))
    return result

def remember(con,sport,name,url,source):
    url=image_url(url); alias=key(name)
    if not url or not alias: return
    con.execute("""INSERT INTO team_logos(sport,name_key,canonical,logo_url,source,updated_at) VALUES(?,?,?,?,?,?)
        ON CONFLICT(sport,name_key) DO UPDATE SET canonical=excluded.canonical,logo_url=excluded.logo_url,source=excluded.source,updated_at=excluded.updated_at""",
        (sport,alias,name,url,source,datetime.now(timezone.utc).isoformat()))

def store_catalog(con, rows):
    stamp=datetime.now(timezone.utc).isoformat()
    for sport,alias,canon,url,source in rows:
        if not image_url(url): continue
        # Specific event sources have priority over a name-based catalog.
        con.execute("""INSERT INTO team_logos(sport,name_key,canonical,logo_url,source,updated_at) VALUES(?,?,?,?,?,?)
            ON CONFLICT(sport,name_key) DO UPDATE SET canonical=excluded.canonical,logo_url=excluded.logo_url,source=excluded.source,updated_at=excluded.updated_at
            WHERE team_logos.source='espn_catalog'""",(sport,alias,canon,url,source,stamp))

def enrich(con,events):
    if not events: return events
    sports=sorted({e["sport"] for e in events if e.get("sport")})
    marks=",".join("?" for _ in sports)
    logos={(r["sport"],r["name_key"]):image_url(r["logo_url"]) for r in con.execute("SELECT sport,name_key,logo_url FROM team_logos WHERE sport IN ("+marks+")",sports).fetchall()} if sports else {}
    for e in events:
        for side in ("home","away"):
            # Never guess a badge from another team or sport.
            e[side+"_logo"]=image_url(e.get(side+"_logo")) or logos.get((e.get("sport"),key(e.get(side+"_team"))))
    return events
