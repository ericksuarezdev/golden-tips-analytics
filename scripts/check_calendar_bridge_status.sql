-- Private operational monitor. No sports payloads, credentials or writes.
-- The row is deliberately independent of the Jornada/cache revision keys.
-- scope_counts are outcomes in the configured canonical events database,
-- not a count in the local Jornada ledger. NULL means older telemetry.
WITH report AS (
 SELECT c.updated, c.data::jsonb AS status
 FROM (VALUES ('golden-calendar-bridge-status-v1')) AS key(name)
 LEFT JOIN public.model_cache c ON c.name=key.name
)
SELECT updated AS run_started_at,
 status->>'finished_at' AS run_finished_at,
 status->>'state' AS run_state,
 status->'counts' AS counts,
 status->'scope_counts' AS canonical_scope_counts,
 status->>'error_type' AS error_type,
 status->>'source_mode' AS calendar_source_mode,
 status->>'matched_scopes' AS receipt_scopes,
 CASE WHEN updated IS NULL THEN 'absent'
      WHEN updated::timestamptz > now()+interval '5 minutes' THEN 'future'
      WHEN updated::timestamptz < now()-interval '36 hours' THEN 'stale'
      WHEN status->>'state'='started' THEN 'incomplete'
      WHEN status->>'state' IN ('error','missing_canonical') THEN 'failed'
      WHEN status->>'state' IN ('waiting_receipt','partial_receipts') THEN status->>'state'
      WHEN status->>'state'='no_candidates' THEN 'no_candidates'
      WHEN status->>'state'='ok' AND (status->'counts'->>'conflicts')::int > 0 THEN 'conflicts'
      WHEN status->>'state'='ok' THEN 'completed'
      ELSE 'unknown' END AS health
FROM report;

