-- Private aggregate counts. Observed samples do not establish consecutive appearances.
WITH dates AS (
 SELECT (now() AT TIME ZONE 'America/Bogota')::date AS today
), bounds AS (
 SELECT (date_trunc('year',today-interval '6 months')-interval '6 months')::date::text AS first_day,today::text AS stop FROM dates
), boxes AS (
 SELECT p.player_id,external_id AS gid,game_date AS day,team=home_team AS local_game,p.metrics::jsonb AS stats
 FROM golden_detail_players p JOIN golden_detail_games USING(source,competition,external_id)
 CROSS JOIN bounds WHERE source='dunkapi' AND competition='nba' AND team IN(home_team,away_team)
 AND game_date>=first_day AND game_date<stop AND p.metrics::jsonb ?& ARRAY['pts','reb','ast']
 AND jsonb_typeof(p.metrics::jsonb->'minutes')='number' AND p.metrics::jsonb->'minutes'>'0'::jsonb
), logs AS (
 SELECT data::jsonb->>'player_id' AS player_id,j->>'id' AS gid,j->>'day' AS day,(j->>'home')::boolean AS local_game,j AS stats
 FROM model_cache CROSS JOIN bounds CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN name LIKE 'gd-nba-log-v1-%' THEN data::jsonb->'games' END) j
 WHERE name LIKE 'gd-nba-log-v1-%' AND name='gd-nba-log-v1-'||(data::jsonb->>'player_id')
 AND data::jsonb->>'source'='https://dunkapi.com/docs/get-player-games'
 AND j->>'day'>=first_day AND j->>'day'<stop
), joined AS (
 SELECT player_id,gid,coalesce(l.stats,b.stats) AS stats,b.gid IS NOT NULL AND l.gid IS NOT NULL AS overlap_game,
 b.gid IS NOT NULL AND l.gid IS NOT NULL AND (b.day<>l.day OR b.local_game<>l.local_game OR EXISTS(
 SELECT FROM unnest(ARRAY['pts','reb','oreb','dreb','ast','stl','blk','pf','fgm','fga','tpm','tpa','ftm','fta','minutes','to']) k
 WHERE b.stats ? k AND l.stats ? k AND b.stats->k<>l.stats->k)) AS conflict
 FROM boxes b FULL JOIN logs l USING(player_id,gid)
), samples AS (
 SELECT player_id,metric,count(DISTINCT gid) AS n FROM joined CROSS JOIN unnest(ARRAY['pts','reb','ast','tpm']) metric
 WHERE NOT conflict AND jsonb_typeof(stats->metric)='number' GROUP BY player_id,metric
)
SELECT metric,count(*) players,sum(n) observations,max(n) largest,count(*) FILTER(WHERE n>=5) ge5,count(*) FILTER(WHERE n>=10) ge10,count(*) FILTER(WHERE n>=20) ge20,
 (SELECT count(*) FROM joined WHERE overlap_game) duplicated_games,(SELECT count(*) FROM joined WHERE conflict) conflicts
 FROM samples GROUP BY metric ORDER BY metric;
