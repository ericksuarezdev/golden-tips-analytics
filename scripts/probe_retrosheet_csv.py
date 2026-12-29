"""Inspect a current Retrosheet season archive without importing or retaining rows.

Downloads only the selected official annual ZIP, in memory. Logs counts and
schema diagnostics, not names, IDs, raw CSV, or credentials. No database
connection. See docs/MLB-PLAYER-ARCHIVE.md for intended next import gate.
"""
import argparse
import collections
import csv
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

BASE = "https://www.retrosheet.org/downloads"
MAX_ZIP = 80_000_000
MAX_MEMBER = 100_000_000
MAX_ROWS = 250_000
METRICS = {
    "batting": ("b_pa","b_ab","b_h","b_d","b_t","b_hr","b_r","b_rbi","b_w","b_k","b_sb"),
    "pitching": ("p_ipouts","p_bfp","p_h","p_hr","p_r","p_er","p_w","p_k"),
}
IDENTITY = ("gid","id","team","stattype","date","gametype","opp")

def season_url(year):
    if not 2021 <= year <= date.today().year:
        raise ValueError("season is outside intended research bounds")
    return f"{BASE}/{year}/{year}csvs.zip"

def fetch(year):
    request = urllib.request.Request(season_url(year), headers={"User-Agent":"GoldenTipsAnalytics/1.0 (archive audit)"})
    with urllib.request.urlopen(request, timeout=40) as response:
        target=urlparse(response.geturl())
        if target.scheme != "https" or target.hostname not in {"retrosheet.org","www.retrosheet.org"}:
            raise ValueError("unexpected archive origin")
        blob=response.read(MAX_ZIP+1)
    if not blob or len(blob)>MAX_ZIP:
        raise ValueError("archive size outside limit")
    return blob

def integer(val):
    if val is None or val.strip() in ("","NA"):
        return None
    if not re.fullmatch(r"\d+(?:\.0+)?",val.strip()):
        raise ValueError("unexpected counting statistic")
    value=int(val.strip().split(".")[0])
    if value>1000: raise ValueError("count exceeds plausible bound")
    return value

def inspect(raw, year):
    if len(raw)>MAX_ZIP: raise ValueError("archive too large")
    result={"year":year,"compressed_bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"tables":{}}
    keysets={}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members=archive.infolist()
        if len(members)>30: raise ValueError("unexpected archive member count")
        for role,fields in METRICS.items():
            # Accept an optional year prefix/suffix, but never extract a file.
            matches=[m for m in members if re.fullmatch(fr"(?:{year})?{role}(?:{year})?\.csv",PurePosixPath(m.filename).name.lower())]
            if len(matches)!=1: raise ValueError(f"{role}: missing or ambiguous CSV")
            member=matches[0]
            if member.file_size>MAX_MEMBER: raise ValueError(f"{role}: expansion too large")
            counts=collections.Counter()
            phases=collections.Counter()
            present=collections.Counter()
            unique=set()
            total_payload=0
            with archive.open(member) as f, io.TextIOWrapper(f,encoding="utf-8-sig",newline="") as stream:
                reader=csv.DictReader(stream)
                if not set(IDENTITY+fields).issubset(reader.fieldnames or ()):
                    raise ValueError(f"{role}: documented CSV schema differs")
                for row in reader:
                    counts["rows"]+=1
                    if counts["rows"]>MAX_ROWS: raise ValueError("season row cap exceeded")
                    if None in row or any(row.get(col) is None for col in IDENTITY+fields):
                        raise ValueError(f"{role}: malformed record")
                    if row["stattype"]!="value":
                        counts["non_value"]+=1
                        continue
                    phases[row["gametype"]]+=1
                    key=tuple(row[field] for field in ("gid","id","team"))
                    # Date/phase/identity are inspected but not logged. Do not
                    # assume unknown phase values represent regular season.
                    if not all(key) or not row["date"] or not row["opp"]:
                        counts["missing_identity"]+=1
                        continue
                    if key in unique:
                        counts["duplicate_identity"]+=1
                    unique.add(key)
                    metrics={}
                    for field in fields:
                        value=integer(row[field])
                        if value is not None:
                            present[field]+=1
                            metrics[field]=value
                    if not metrics:
                        counts["all_metrics_missing"]+=1
                    total_payload+=len(json.dumps(metrics,separators=(",",":")).encode())
            if not unique: raise ValueError(f"{role}: no identifiable player-games")
            keysets[role]=unique
            result["tables"][role]={"expanded_bytes":member.file_size,"counts":dict(counts),
                 "phases":dict(phases),"metric_presence":dict(present),"unique_player_team_games":len(unique),
                 "unique_games":len({key[0] for key in unique}),"metrics_json_bytes_before_deduplication":total_payload}
    result["combined_unique_player_team_games"]=len(set.union(*keysets.values()))
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year",type=int,required=True)
    parser.add_argument("--archive",type=Path,help="local licensed annual ZIP (no network)")
    args=parser.parse_args()
    url=season_url(args.year)
    if args.archive:
        if args.archive.stat().st_size>MAX_ZIP: raise ValueError("archive too large")
        raw=args.archive.read_bytes()
    else: raw=fetch(args.year)
    result=inspect(raw,args.year)
    result["archive_url"]=url
    print(json.dumps(result,indent=2,sort_keys=True))

if __name__=="__main__": main()
