"""Fetch finished OpenLigaDB fixtures into a separate ODbL JSON staging file.
No production writes or logo ingestion. Run manually with --output.
"""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import requests
from golden_data.history_window import eligible

SOURCE = 'https://api.openligadb.de'
LICENSE = 'https://www.openligadb.de/en/license'

def normalize(match):
    if match.get('matchIsFinished') is not True:
        return None
    finals = [r for r in match.get('matchResults', []) if r.get('resultTypeID') == 2]
    if len(finals) != 1:
        return None
    r = finals[0]
    scores = [r.get('pointsTeam1'), r.get('pointsTeam2')]
    if any(type(s) is not int or not 0 <= s <= 30 for s in scores):
        return None
    day = datetime.fromisoformat(match['matchDateTimeUTC'].replace('Z', '+00:00'))
    if day.tzinfo is None:
        day = day.replace(tzinfo=timezone.utc)
    if day > datetime.now(timezone.utc) or not eligible(day):
        return None
    return dict(source='openligadb', source_id=match['matchID'], league=match['leagueShortcut'], season=match['leagueSeason'], kickoff=day.isoformat(), home=match['team1']['teamName'], away=match['team2']['teamName'], home_score=scores[0], away_score=scores[1])

def collect(leagues, seasons):
    rows = {}
    with requests.Session() as session:
        for league in leagues:
            for season in seasons:
                response = session.get(f'{SOURCE}/getmatchdata/{league}/{season}', timeout=(5, 30))
                response.raise_for_status()
                for match in response.json():
                    row = normalize(match)
                    if row is not None:
                        key = row['source_id']
                        if key in rows and rows[key] != row:
                            raise ValueError(f'Conflicting source ID: {key}')
                        rows[key] = row
                time.sleep(2)
    return {'license': 'ODbL-1.0', 'license_url': LICENSE, 'attribution': 'Data from OpenLigaDB (www.openligadb.de), licensed under ODbL 1.0', 'fetched_at': datetime.now(timezone.utc).isoformat(), 'matches': list(rows.values())}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--league', action='append', required=True)
    parser.add_argument('--season', action='append', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    data = collect(args.league, args.season)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Staged {len(data['matches'])} finished matches")

if __name__ == '__main__':
    main()
