"""CI only: validate real source parsing, no production DB or file persistence."""
from datetime import date
import io
import zipfile
import json
from golden_data.mlb_players import parse
from scripts.probe_retrosheet_csv import fetch,game_index,inspect

def main():
    year=2026
    raw=fetch(year)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        stored={g[0]:g[1:6] for g in game_index(archive,year).values()}
    result=inspect(raw,year,verify_games=True)
    print(json.dumps(result,indent=2,sort_keys=True))
    rows=parse(raw,year,date(2026,12,29),stored)
    assert len(rows)==result["tables"]["batting"]["counts"]["regular_gameinfo_matched"]
    print(json.dumps({"games":len(stored),"normalized_player_games":len(rows),
        "pitching_rows":sum("p_k" in row["metrics"] for row in rows.values()),
        "digest":result["regular_final_gameinfo_sha256"]}))
if __name__=="__main__": main()
