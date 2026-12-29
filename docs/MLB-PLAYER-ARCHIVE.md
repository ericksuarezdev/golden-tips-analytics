# Retrosheet: individual MLB game statistics (pre-import audit)

Official references:
- https://www.retrosheet.org/downloads/csvdownloads.html
- https://www.retrosheet.org/downloads/csvcontents.html
- https://www.retrosheet.org/downloads/csvoverview.html
- https://www.retrosheet.org/downloads/2026/2026csvs.zip

Retrosheet's download page permits use of its data with prominent required attribution. Use the current notice in every applicable Golden display/export before ingesting player data:

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at 20 Sunset Rd., Newark, DE 19711.

The new audit **does not import** or store the source files, player identities, or raw rows. It downloads one verified annual URL into bounded memory, parses the documented batting and pitching CSVs, and reports only aggregate coverage, duplicate keys, availability of selected stats, and projected size of metric JSON. The command also reconciles regular-season player-game keys, teams, opponents and dates against the archive's gameinfo finals; it derives the existing Golden game-log key without persisting it. No paid API, no database credentials or mutations. CI does not upload this archive.

`python scripts/probe_retrosheet_csv.py --year 2026`
or provide `--archive /path/to/2026csvs.zip` to test offline.

Production import gates:

1. Verify the actual ZIP and CSV format using the audit. Resolve duplicate player-game-team keys, including lineup slots, and distinguish missing counts from explicit zeros. Use only Retrosheet's value rows; don't conflate upper/lower/official discrepancies or count a two-way player twice.
2. Confirm gameinfo matches against the existing stored GL scores, correct doubleheaders, AL/NL teams, date and phase. Keep source-specific IDs; do not infer identity by player name. Join to the existing Retrosheet game-log keys using validated game date, home team and game number. Postseason records require an explicitly matched game row, not a guess.
3. Limit to a five-year moving date window, latest season first. Compare actual row-size projections against Neon usage and its free quota, allowing space for indexes, current Golden Data, and growth. Use bounded season batches, conservative storage cap, provenance and checksum, idempotent writes and post-import count validation. No deletion of existing history or paid tier changes.
4. Extend the private view and attribution only when real rows have persisted; report coverage per season and role. Add fielding only after the matching scheme is proven (a player's multiple fielding positions are not duplicate player-games).

## Read-only comparison to Golden's stored regular-season GL

The audit prints a digest of date-home-doubleheader keys and both teams/scores.
Compare with the same deterministic ordering in PostgreSQL before importing:

```sql
SELECT count(*) AS games,
 encode(sha256(convert_to(string_agg(
    external_id || '|' || home_team || '|' || away_team || '|' ||
    home_score::text || '|' || away_score::text || '|' || game_date,
    E'\n' ORDER BY external_id COLLATE "C"), 'UTF8')), 'hex') AS digest
FROM golden_open_games
WHERE source='retrosheet' AND sport='mlb' AND phase='REG' AND season=2026;
```

A count match alone does not verify identity. If digests differ, diagnose and
reconcile exact records within a private environment; never silently coerce a
game or roster into a mismatched key.

## Importer implementation and activation gate

`golden_data/mlb_players.py` normalizes selected batting and pitching fields into
one player/team/game row, with display names joined by source IDs. A whole-season
exact match to the stored game scores and teams is required. A private additive
archive table and idempotent import record keep provenance; existing NFL/MLB
games are not modified. The historical loader chooses the latest incomplete
season and processes at most one season each UTC day after activation.

The application does **not** activate this loader by default. After CI validates
the real archive, provision `scripts/provision_mlb_players.sql`, verify storage
and access role, and enable `GOLDEN_MLB_PLAYER_ARCHIVE=1` on the private Render
service. Inspect the actual persisted counts before marking the import complete.
The importer stops before the conservative 600 MB branch budget (the verified
project branch cap is 1 GiB at the time of this audit). Never upgrade the plan,
delete existing rows, or claim complete coverage. Current code imports only
regular-season data matched to the stored game logs; later add fielding,
postseason, and refreshed annual archives after validation.
