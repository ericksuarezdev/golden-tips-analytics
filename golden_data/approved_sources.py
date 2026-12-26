"""Reviewed dataset permissions, limited to fixtures and results."""
from app.db import db_session
from golden_data import initialize

def register_openfootball(target):
    initialize(target)
    with db_session(target) as con:
        con.execute("""INSERT INTO gd_sources
          (source_id,source_url,license_name,license_url,reviewed_at,approved)
          VALUES (?,?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET
          source_url=excluded.source_url,license_name=excluded.license_name,
          license_url=excluded.license_url,reviewed_at=excluded.reviewed_at,
          approved=excluded.approved""",
          ("openfootball-json","https://github.com/openfootball/football.json",
           "CC0-1.0","https://github.com/openfootball/football.json#license",
           "2026-12-25",1))

if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--database",required=True)
    register_openfootball(parser.parse_args().database)
