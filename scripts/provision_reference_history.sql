-- Additive, source-separated, private five-year reference archive.
CREATE TABLE IF NOT EXISTS golden_reference_imports (
 source TEXT NOT NULL CHECK(source IN ('openfootball-json','wiki-nba')),
 competition TEXT NOT NULL, season TEXT NOT NULL, checksum TEXT NOT NULL,
 source_url TEXT NOT NULL, license_url TEXT NOT NULL, attribution TEXT NOT NULL,
 revisions TEXT NOT NULL, row_count INTEGER NOT NULL CHECK(row_count>0),
 observed_at TEXT NOT NULL,
 PRIMARY KEY(source,competition,season,checksum)
);
CREATE TABLE IF NOT EXISTS golden_reference_finals (
 source TEXT NOT NULL, competition TEXT NOT NULL, season TEXT NOT NULL,
 sport TEXT NOT NULL CHECK(sport IN ('football','nba')),
 game_date TEXT NOT NULL, home_team TEXT NOT NULL, away_team TEXT NOT NULL,
 home_score INTEGER NOT NULL CHECK(home_score>=0), away_score INTEGER NOT NULL CHECK(away_score>=0),
 home_half INTEGER CHECK(home_half>=0), away_half INTEGER CHECK(away_half>=0),
 checksum TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(source,competition,season,game_date,home_team,away_team),
 FOREIGN KEY(source,competition,season,checksum) REFERENCES golden_reference_imports(source,competition,season,checksum),
 CHECK(home_team<>away_team), CHECK(home_half IS NULL OR home_half<=home_score), CHECK(away_half IS NULL OR away_half<=away_score)
);
CREATE INDEX IF NOT EXISTS golden_reference_finals_sport_date ON golden_reference_finals(sport,game_date);
