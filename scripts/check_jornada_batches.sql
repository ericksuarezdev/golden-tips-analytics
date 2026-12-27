WITH scopes AS (
 SELECT league,kind FROM (VALUES ('nba'),('epl'),('laliga')) l(league)
 CROSS JOIN (VALUES ('scores'),('odds')) k(kind)
), batches AS (
 SELECT s.*, c.updated, c.data::jsonb AS games
 FROM scopes s LEFT JOIN public.model_cache c
 ON c.name='golden-day-v1-'||s.league||'-'||s.kind
), eligible AS (
 SELECT b.league,b.kind,b.updated,e.key AS event_id
 FROM batches b CROSS JOIN LATERAL jsonb_each(b.games) e
 WHERE CASE WHEN kind='scores' THEN jsonb_typeof(e.value->'score')='array'
 ELSE (e.value->'market'->>'count')::int >= 2 END
), totals AS (
 SELECT b.league,b.kind,b.updated,count(e.event_id) AS expected,
        count(j.external_id) AS persisted
 FROM batches b LEFT JOIN eligible e USING(league,kind,updated)
 LEFT JOIN public.golden_day_observations j ON j.source='the-odds-api'
 AND j.league=b.league AND j.kind=b.kind AND j.external_id=e.event_id
 AND j.observed_at=b.updated
 GROUP BY b.league,b.kind,b.updated
)
SELECT *,expected-persisted AS missing,
 CASE WHEN updated IS NULL THEN 'absent'
 WHEN updated::timestamptz > now()+interval '5 minutes' THEN 'future'
 WHEN updated::timestamptz < now()-interval '36 hours' THEN 'stale'
 WHEN persisted < expected THEN 'partial'
 WHEN expected=0 THEN 'no_eligible_events'
 ELSE 'complete' END AS state
FROM totals ORDER BY league,kind;
