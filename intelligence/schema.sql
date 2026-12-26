BEGIN;
CREATE SCHEMA IF NOT EXISTS di;
SET LOCAL search_path=di,pg_catalog;
CREATE TABLE IF NOT EXISTS sources(
 id text PRIMARY KEY, terms text NOT NULL, reviewed date NOT NULL,
 allow_results boolean NOT NULL DEFAULT false, public_export boolean NOT NULL DEFAULT false);
INSERT INTO sources VALUES
 ('openfootball','https://github.com/openfootball/football.json/blob/d2e7f3a19cc33c927bc094a6206e6251475cfa20/LICENSE.md','2026-12-25',true,false),
 ('wikidata','https://www.wikidata.org/wiki/Wikidata:Licensing','2026-12-25',false,false),
 ('south','https://github.com/openfootball/south-america/blob/87c56de7a684f1de9e907e22ea09e990284a3e93/LICENSE.md','2026-12-25',true,false),
 ('worldcup','https://github.com/openfootball/worldcup.json/blob/80111f3af1dc58cadda66ac90f139cd440ad1dd4/LICENSE.md','2026-12-25',true,false),
 ('euro','https://github.com/openfootball/euro.json/blob/7bbf6309bdda6896d6bb9ca218c1e15eaf418ce3/LICENSE.md','2026-12-25',true,false),
 ('champions-league','https://github.com/openfootball/champions-league/blob/abfaeddc2ee3d14f99ecc163c9ddb46cb4d67cef/LICENSE.md','2026-12-25',true,false),
 ('internationals','https://github.com/openfootball/internationals/blob/a29e7cc0bbc8da452bf89f35a8f85b1df11f2015/LICENSE.md','2026-12-25',true,false)
ON CONFLICT DO NOTHING;
UPDATE sources SET allow_results=false,public_export=false WHERE id='bdl';
CREATE OR REPLACE VIEW permitted AS SELECT * FROM sources WHERE allow_results AND id IN ('openfootball','worldcup','south','euro','internationals','champions-league');
CREATE TABLE IF NOT EXISTS competitions(id text PRIMARY KEY, name text UNIQUE NOT NULL, sport text NOT NULL CHECK(sport IN ('football','nba')));
INSERT INTO competitions SELECT id,name,CASE WHEN id='nba' THEN 'nba' ELSE 'football' END FROM (VALUES
 ('nba','NBA'),('en.1','Premier League'),('es.1','LaLiga'),('de.1','Bundesliga'),
 ('it.1','Serie A'),('fr.1','Ligue 1'),('co.1','Primera A Colombia'),('uefa.cl','Champions League'),
 ('uefa.el','Europa League'),('uefa.co','Conference League'),('euro','Eurocopa'),
 ('copa','Copa América'),('wc','Mundial'),('cwc','Mundial de Clubes'),
 ('lib','Copa Libertadores'),('sud','Copa Sudamericana'),('nl.1','Eredivisie'),
 ('pt.1','Primeira Liga'),('br.1','Brasileirão'),('en.2','Championship')) a(id,name)
 ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS seasons(competition text REFERENCES competitions, yr int CHECK(yr BETWEEN 1850 AND 2200), PRIMARY KEY(competition,yr));
CREATE OR REPLACE VIEW recent AS SELECT * FROM (SELECT *,dense_rank() over(partition by competition order by yr desc) AS priority FROM seasons) s WHERE priority<=3;
CREATE TABLE IF NOT EXISTS teams(id text PRIMARY KEY, source text NOT NULL REFERENCES sources, name text NOT NULL CHECK(trim(name)<>''));
CREATE TABLE IF NOT EXISTS players(id text PRIMARY KEY, source text NOT NULL REFERENCES sources, name text NOT NULL);
CREATE TABLE IF NOT EXISTS games(
 id text PRIMARY KEY, source text NOT NULL REFERENCES sources, competition text NOT NULL, yr int NOT NULL,
 home text NOT NULL REFERENCES teams, away text NOT NULL REFERENCES teams, day date NOT NULL,
 CHECK(home<>away), FOREIGN KEY(competition,yr) REFERENCES seasons,
 UNIQUE(competition,yr,home,away,day));
CREATE TABLE IF NOT EXISTS results(
 game text REFERENCES games, seen timestamptz DEFAULT clock_timestamp(), h int NOT NULL CHECK(h>=0), a int NOT NULL CHECK(a>=0),
 origin text NOT NULL, PRIMARY KEY(game,seen));
CREATE OR REPLACE VIEW latest AS SELECT DISTINCT ON(game) * FROM results ORDER BY game,seen DESC;
CREATE TABLE IF NOT EXISTS lineups(game text REFERENCES games, player text REFERENCES players, team text NOT NULL REFERENCES teams, starter boolean NOT NULL, source text NOT NULL REFERENCES sources, seen timestamptz NOT NULL, PRIMARY KEY(game,player,source,seen));
CREATE TABLE IF NOT EXISTS injuries(player text REFERENCES players, source text REFERENCES sources, seen timestamptz, available boolean NOT NULL, PRIMARY KEY(player,source,seen));
REVOKE ALL ON injuries FROM PUBLIC;
CREATE TABLE IF NOT EXISTS stats(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, game text NOT NULL REFERENCES games, team text NOT NULL REFERENCES teams, player text REFERENCES players, metric text NOT NULL, value numeric NOT NULL, source text NOT NULL REFERENCES sources, seen timestamptz NOT NULL, UNIQUE NULLS NOT DISTINCT(game,team,player,metric,source,seen));
CREATE TABLE IF NOT EXISTS odds(game text REFERENCES games, source text REFERENCES sources, book text, market text, selection text, seen timestamptz, price numeric NOT NULL CHECK(price>1 AND price<'Infinity'::numeric), PRIMARY KEY(game,source,book,market,selection,seen));
CREATE TABLE IF NOT EXISTS predictions(game text REFERENCES games, model text, cutoff timestamptz, selection text, probability numeric NOT NULL CHECK(probability BETWEEN 0 AND 1), lineage jsonb NOT NULL, PRIMARY KEY(game,model,cutoff,selection));
CREATE TABLE IF NOT EXISTS runs(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, stamp timestamptz DEFAULT now(), source text REFERENCES sources, origin text NOT NULL, changed int, error text);
CREATE INDEX IF NOT EXISTS games_history ON games(competition,day);
COMMIT;
