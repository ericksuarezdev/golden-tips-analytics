-- Owner-only, read-only NBA market reference. Returns one aggregate JSON object.
-- PostgreSQL 16+ for pg_input_is_valid; does not grant access or export event rows.
WITH params AS (
  SELECT statement_timestamp() AS as_of, statement_timestamp()-interval '2160 hours' AS since
), parsed AS MATERIALIZED (
  SELECT external_id,kind,home_team,away_team,
    CASE WHEN observed_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$'
      AND pg_input_is_valid(observed_at,'timestamp with time zone')
      THEN observed_at::timestamptz END AS observed,
    CASE WHEN start_time ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$'
      AND pg_input_is_valid(start_time,'timestamp with time zone')
      THEN start_time::timestamptz END AS start,
    CASE WHEN pg_input_is_valid(payload,'jsonb') THEN payload::jsonb END AS body
  FROM golden_day_observations
  WHERE source='the-odds-api' AND league='nba' AND kind IN ('scores','odds')
), windowed AS MATERIALIZED (
  SELECT p.*,
    COALESCE(length(external_id) BETWEEN 1 AND 128 AND external_id=btrim(external_id)
      AND external_id ~ '^[[:print:]]+$',false) AS identity_valid,
    CASE WHEN body->>'oldest' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$'
      AND pg_input_is_valid(body->>'oldest','timestamp with time zone')
      THEN (body->>'oldest')::timestamptz END AS oldest,
    CASE WHEN jsonb_typeof(body->'score'->0)='number'
      AND body->'score'->>0 ~ '^[0-9]+$' THEN (body->'score'->>0)::numeric END AS home_score,
    CASE WHEN jsonb_typeof(body->'score'->1)='number'
      AND body->'score'->>1 ~ '^[0-9]+$' THEN (body->'score'->>1)::numeric END AS away_score,
    CASE WHEN jsonb_typeof(body->'rows'->0->'probability')='number'
      THEN (body->'rows'->0->>'probability')::numeric END AS home_prob,
    CASE WHEN jsonb_typeof(body->'rows'->1->'probability')='number'
      THEN (body->'rows'->1->>'probability')::numeric END AS away_prob,
    CASE WHEN jsonb_typeof(body->'count')='number' AND body->>'count' ~ '^[0-9]+$'
      THEN (body->>'count')::numeric END AS quote_count
  FROM parsed p CROSS JOIN params t
  WHERE p.observed IS NULL OR p.observed BETWEEN t.since AND t.as_of
  LIMIT 10001 -- A limited report never exposes a partial evaluation.
), normalized AS MATERIALIZED (
  SELECT *, COALESCE(observed IS NOT NULL AND start IS NOT NULL
    AND length(home_team) BETWEEN 1 AND 100 AND length(away_team) BETWEEN 1 AND 100
    AND home_team=btrim(home_team) AND away_team=btrim(away_team)
    AND home_team ~ '^[[:print:]]+$' AND away_team ~ '^[[:print:]]+$'
    AND lower(home_team)<>lower(away_team) AND jsonb_typeof(body)='object'
    AND CASE WHEN kind='scores' THEN
        observed>start AND (CASE WHEN jsonb_typeof(body->'score')='array'
          THEN jsonb_array_length(body->'score')=2 ELSE false END)
        AND home_score>0 AND home_score<500 AND away_score>0 AND away_score<500
        AND home_score<>away_score
      WHEN kind='odds' THEN
        observed<start AND oldest<=observed AND observed-oldest<=interval '12 hours'
        AND body->>'market'='h2h' AND body->>'region'='us' AND quote_count>=2
        AND (CASE WHEN jsonb_typeof(body->'rows')='array'
          THEN jsonb_array_length(body->'rows')=2 ELSE false END)
        AND body->'rows'->0->>'label'='Local' AND body->'rows'->1->>'label'='Visitante'
        AND home_prob>0 AND home_prob<1 AND away_prob>0 AND away_prob<1
        AND abs(home_prob+away_prob-1)<=0.00001
      ELSE false END,false) AS valid
  FROM windowed
), identities AS (
  SELECT external_id, bool_and(valid) AS all_valid,
    count(DISTINCT (home_team,away_team)) AS participants,
    min(start) AS earliest, max(start) AS latest,
    count(*) FILTER(WHERE kind='odds') AS odds_count,
    count(*) FILTER(WHERE kind='scores') AS final_count,
    count(DISTINCT (home_score,away_score)) FILTER(WHERE kind='scores') AS distinct_finals,
    min(observed) FILTER(WHERE kind='scores') AS earliest_final,
    min(home_score) FILTER(WHERE kind='scores') AS home_final,
    min(away_score) FILTER(WHERE kind='scores') AS away_final
  FROM normalized WHERE identity_valid GROUP BY external_id
), quote_times AS (
  SELECT i.external_id,max(n.observed) FILTER(WHERE n.kind='odds' AND n.observed<i.earliest) AS quote_time
  FROM identities i JOIN normalized n ON n.external_id=i.external_id AND n.identity_valid
  GROUP BY i.external_id
), quotes AS (
  SELECT q.external_id,count(DISTINCT n.home_prob) AS distinct_prob,min(n.home_prob) AS prob
  FROM quote_times q LEFT JOIN normalized n ON n.external_id=q.external_id
       AND n.identity_valid AND n.kind='odds' AND n.observed=q.quote_time
  GROUP BY q.external_id
), classified AS (
  SELECT i.*,q.prob::double precision AS probability,
    CASE WHEN NOT all_valid THEN 'invalid_events'
      WHEN participants<>1 OR latest-earliest>interval '5 minutes' THEN 'identity_conflicts'
      WHEN odds_count=0 THEN 'no_pregame' WHEN final_count=0 THEN 'no_final'
      WHEN distinct_finals<>1 THEN 'result_conflicts'
      WHEN earliest_final<=latest OR q.distinct_prob<>1 THEN 'temporal_conflicts'
      ELSE 'matched' END AS category,
    (home_final>away_final)::int AS outcome
  FROM identities i JOIN quotes q USING(external_id)
), row_counts AS (
  SELECT count(*) FILTER(WHERE observed IS NOT NULL) AS observations,
    count(*) AS all_rows,
    count(*) FILTER(WHERE NOT valid OR NOT identity_valid) AS invalid_records,
    count(*) FILTER(WHERE NOT identity_valid) AS invalid_identity_records
  FROM normalized
), counts AS (
  SELECT count(*) AS unique_ids,count(*) FILTER(WHERE category='matched') AS matched,
    count(*) FILTER(WHERE category='matched' AND earliest=latest) AS exact_start,
    count(*) FILTER(WHERE category='matched' AND earliest<>latest) AS minor_shift,
    count(*) FILTER(WHERE category='no_pregame') AS no_pregame,
    count(*) FILTER(WHERE category='no_final') AS no_final,
    count(*) FILTER(WHERE category='identity_conflicts') AS identity_conflicts,
    count(*) FILTER(WHERE category='result_conflicts') AS result_conflicts,
    count(*) FILTER(WHERE category='temporal_conflicts') AS temporal_conflicts,
    count(*) FILTER(WHERE category='invalid_events') AS invalid_events,
    avg(power(probability-outcome,2)) FILTER(WHERE category='matched') AS brier,
    avg(-(outcome*ln(greatest(1e-12,least(1-1e-12,probability)))+
      (1-outcome)*ln(1-greatest(1e-12,least(1-1e-12,probability)))))
      FILTER(WHERE category='matched') AS log_loss,
    avg(((probability>=0.5)=(outcome=1))::int) FILTER(WHERE category='matched') AS accuracy
  FROM classified
)
SELECT jsonb_build_object('source','The Odds API','sport','nba','market','h2h',
  'window_days',90,'since',to_char(t.since AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"'),
  'as_of',to_char(t.as_of AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"'),
  'max_shift_minutes',5,'min_evaluation_samples',200,
  'qualification','market_baseline_only',
  'status',CASE WHEN r.all_rows>10000 THEN 'limited' WHEN c.matched>=200 THEN 'evaluated' ELSE 'insufficient' END,
  'counts',CASE WHEN r.all_rows>10000 THEN jsonb_build_object(
    'observations',0,'unique_ids',0,'matched',0,'exact_start',0,'minor_shift',0,
    'no_pregame',0,'no_final',0,'identity_conflicts',0,'result_conflicts',0,
    'temporal_conflicts',0,'invalid_events',0,'invalid_records',0,'invalid_identity_records',0)
  ELSE jsonb_build_object('observations',r.observations,'unique_ids',c.unique_ids,
    'matched',c.matched,'exact_start',c.exact_start,'minor_shift',c.minor_shift,
    'no_pregame',c.no_pregame,'no_final',c.no_final,'identity_conflicts',c.identity_conflicts,
    'result_conflicts',c.result_conflicts,'temporal_conflicts',c.temporal_conflicts,
    'invalid_events',c.invalid_events,'invalid_records',r.invalid_records,
    'invalid_identity_records',r.invalid_identity_records) END,
  'metrics',CASE WHEN r.all_rows>10000 OR c.matched=0 THEN NULL ELSE
    jsonb_build_object('brier',c.brier,'log_loss',c.log_loss,'accuracy',c.accuracy,
                       'coin_flip_brier',0.25,'coin_flip_log_loss',ln(2::double precision)) END,
  'warning','Referencia retrospectiva de consenso prepartido, no pronóstico de Golden Bot ni prueba de rentabilidad. No se habilita liquidación automática.') AS report
FROM params t CROSS JOIN row_counts r CROSS JOIN counts c;
