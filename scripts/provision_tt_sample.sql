CREATE TABLE IF NOT EXISTS golden_tt_sample (
 match_id TEXT PRIMARY KEY,
 played TEXT NOT NULL,
 league TEXT NOT NULL,
 player_a TEXT NOT NULL,
 player_b TEXT NOT NULL,
 sets_a INTEGER NOT NULL CHECK(sets_a BETWEEN 0 AND 4),
 sets_b INTEGER NOT NULL CHECK(sets_b BETWEEN 0 AND 4),
 elo_a REAL NOT NULL, elo_b REAL NOT NULL,
 p_a REAL NOT NULL CHECK(p_a BETWEEN 0 AND 1),
 revision TEXT NOT NULL,
 imported_at TEXT NOT NULL,
 CHECK(player_a<>player_b AND sets_a<>sets_b)
);
