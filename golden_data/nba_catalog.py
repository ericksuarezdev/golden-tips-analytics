"""Private, source-separated NBA player cards. No inferred identities or hit rates."""
import hashlib
import json
import logging
import math
import os
import unicodedata
from functools import lru_cache

PREFIX = "gd-luma-loki-v3-3-r2-2026-27"
SHA256 = "8b04a54942ccc17c7e8bdbf2b0223844156b8c2add0c4ba2cc47606e99b2614d"
SOURCE = "https://github.com/lumahoops/NBA/tree/main/loki/2026-27/R2/v3.3"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
PAGE_SIZE = 24
LOG = logging.getLogger(__name__)


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))


@lru_cache(maxsize=2)
def luma_rows(target):
    from app.db import db_session
    with db_session(target) as db:
        manifest = db.execute("SELECT data FROM model_cache WHERE name=?", (PREFIX+"-manifest",)).fetchone()
        if manifest is None:
            raise ValueError("missing LUMA manifest")
        m = json.loads(manifest["data"])
        names = {f"{PREFIX}-{i:02d}" for i in range(13)}
        if (m.get("archive_sha256") != SHA256 or m.get("source") != SOURCE or
                m.get("version") != "LOKI v3.3 R2" or m.get("cutoff") != "2026-12-20" or
                m.get("license") != LICENSE or m.get("count") != 753 or
                set(m.get("parts", {})) != names):
            raise ValueError("invalid LUMA manifest")
        chunks = db.execute("SELECT name,data FROM model_cache WHERE name LIKE ? AND name<>?",
                            (PREFIX+"-%", PREFIX+"-manifest")).fetchall()
    if {r["name"] for r in chunks} != names:
        raise ValueError("missing LUMA chunks")
    result = []
    for chunk in chunks:
        raw = chunk["data"]
        if hashlib.md5(raw.encode(), usedforsecurity=False).hexdigest() != m["parts"][chunk["name"]]:
            raise ValueError("invalid LUMA checksum")
        for r in json.loads(raw):
            if (not r["pid"].isdigit() or not r["name"].strip() or not r["team"].strip() or
                    not isinstance(r["gp"], int) or not 0 <= r["gp"] <= 82 or
                    not isinstance(r["poss"], int) or r["poss"] < 0 or
                    any(not math.isfinite(r[k]) for k in ("net", "offense", "defense")) or
                    abs(r["net"] - r["offense"] - r["defense"]) > .02):
                raise ValueError("invalid LUMA player")
            result.append(r)
    if len(result) != 753 or len({r["pid"] for r in result}) != 753 or sum(r["gp"]>0 for r in result) != 500:
        raise ValueError("invalid LUMA counts")
    return tuple(result)


def select_page(rows, query="", page=1, only_played=False, model=True):
    key = "name" if model else "player"
    tokens = fold(query.strip()[:80]).split()
    matches = [r for r in rows if (not only_played or r.get("gp", r.get("games", 0))>0)
               and all(x in fold(r[key]+" "+r["team"]) for x in tokens)]
    matches.sort(key=lambda r: (fold(r[key]), r["team"], r.get("pid", "")))
    pages = max(1, math.ceil(len(matches)/PAGE_SIZE))
    page = min(max(1, page), pages)
    return matches[(page-1)*PAGE_SIZE:page*PAGE_SIZE], len(matches), page, pages


# Each original illustration is bound to the verified ID and name in LOKI R2.
EDITORIAL = {
    "1629627": ("Zion Williamson", "100% 0%"),
    "203944": ("Julius Randle", "0% 100%"),
    "1629636": ("Darius Garland", "100% 100%"),
    "1627734": ("Domantas Sabonis", "0% 0%"),
    "1627783": ("Pascal Siakam", "100% 0%"),
    "1630578": ("Alperen Sengun", "0% 100%"),
    "1629639": ("Tyler Herro", "100% 100%"),
    "1628401": ("Derrick White", "0% 0%"),
    "1630559": ("Austin Reaves", "100% 0%"),
    "1630532": ("Franz Wagner", "0% 100%"),
    "1630581": ("Josh Giddey", "100% 100%"),
    "1630217": ("Desmond Bane", "0% 0%"),
    "1628969": ("Mikal Bridges", "100% 0%"),
    "202331": ("Paul George", "0% 100%"),
    "1628386": ("Jarrett Allen", "100% 100%"),
    "1641718": ("Keyonte George", "0% 0%"),
    "1630183": ("Jaden McDaniels", "100% 0%"),
    "1630245": ("Ayo Dosunmu", "0% 100%"),
    "1630558": ("Davion Mitchell", "100% 100%"),
    "1642264": ("Stephon Castle", "0% 0%"),
    "1642846": ("Ace Bailey", "100% 0%"),
    "1642845": ("VJ Edgecombe", "0% 100%"),
    "1630700": ("Dyson Daniels", "100% 100%"),
    "1630170": ("Devin Vassell", "0% 0%"),
    "1630228": ("Jonathan Kuminga", "100% 0%"),
    "1631095": ("Jabari Smith Jr.", "0% 100%"),
    "1629008": ("Michael Porter Jr.", "100% 100%"),
    "1641708": ("Amen Thompson", "0% 0%"),
    "1641739": ("Toumani Camara", "100% 0%"),
    "1630166": ("Deni Avdija", "0% 100%"),
    "1629675": ("Naz Reid", "100% 100%"),
    "1627759": ("Jaylen Brown", "0% 0%"),
    "1629027": ("Trae Young", "100% 0%"),
    "1626157": ("Karl-Anthony Towns", "0% 100%"),
    "1630169": ("Tyrese Haliburton", "100% 100%"),
    "1628389": ("Bam Adebayo", "0% 0%"),
    "1627750": ("Jamal Murray", "100% 0%"),
    "203497": ("Rudy Gobert", "0% 100%"),
    "203110": ("Draymond Green", "100% 100%"),
    "1628973": ("Jalen Brunson", "0% 0%"),
    "1628378": ("Donovan Mitchell", "100% 0%"),
    "1630595": ("Cade Cunningham", "0% 100%"),
    "1630178": ("Tyrese Maxey", "100% 100%"),
    "202681": ("Kyrie Irving", "0% 0%"),
    "202695": ("Kawhi Leonard", "100% 0%"),
    "203076": ("Anthony Davis", "0% 100%"),
    "203081": ("Damian Lillard", "100% 100%"),
    "1629029": ("Luka Dončić", "0% 0%"),
    "203507": ("Giannis Antetokounmpo", "100% 0%"),
    "1628369": ("Jayson Tatum", "0% 100%"),
    "1630162": ("Anthony Edwards", "100% 100%"),
    "201142": ("Kevin Durant", "0% 0%"),
    "201935": ("James Harden", "100% 0%"),
    "1626164": ("Devin Booker", "0% 100%"),
    "203954": ("Joel Embiid", "100% 100%"),
    "2544": ("LeBron James", "0% 0%"),
    "201939": ("Stephen Curry", "100% 0%"),
    "1641705": ("Victor Wembanyama", "0% 100%"),
    "1628983": ("Shai Gilgeous-Alexander", "100% 100%"),
}


SHEETS = {
          **dict.fromkeys(("1629627","203944","1629636"), "08"),
          **dict.fromkeys(("1627734","1627783","1630578","1629639"), "09"),
          **dict.fromkeys(("1628401","1630559","1630532","1630581"), "10"),
          **dict.fromkeys(("1630217","1628969","202331","1628386"), "11"),
          **dict.fromkeys(("1641718","1630183","1630245","1630558"), "12"),
          **dict.fromkeys(("1642264","1642846","1642845","1630700"), "13"),
          **dict.fromkeys(("1630170","1630228","1631095","1629008"), "14"),
          **dict.fromkeys(("1641708","1641739","1630166","1629675"), "15"),
          **dict.fromkeys(("1627759","1629027","1626157","1630169"), "06"),
          **dict.fromkeys(("1628389","1627750","203497","203110"), "07"),
          **dict.fromkeys(("1628973","1628378","1630595","1630178"), "04"),
          **dict.fromkeys(("202681","202695","203076","203081"), "05"),
          **dict.fromkeys(("1629029","203507","1628369","1630162"), "02"),
          **dict.fromkeys(("201142","201935","1626164","203954"), "03")}


def editorial_position(row):
    expected = EDITORIAL.get(row.get("pid"))
    return expected[1] if expected and row.get("name") == expected[0] else None


def decorate(row, model):
    from golden_data.player_profiles import portrait
    name = row["name"] if model else row["player"]
    p = portrait(name, "nba")
    # Name matches alone are not sufficient to automatically associate portraits
    # to every new provider identity. Restrict approved art to explicit identities;
    # legacy cards don't have stable IDs.
    art = p if model and row.get("pid") in {"203999", "1642843"} and p and p.get("illustration") else None
    # The lookup also checks the reviewed portrait by the exact normalized name.
    return dict(row, display_name=name, sheet=SHEETS.get(row.get("pid"), "01"), editorial=editorial_position(row) if model else None, initials="".join(x[0].upper() for x in name.split()[:2] if x), portrait=art)


ARC = {
    "2024-25": (569, "d273d34aa41b5e0ce1e2fc31d81e100b0d8f152e53c7bf4921c6e3ed63bebf31"),
    "2025-26": (582, "3d35dd5d7e35bf8a91643cf7b24e744ad74464aaeeda7dbfee3d7226afc916c4"),
}


SKILL_HASH = {"2024-25": "3207d217dbf6778d953637631712d5ceddbb357f6b678a6583527f4d336ff7e0", "2025-26": "f1c277a9ba9fd6485d1d1fe4e7223126869f1942bf8e9a61deed2e7da11b002c"}


def decode_arc(raw, season):
    count, digest = ARC[season]
    checksum = hashlib.sha256(raw.encode()).hexdigest()
    if checksum not in (digest, SKILL_HASH[season]):
        raise ValueError("ARC checksum mismatch")
    doc = json.loads(raw)
    if doc["season"] != season or doc["window_years"] != 1 or doc["version"] != "ARC v3.1":
        raise ValueError("ARC edition mismatch")
    rows = [dict(zip(doc["columns"], values, strict=True)) for values in doc["rows"]]
    if len(rows) != count or len({r["pid"] for r in rows}) != count:
        raise ValueError("ARC identifiers")
    if checksum == SKILL_HASH[season]:
        for row in rows:
            validate_skills(row)
    return tuple(rows)


def validate_skills(row):
    keys = ("shooting","playmaking","ball_security","off_rebounding",
            "def_rebounding","defense_skill","lineups_o","lineups_d")
    if not all(math.isfinite(row[k]) for k in keys) or abs(sum(row[k] for k in keys)-row["net"]) > .05:
        raise ValueError("ARC decomposition invalid")


@lru_cache(maxsize=4)
def arc_rows(target, season):
    from app.db import db_session
    with db_session(target) as db:
        row = db.execute("SELECT data FROM model_cache WHERE name=?", ("gd-luma-arc-skills-v31-"+season,)).fetchone()
        if not row:
            row = db.execute("SELECT data FROM model_cache WHERE name=?", ("gd-luma-arc-v31-"+season,)).fetchone()
    if not row:
        raise ValueError("ARC unavailable")
    return decode_arc(row["data"], season)


HAPM = {'hapm-2026-27': '8a38fc939eeedd97f27e6e07a22d0ae1f2e27fb74a22e589bd9c80820070ed15',
        'hapm-2025-26': 'cf9c9a2764f5a9a0fc2b056afd6e4fb976eb8a702af5700e892121072e8d44d2',
        'hapm-2024-25': '92268cb072028f192836b4871204405ace5e6f5520cb87e9c9ffcb48220ac000'}

def decode_hapm(raw, source):
    if hashlib.sha256(raw.encode()).hexdigest() != HAPM[source]:
        raise ValueError("HAPM checksum mismatch")
    doc = json.loads(raw)
    if doc["season"] != source[5:] or doc["version"] != "HAPM v2":
        raise ValueError("HAPM season mismatch")
    return [dict(zip(doc["columns"], values, strict=True)) for values in doc["rows"]]


def hapm_rows(target, source):
    from app.db import db_session
    with db_session(target) as db:
        row = db.execute("SELECT data FROM model_cache WHERE name=?",
                         ("gd-luma-hapm-v2-"+source[5:],)).fetchone()
    if row is None:
        raise ValueError("missing HAPM season")
    return decode_hapm(row["data"], source)


def page():
    from flask import abort, render_template, request
    from personal_access import personal_mode_enabled
    from app.db import is_postgres
    from golden_data import nba_season_pack
    if not personal_mode_enabled():
        abort(404)
    source = request.args.get("source", "model")
    if source not in ("model", "history", "recent", *HAPM, *ARC):
        source = "model"
    recent = source == "recent"
    from golden_data.manual_line import filters, observed, METRICS
    cfg = filters(request.args)
    captured = None
    hapm = source in HAPM
    arc = source in ARC
    model = source != "history"
    query = request.args.get("q", "")[:80]
    only_played = not recent and not hapm and not arc and request.args.get("played") == "1"
    page_number = request.args.get("page", 1, type=int)
    target = os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    rows, error = (), False
    try:
        if not is_postgres(target):
            raise ValueError("private persistent database required")
        if recent:
            from golden_data import multi_source as ms
            now = ms.datetime.now(ms.UTC)
            snapshot = ms.get_snapshot("nba", now)
            if not snapshot:
                raise ValueError("recent data unavailable")
            captured = ms.dt(snapshot["captured"]).astimezone(ms.BOG).strftime("%d/%m/%Y %H:%M")
            rows = ms.trend_rows(snapshot["games"], cfg["window"], cfg["venue"], now)
        elif hapm:
            rows = hapm_rows(target, source)
        elif arc:
            rows = arc_rows(target, source)
        elif model:
            rows = luma_rows(target)
        else:
            manifest = nba_season_pack.summary(target)
            if manifest.get("state") != "available":
                raise ValueError("season archive unavailable")
            rows = nba_season_pack.player_rows(target, "", manifest)
    except Exception as exc:
        LOG.warning("NBA player directory: %s", type(exc).__name__)
        error = True
    subset, count, number, pages = select_page(rows, query, page_number, only_played, model)
    if recent:
        subset = [dict(r, analysis=observed(r["games"],cfg)) for r in subset]
    return render_template("nba_catalog.html", cfg=cfg, metrics=METRICS, source=source, recent=recent, captured=captured, hapm=hapm, arc=arc, model=model, query=query, count=count,
                           total=len(rows), number=number, pages=pages, played=only_played, error=error,
                           cards=[decorate(r, model) for r in subset], luma_source=SOURCE, license_url=LICENSE,
                           historical_source=nba_season_pack.SOURCE, historical_license=nba_season_pack.LICENSE,
                           historical_credit=nba_season_pack.CREDIT)
