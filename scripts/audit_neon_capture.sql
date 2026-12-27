-- Golden Data / GTA-001, GTA-003. PostgreSQL, read-only.
-- Check persisted rows independently from mutable snapshots and job state.
-- Rows are provider records, not unique games across feeds. A new event
-- is not proof of a scheduled run. Updates may reuse existing event IDs.
WITH sports(sport) AS (
  VALUES ('football'), ('nba'), ('nfl'), ('nhl'), ('mlb'), ('tennis'), ('table_tennis')
), events_by_source AS (
  SELECT sport, source, count(*) AS records,
         count(*) FILTER (WHERE created_at >= now() - interval '24 hours'
                           AND created_at <= now()) AS inserted_24h,
         max(created_at) AS last_insert,
         count(*) FILTER (WHERE external_id IS NOT NULL)
           - count(DISTINCT external_id) AS repeated_ids
  FROM public.events GROUP BY sport, source
), observations AS (
  SELECT sport, source, count(*) AS records, max(played_at) AS latest_game
  FROM public.player_logs GROUP BY sport, source
), snapshots AS (
  SELECT name, updated::timestamptz AS captured, data::jsonb AS payload
  FROM public.model_cache WHERE name LIKE 'gd-supplemental-v1-%-data'
)
SELECT 'events' AS layer, s.sport AS scope, e.source, coalesce(e.records,0) AS records,
       e.inserted_24h, e.repeated_ids, e.last_insert AS recorded_at,
       CASE WHEN e.records IS NULL THEN 'absent'
            WHEN e.inserted_24h = 0 THEN 'no_new_rows_24h' ELSE 'new_rows' END AS state,
       NULL::text AS latest_game
FROM sports s LEFT JOIN events_by_source e USING (sport)
UNION ALL
SELECT 'player_logs', sport, source, records, NULL, NULL, NULL, 'observations', latest_game
FROM observations
UNION ALL
SELECT 'cache', name, NULL, CASE WHEN jsonb_typeof(payload->'games') = 'array' THEN jsonb_array_length(payload->'games') END, NULL, NULL, captured,
       CASE WHEN jsonb_typeof(payload->'games') IS DISTINCT FROM 'array' THEN 'missing'
            WHEN captured <= now() - interval '36 hours' THEN 'expired'
            WHEN payload->>'partial' = 'true' THEN 'partial' ELSE 'snapshot' END, NULL
FROM snapshots
UNION ALL
SELECT 'job_state', name, NULL, NULL, NULL, NULL, last_at::timestamptz,
       CASE WHEN last_at IS NULL THEN 'unknown/'
            WHEN last_at::timestamptz < now() - interval '24 hours' THEN 'older_than_24h/'
            ELSE 'recent/' END || coalesce(status,'unknown'), NULL
FROM public.job_state
ORDER BY layer, scope, source;
