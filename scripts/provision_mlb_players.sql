-- Additive source-specific MLB player archive. No deletion or changes to NFL.
CREATE TABLE IF NOT EXISTS golden_mlb_player_games (
 source TEXT NOT NULL CHECK(source='retrosheet'),
 external_id TEXT NOT NULL, player_id TEXT NOT NULL, player_name TEXT NOT NULL,
 team TEXT NOT NULL, metrics TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(source,external_id,player_id,team),
 FOREIGN KEY(source,external_id) REFERENCES golden_open_games(source,external_id)
);
CREATE INDEX IF NOT EXISTS golden_mlb_player_games_name ON golden_mlb_player_games(player_name);
-- Player history lookup spans several seasons. The game-first primary key
-- cannot efficiently satisfy the native player ID filter.
CREATE INDEX IF NOT EXISTS golden_mlb_player_games_player_id
 ON golden_mlb_player_games(source,player_id,external_id);
