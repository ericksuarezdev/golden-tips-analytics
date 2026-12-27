-- Run only as the schema owner after review, before enabling writers.
-- No application role needs CREATE or ownership. No grants are applied here.
BEGIN;
SET LOCAL search_path = public;
CREATE TABLE IF NOT EXISTS golden_day_observations (
    source TEXT NOT NULL,
    league TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('odds','scores')),
    external_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    start_time TEXT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(source, league, kind, external_id, observed_at)
);
CREATE INDEX IF NOT EXISTS golden_day_lookup ON golden_day_observations(league, kind, external_id, observed_at);
CREATE TABLE IF NOT EXISTS golden_player_prop_observations (
            source TEXT NOT NULL,event_id TEXT NOT NULL,observed_at TEXT NOT NULL,
            start_time TEXT NOT NULL,home_team TEXT NOT NULL,away_team TEXT NOT NULL,
            metric TEXT NOT NULL,player TEXT NOT NULL,line REAL NOT NULL,payload TEXT NOT NULL,
            PRIMARY KEY(source,event_id,observed_at,metric,player,line));
COMMIT;
