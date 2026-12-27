# Golden Data persistence audit — 2026-12-26 Colombia

Read-only Neon audit verified four supplemental model_cache data keys: Bundesliga 306 events / 126 finished; EPL 60 / 27; La Liga 38 / 19; NBA 227 / 107 / 43 box scores. Total 631 events, 279 finished. These are cache counts, not additive to the events table (817 previously verified). Captures around 02:49–02:51 UTC on Dec 27.

Main golden_data/multi_source.py uses a 36-hour TTL and 15-day SportScore window. Expired payloads are overwritten; this is not a permanent archive. Do not extend SportScore retention without explicit permission. OpenLigaDB ODbL data must remain separate with attribution and applicable share-alike obligations.

## Acceptance gates
- Verify current main and PR #31 checks, Render deployment and public display without raw feeds.
- Archive only datasets with explicit retention and reuse permission. Preserve source IDs, UTC timestamps, licence, attribution, capture time and revision provenance.
- Idempotent daily collection independent of page visits, bounded quotas, recovery of missed days, report actual persistent counts and freshness.
- Test duplicate imports, corrections, partial responses, missing values and failure recovery before production. Do not change production grants or schema without validated migration.
- Keep NFL/MLB/NHL/tennis/table tennis expansion independent of football/NBA beta; no restricted datasets, no paid resources.
