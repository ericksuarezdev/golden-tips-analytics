-- Additive private archive, source-specific IDs, no cross-provider merging.
CREATE TABLE IF NOT EXISTS golden_open_games (
 source TEXT NOT NULL CHECK(source IN ('nflverse','retrosheet')),
 external_id TEXT NOT NULL, sport TEXT NOT NULL CHECK(sport IN ('nfl','mlb')),
 season INTEGER NOT NULL, game_date TEXT NOT NULL, phase TEXT NOT NULL,
 home_team TEXT NOT NULL, away_team TEXT NOT NULL,
 home_score INTEGER NOT NULL CHECK(home_score>=0), away_score INTEGER NOT NULL CHECK(away_score>=0),
 metrics TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(source,external_id), CHECK(home_team<>away_team)
);
CREATE INDEX IF NOT EXISTS golden_open_games_sport_date ON golden_open_games(sport,game_date);
CREATE TABLE IF NOT EXISTS golden_open_player_games (
 source TEXT NOT NULL CHECK(source='nflverse'), external_id TEXT NOT NULL,
 player_id TEXT NOT NULL, player_name TEXT NOT NULL, team TEXT NOT NULL,
 position TEXT NOT NULL, metrics TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(source,external_id,player_id,team),
 FOREIGN KEY(source,external_id) REFERENCES golden_open_games(source,external_id)
);
CREATE INDEX IF NOT EXISTS golden_open_player_name ON golden_open_player_games(player_name);
CREATE TABLE IF NOT EXISTS golden_open_imports (
 source TEXT NOT NULL CHECK(source IN ('nflverse','retrosheet')), kind TEXT NOT NULL,
 season INTEGER NOT NULL, source_url TEXT NOT NULL, license_url TEXT NOT NULL,
 checksum TEXT NOT NULL, row_count INTEGER NOT NULL CHECK(row_count>0),
 observed_at TEXT NOT NULL,
 PRIMARY KEY(source,kind,season)
);
