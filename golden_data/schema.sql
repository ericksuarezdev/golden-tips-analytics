-- Golden Data V1: additive schema, SQLite and PostgreSQL compatible.
CREATE TABLE IF NOT EXISTS gd_sources (
 source_id TEXT PRIMARY KEY, source_url TEXT NOT NULL,
 license_name TEXT NOT NULL, license_url TEXT,
 reviewed_at TEXT, approved INTEGER NOT NULL DEFAULT 0 CHECK(approved IN (0,1)),
 CHECK(approved=0 OR (reviewed_at IS NOT NULL AND license_url IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS gd_competitions (
 competition_id TEXT PRIMARY KEY, sport TEXT NOT NULL, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gd_seasons (
 competition_id TEXT NOT NULL REFERENCES gd_competitions(competition_id),
 season TEXT NOT NULL, PRIMARY KEY(competition_id,season)
);
CREATE TABLE IF NOT EXISTS gd_teams (
 team_id TEXT PRIMARY KEY, sport TEXT NOT NULL, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gd_matches (
 source_id TEXT NOT NULL REFERENCES gd_sources(source_id),
 external_id TEXT NOT NULL, competition_id TEXT NOT NULL, season TEXT NOT NULL,
 home_id TEXT NOT NULL REFERENCES gd_teams(team_id),
 away_id TEXT NOT NULL REFERENCES gd_teams(team_id),
 match_date TEXT NOT NULL, kickoff_utc TEXT, status TEXT NOT NULL,
 home_score INTEGER CHECK(home_score>=0), away_score INTEGER CHECK(away_score>=0),
 observed_at TEXT NOT NULL,
 PRIMARY KEY(source_id,external_id),
 FOREIGN KEY(competition_id,season) REFERENCES gd_seasons(competition_id,season),
 CHECK(home_id<>away_id),
 CHECK(status<>'finished' OR (home_score IS NOT NULL AND away_score IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS gd_match_comp_date ON gd_matches(competition_id,match_date);
CREATE TABLE IF NOT EXISTS gd_players (
 player_id TEXT PRIMARY KEY, sport TEXT NOT NULL, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gd_player_stats (
 source_id TEXT NOT NULL, external_id TEXT NOT NULL,
 player_id TEXT NOT NULL REFERENCES gd_players(player_id),
 metric TEXT NOT NULL, value REAL NOT NULL,
 PRIMARY KEY(source_id,external_id,player_id,metric),
 FOREIGN KEY(source_id,external_id) REFERENCES gd_matches(source_id,external_id)
);
CREATE TABLE IF NOT EXISTS gd_profiles (
 source_id TEXT NOT NULL REFERENCES gd_sources(source_id),
 competition_id TEXT NOT NULL, season TEXT NOT NULL,
 player_key TEXT NOT NULL, player_name TEXT NOT NULL, team TEXT NOT NULL,
 metrics TEXT NOT NULL,
 PRIMARY KEY(source_id,competition_id,season,player_key,team),
 FOREIGN KEY(competition_id,season) REFERENCES gd_seasons(competition_id,season)
);
CREATE INDEX IF NOT EXISTS gd_archive ON gd_matches(source_id,competition_id,season,match_date);
