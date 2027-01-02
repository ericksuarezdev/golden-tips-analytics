-- Read-only coverage census of the authorized persistent sports layers in Neon.
-- Counts are source-scoped rows or observations, not a unique cross-source match total.
-- Zeros are actual row counts after successful queries, not missing player statistics.
-- The Neon events table is not proof of the app's separate DATABASE_URL destination.
-- NFL (nflverse) and MLB (Retrosheet) player tables have separate source-specific keys.
WITH
sports(sport) AS (VALUES ('football'),('nba'),('nfl'),('nhl'),('mlb'),('tennis'),('table_tennis'),('euroleague')),
local_day AS (SELECT (now() AT TIME ZONE 'America/Bogota')::date AS today),
date_window AS (SELECT (today-interval '5 years')::date::text AS cutoff,
 make_date(extract(year FROM today)::int-2-CASE WHEN extract(month FROM today)<7 THEN 1 ELSE 0 END,7,1)::text AS season_cutoff,
 -- NBA only: current and previous season. Keep archived rows in totals.
 make_date(extract(year FROM today)::int-1-CASE WHEN extract(month FROM today)<7 THEN 1 ELSE 0 END,7,1)::text AS nba_cutoff,
 make_date(extract(year FROM today)::int-2,1,1)::text AS annual_cutoff
 FROM local_day),
ref AS (
 SELECT sport,count(*) AS finals,max(game_date) AS last_date,
 count(*) FILTER(WHERE game_date<CASE WHEN sport='nba' THEN w.nba_cutoff WHEN sport IN ('euroleague','nhl','nfl') THEN w.season_cutoff WHEN sport IN ('mlb','tennis','table_tennis') THEN w.annual_cutoff ELSE w.cutoff END) AS outside
 FROM public.golden_reference_finals CROSS JOIN date_window w GROUP BY sport
),
open_games AS (
 SELECT sport,count(*) AS games,max(game_date) AS last_date,
 count(*) FILTER(WHERE game_date<CASE WHEN sport='nba' THEN w.nba_cutoff WHEN sport IN ('euroleague','nhl','nfl') THEN w.season_cutoff WHEN sport IN ('mlb','tennis','table_tennis') THEN w.annual_cutoff ELSE w.cutoff END) AS outside
 FROM public.golden_open_games CROSS JOIN date_window w GROUP BY sport
),
-- Source rules are explicit. These tables cannot be used to imply coverage of
-- every player in a match, or be joined by name or duplicated across sports.
open_player_keys AS (
 SELECT g.sport,p.source,p.external_id,g.game_date,p.observed_at
 FROM public.golden_open_player_games p JOIN public.golden_open_games g
 ON g.source=p.source AND g.external_id=p.external_id
 WHERE g.sport='nfl' AND p.source='nflverse'
 UNION ALL
 SELECT g.sport,p.source,p.external_id,g.game_date,p.observed_at
 FROM public.golden_mlb_player_games p JOIN public.golden_open_games g
 ON g.source=p.source AND g.external_id=p.external_id
 WHERE g.sport='mlb' AND p.source='retrosheet'
),
open_players AS (
 SELECT k.sport,count(*) AS player_rows,
 count(DISTINCT (k.source,k.external_id)) AS games_with_players,
 count(*) FILTER(WHERE k.game_date BETWEEN (CASE WHEN k.sport='nfl' THEN w.season_cutoff ELSE w.annual_cutoff END) AND l.today::text) AS player_rows_in_window,
 count(DISTINCT (k.source,k.external_id)) FILTER(WHERE k.game_date BETWEEN (CASE WHEN k.sport='nfl' THEN w.season_cutoff ELSE w.annual_cutoff END) AND l.today::text) AS games_with_players_in_window,
 max(k.observed_at) AS last_player_capture
 FROM open_player_keys k CROSS JOIN date_window w CROSS JOIN local_day l GROUP BY k.sport
),
detail AS (
 SELECT CASE WHEN source='strikerapi' THEN 'football' WHEN source='dunkapi' THEN 'nba'
 WHEN source IN ('puckapi','puck-nightly') THEN 'nhl' ELSE 'unclassified' END AS sport,
 count(*) AS games,count(*) FILTER(WHERE home_score IS NOT NULL AND away_score IS NOT NULL) AS finals,
 max(game_date) AS last_date,count(*) FILTER(WHERE game_date<CASE WHEN source='dunkapi' THEN w.nba_cutoff WHEN source IN ('puckapi','puck-nightly') THEN w.season_cutoff ELSE w.cutoff END) AS outside
 FROM public.golden_detail_games CROSS JOIN date_window w GROUP BY 1
),
detail_players AS (
 SELECT CASE WHEN source='strikerapi' THEN 'football' WHEN source='dunkapi' THEN 'nba'
 WHEN source IN ('puckapi','puck-nightly') THEN 'nhl' ELSE 'unclassified' END AS sport,
 count(*) AS player_rows,count(DISTINCT (source,competition,external_id)) AS games_with_players
 FROM public.golden_detail_players GROUP BY 1
),
day AS (
 SELECT CASE WHEN league IN ('epl','laliga') THEN 'football'
  WHEN source='the-odds-api' AND league IN ('tennis_atp_canadian_open', 'tennis_atp_china_open', 'tennis_atp_cincinnati_open', 'tennis_atp_japan_open', 'tennis_atp_shanghai_masters', 'tennis_atp_swiss_indoors', 'tennis_atp_us_open', 'tennis_atp_vienna_open', 'tennis_atp_washington_open', 'tennis_wta_canadian_open', 'tennis_wta_china_open', 'tennis_wta_cincinnati_open', 'tennis_wta_guadalajara_open', 'tennis_wta_monterrey_open', 'tennis_wta_ningbo_open', 'tennis_wta_pan_pacific_open', 'tennis_wta_singapore_open', 'tennis_wta_us_open', 'tennis_wta_washington_open', 'tennis_wta_wuhan_open') THEN 'tennis'
  ELSE league END AS sport,
 count(*) FILTER(WHERE kind='odds') AS odds_observations,
 count(DISTINCT (source,league,external_id)) FILTER(WHERE kind='odds') AS odds_events,
 count(*) FILTER(WHERE kind='scores') AS score_observations,
 count(DISTINCT (source,league,external_id)) FILTER(WHERE kind='scores') AS score_events,
 max(observed_at) FILTER(WHERE kind='odds') AS latest_odds,
 max(observed_at) FILTER(WHERE kind='scores') AS latest_scores
 FROM public.golden_day_observations GROUP BY 1
),
nba_props AS (
 -- The existing collector/table is exclusively the NBA prop rotation.
 SELECT 'nba' AS sport,count(*) AS observations,count(DISTINCT (source,event_id)) AS events,
 count(DISTINCT metric) AS markets,max(observed_at) AS latest
 FROM public.golden_player_prop_observations
),
editions AS (
 SELECT sport,count(*) AS editions,max(ends) AS last_end FROM public.golden_competition_editions GROUP BY sport
),
neon_events AS (
 SELECT sport,count(*) AS rows,
 count(*) FILTER(WHERE lower(status) IN ('scheduled','status_scheduled','ns')
   AND (CASE WHEN pg_input_is_valid(start_time,'timestamp with time zone') THEN start_time::timestamptz END) > now()
   AND (CASE WHEN pg_input_is_valid(start_time,'timestamp with time zone') THEN start_time::timestamptz END) <= now()+interval '7 days'
   AND (CASE WHEN pg_input_is_valid(updated_at,'timestamp with time zone') THEN updated_at::timestamptz END) BETWEEN now()-interval '48 hours' AND now()
   AND home_score IS NULL AND away_score IS NULL) AS fresh_upcoming
 FROM public.events GROUP BY sport
),
all_sports AS (
 SELECT sport FROM sports UNION SELECT sport FROM ref UNION SELECT sport FROM open_games
 UNION SELECT sport FROM detail UNION SELECT sport FROM detail_players UNION SELECT sport FROM day
 UNION SELECT sport FROM editions UNION SELECT sport FROM neon_events
)
SELECT s.sport,CASE WHEN s.sport='nba' THEN w.nba_cutoff WHEN s.sport IN ('euroleague','nhl','nfl') THEN w.season_cutoff WHEN s.sport IN ('mlb','tennis','table_tennis') THEN w.annual_cutoff ELSE w.cutoff END AS cutoff,
 COALESCE(r.finals,0) AS reference_final_rows,COALESCE(r.finals-r.outside,0) AS reference_rows_in_window,r.last_date AS reference_last_date,
 COALESCE(o.games,0) AS open_game_rows,o.last_date AS open_last_date,
 COALESCE(op.player_rows,0) AS open_player_game_rows,COALESCE(op.games_with_players,0) AS open_games_with_players,
 COALESCE(op.player_rows_in_window,0) AS open_player_game_rows_in_window,
 COALESCE(op.games_with_players_in_window,0) AS open_games_with_players_in_window,op.last_player_capture AS open_player_latest_capture,
 COALESCE(d.games,0) AS detail_game_rows,COALESCE(d.games-d.outside,0) AS detail_rows_in_window,COALESCE(d.finals,0) AS detail_final_rows,d.last_date AS detail_last_date,
 COALESCE(dp.player_rows,0) AS detail_player_rows,COALESCE(dp.games_with_players,0) AS detail_games_with_players,
 COALESCE(a.odds_observations,0) AS odds_observations,COALESCE(a.odds_events,0) AS odds_events,a.latest_odds,
 COALESCE(a.score_observations,0) AS score_observations,COALESCE(a.score_events,0) AS score_events,a.latest_scores,
 COALESCE(p.observations,0) AS nba_prop_observations,COALESCE(p.events,0) AS nba_prop_events,
 COALESCE(p.markets,0) AS nba_prop_markets,p.latest AS nba_prop_latest,
 COALESCE(e.editions,0) AS competition_edition_rows,e.last_end AS edition_latest_end,
 COALESCE(n.rows,0) AS neon_events_rows,COALESCE(n.fresh_upcoming,0) AS neon_fresh_upcoming_7d,
 COALESCE(r.outside,0)+COALESCE(o.outside,0)+COALESCE(d.outside,0) AS historical_rows_outside_window
FROM all_sports s CROSS JOIN date_window w
LEFT JOIN ref r USING(sport) LEFT JOIN open_games o USING(sport) LEFT JOIN open_players op USING(sport)
LEFT JOIN detail d USING(sport) LEFT JOIN detail_players dp USING(sport)
LEFT JOIN day a USING(sport) LEFT JOIN nba_props p USING(sport) LEFT JOIN editions e USING(sport)
LEFT JOIN neon_events n USING(sport)
ORDER BY s.sport;


