# Golden Data source review — 2026-12-26

Scope: football and NBA, 2024-25 through 2026-27. No new paid services.

| Source | Declared license | Integration decision |
|---|---|---|
| https://github.com/openfootball/football.json | CC0 | Candidate for historical import; retain provenance |
| https://github.com/openfootball/world | CC0 | Expand league coverage after format and completeness checks |
| https://github.com/openfootball/leagues | Public domain | Competition catalog, not a complete results feed |
| https://github.com/openfootball/worldcup | Public domain | Review existing cup coverage before importing |
| https://www.openligadb.de/en/license | ODbL 1.0 | Separate source storage; attribution, share-alike review, no logos |
| https://github.com/martj42/international_results | CC0 | Review upstream provenance and recent coverage before import |
| https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores | Upstream rights unverified | Hold pending rights review |
| https://huggingface.co/datasets/cbratkovics/nba-game-logs | CC0 label; card explicitly limits use to non-commercial personal portfolio | Exclude from public/commercial pipeline |

OpenLigaDB API terms: https://www.openligadb.de/en/terms-of-use . Data rights and API access are separate. Keep source-specific records and license metadata; evaluate ODbL obligations before public use of a derived database. Never import logos based solely on data license.

Acceptance: normalize competition/team identifiers, preserve original source IDs, compare final scores, quarantine conflicts, deduplicate, test idempotence, count accepted rows and verify public rights before publishing. No data import or production deployment is represented by this review.
