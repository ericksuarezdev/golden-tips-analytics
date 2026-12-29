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
