"""Best-effort, once per active day. Apply only verified additions to the public copy."""
import os
import re
import logging
import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Lock, Thread
import requests
from app.db import db_session
from golden_data.import_json import import_file
from golden_data.sync_openfootball import LEAGUES, SOURCE

PIN = "d2e7f3a19cc33c927bc094a6206e6251475cfa20"
SEASON = "2026-27"
ROOT = "https://raw.githubusercontent.com/openfootball/football.json/"
log = logging.getLogger(__name__)
guard = Lock()
last = None
running = False


def read(url, limit=2000000):
    with requests.get(url, stream=True, timeout=(4, 12), allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError("upstream unavailable")
        data = bytearray()
        for block in r.iter_content(32768):
            data.extend(block)
            if len(data) > limit:
                raise ValueError("size limit")
        return bytes(data)


def validate(old, new, today):
    """Reject missing/duplicate pairings, changed finals, wrong seasons and future scores."""
    if not old or not isinstance(new, list) or len(old) != len(new):
        raise ValueError("unexpected count")
    known = {(r["home"],r["away"]):r for r in old}
    for item in new:
        row = known.pop((item["team1"],item["team2"]),None)
        day = date.fromisoformat(item["date"])
        if row is None or not date(2026,7,1)<=day<=date(2027,7,31):
            raise ValueError("unrecognized fixture")
        score = item.get("score")
        ft = score.get("ft") if isinstance(score,dict) else score
        if ft is not None and (day>today or not isinstance(ft,list) or len(ft)!=2 or
                               any(type(v) is not int or not 0<=v<=30 for v in ft)):
            raise ValueError("invalid final")
        if row["hg"] is not None and (ft!=[row["hg"],row["ag"]] or day.isoformat()!=row["day"]):
            raise ValueError("correction requires review")
    if known:
        raise ValueError("missing fixture")


def refresh(target):
    commit=json.loads(read("https://api.github.com/repos/openfootball/football.json/commits/master",5000000))["sha"]
    if not re.fullmatch("[0-9a-f]{40}",commit):
        raise ValueError("invalid revision")
    if commit==PIN:
        log.info("OpenFootball snapshot unchanged")
        return
    base=ROOT+commit+"/"
    if read(base+"LICENSE.md",50000)!=Path(__file__).with_name("data").joinpath("LICENSE.md").read_bytes():
        raise ValueError("license change")
    for league,filename in LEAGUES.items():
        try:
            raw=read(base+SEASON+"/"+filename+".json")
            with db_session(target) as db:
                old=db.execute("""SELECT h.name AS home,a.name AS away,m.match_date AS day,
                    m.home_score AS hg,m.away_score AS ag FROM gd_matches m
                    JOIN gd_teams h ON h.team_id=m.home_id JOIN gd_teams a ON a.team_id=m.away_id
                    WHERE source_id=? AND competition_id=? AND season=? AND status<>'superseded'""",
                    (SOURCE,league,SEASON)).fetchall()
            validate(old,json.loads(raw)["matches"],datetime.now(timezone.utc).date())
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"season.json"
                path.write_bytes(raw)
                import_file(target,path,SOURCE,league,SEASON,refresh=True)
            log.info("OpenFootball %s accepted %s",league,commit)
        except Exception as exc:
            log.warning("OpenFootball %s retained baseline: %s",league,type(exc).__name__)


def run(target):
    # A failed provider must not suppress unrelated captures.
    def jornada():
        from golden_data.matchday import sync_current
        sync_current()

    def calendar():
        from golden_data.calendar_bridge import sync
        sync()

    def supplements():
        from golden_data.multi_source import schedule_all
        schedule_all()

    def extra():
        from golden_data.extended_capture import sync
        sync()

    def cups():
        from golden_data.cups import sync_partial
        sync_partial()

    def open_history():
        from golden_data.open_history import sync
        sync()

    def reference_history():
        from golden_data.reference_history import sync
        sync()

    def detail_stats():
        from golden_data.detail_stats import sync
        sync()

    def bot_training():
        from golden_data.bot_training import sync
        sync()

    for name, task in (("supplements", supplements), ("jornada", jornada), ("calendar", calendar),
                       ("extended", extra), ("cups", cups), ("open_history", open_history),
                       ("openfootball", lambda: refresh(target() if callable(target) else target)),
                       ("reference", reference_history), ("detail-stats", detail_stats), ("bot-training", bot_training)):
        try:
            task()
        except Exception as exc:
            log.warning("Archive stage %s failed: %s", name, type(exc).__name__)


def _worker(target):
    global running
    try:
        run(target)
    finally:
        with guard:
            running = False


def schedule(target):
    global last, running
    if os.getenv("RENDER") != "true" or os.getenv("GOLDEN_ARCHIVE_REFRESH", "1") != "1":
        return
    # Align with jornada-daily.yml. A delayed run must not block tomorrow's
    # earlier trigger. Persistent per-provider quota reservations still apply.
    with guard:
        cycle = (datetime.now(timezone.utc) - timedelta(hours=11, minutes=37)).date()
        if running or (last is not None and last >= cycle):
            return
        running = True
        try:
            Thread(target=_worker, args=(target,), daemon=True).start()
        except Exception as exc:
            running = False
            log.warning("Archive worker unavailable: %s", type(exc).__name__)
            return
        last = cycle


def start_worker_scheduler():
    """Start one lightweight scheduler after Gunicorn initializes its worker.

    The wake-up request is read-only; no private credentials, data, or trigger
    endpoint are exposed. Shared provider quotas continue to bound cold starts.
    The archive is seeded lazily, after the independent persistence stages.
    """
    if os.getenv("RENDER") != "true" or os.getenv("GOLDEN_ARCHIVE_REFRESH", "1") != "1":
        return False
    def poll():
        # Import and seed outside the worker startup path; an initialization
        # failure must not prevent the HTTP service from booting.
        def snapshot_target():
            from public_archive import snapshot_target as initialize
            return initialize()

        stop = Event()
        while not stop.is_set():
            try:
                schedule(snapshot_target)
            except Exception as exc:
                log.warning("Archive scheduler %s", type(exc).__name__)
            stop.wait(60)

    try:
        Thread(target=poll, name="golden-daily-scheduler", daemon=True).start()
    except Exception as exc:
        log.warning("Archive scheduler unavailable: %s", type(exc).__name__)
        return False
    return True



