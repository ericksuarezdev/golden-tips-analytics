-- Private detail layer. No raw feed, no provider odds, no logos.
CREATE TABLE IF NOT EXISTS golden_detail_games (
 source TEXT NOT NULL CHECK(source IN ('puck-nightly','dunkapi','strikerapi','puckapi')),
 competition TEXT NOT NULL, external_id TEXT NOT NULL, game_date TEXT NOT NULL,
 season TEXT NOT NULL, home_team TEXT NOT NULL, away_team TEXT NOT NULL,
 home_score INTEGER, away_score INTEGER,
 metrics TEXT NOT NULL, source_url TEXT NOT NULL, license_url TEXT NOT NULL,
 revision TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(source,competition,external_id),
 CHECK(home_team<>away_team),
 CHECK(home_score IS NULL OR home_score>=0), CHECK(away_score IS NULL OR away_score>=0)
);
CREATE INDEX IF NOT EXISTS golden_detail_games_date ON golden_detail_games(source,competition,game_date);
CREATE TABLE IF NOT EXISTS golden_detail_players (
 source TEXT NOT NULL, competition TEXT NOT NULL, external_id TEXT NOT NULL,
 player_id TEXT NOT NULL, player_name TEXT NOT NULL, team TEXT NOT NULL,
 metrics TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(source,competition,external_id,player_id),
 FOREIGN KEY(source,competition,external_id) REFERENCES golden_detail_games(source,competition,external_id)
);
CREATE INDEX IF NOT EXISTS golden_detail_players_id ON golden_detail_players(source,competition,player_id);
CREATE TABLE IF NOT EXISTS golden_detail_quota (
 source TEXT NOT NULL, period TEXT NOT NULL, used INTEGER NOT NULL CHECK(used>=0),
 PRIMARY KEY(source,period)
);
CREATE TABLE IF NOT EXISTS golden_detail_runs (
 source TEXT NOT NULL, competition TEXT NOT NULL, cycle TEXT NOT NULL,
 state TEXT NOT NULL, game_count INTEGER NOT NULL, player_count INTEGER NOT NULL,
 observed_at TEXT NOT NULL, PRIMARY KEY(source,competition,cycle)
);
