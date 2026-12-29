import csv, hashlib, io, unittest, zipfile
from scripts.probe_retrosheet_csv import IDENTITY,METRICS,inspect,integer

def archive(duplicate=False, omit=False, mismatch=False):
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,"w") as z:
        z.writestr("2026/gameinfo.csv","gid,visteam,hometeam,date,number,gametype,vruns,hruns\nBOS202604010,"+("BAL" if mismatch else "NYA")+",BOS,20260401,0,regular,2,3\n")
        for role,metrics in METRICS.items():
            fields=list(IDENTITY+metrics)
            if omit: fields=fields[:-1]
            out=io.StringIO(); w=csv.DictWriter(out,fieldnames=fields)
            w.writeheader()
            line=dict(zip(IDENTITY,["BOS202604010","example01","BOS","value","2026-04-01","regular","NYA"]))
            line.update({key:"0" for key in metrics if key in fields})
            line[metrics[0]]=""
            w.writerow(line); w.writerow(dict(line,stattype="official"))
            if duplicate: w.writerow(line)
            z.writestr(f"2026/{role}.csv",out.getvalue())
    return blob.getvalue()

class ProbeTests(unittest.TestCase):
    def test_counts_zero_missing_duplicates_and_two_way(self):
        result=inspect(archive(duplicate=True),2026)
        self.assertEqual(result["combined_unique_player_team_games"],1)
        for role,metrics in METRICS.items():
            table=result["tables"][role]
            self.assertEqual(table["counts"]["rows"],3)
            self.assertEqual(table["counts"]["non_value"],1)
            self.assertEqual(table["counts"]["duplicate_identity"],1)
            self.assertEqual(table["unique_player_team_games"],1)
            self.assertNotIn(metrics[0],table["metric_presence"])
            self.assertEqual(table["metric_presence"][metrics[1]],2)
        self.assertNotIn("example01",str(result))
    def test_gameinfo_matches_identity_and_doubleheader(self):
        result=inspect(archive(),2026,verify_games=True)
        self.assertEqual(result["regular_final_gameinfo_rows"],1)
        self.assertEqual(result["regular_final_gameinfo_sha256"],hashlib.sha256(b"20260401-BOS-0|BOS|NYA|3|2|2026-04-01").hexdigest())
        for role in METRICS:
            self.assertEqual(result["tables"][role]["counts"]["regular_gameinfo_matched"],1)
        result=inspect(archive(mismatch=True),2026,verify_games=True)
        for role in METRICS:
            self.assertEqual(result["tables"][role]["counts"]["regular_gameinfo_mismatch"],1)
    def test_schema_changes_fail_closed(self):
        with self.assertRaises(ValueError): inspect(archive(omit=True),2026)
    def test_numbers(self):
        self.assertIsNone(integer(""))
        self.assertEqual(integer("0"),0)
        self.assertEqual(integer("3.0"),3)
        for x in ("-2","1.5","nan","1001"):
            with self.assertRaises(ValueError): integer(x)
