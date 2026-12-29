import csv, io, unittest, zipfile
from scripts.probe_retrosheet_csv import IDENTITY,METRICS,inspect,integer

def archive(duplicate=False, omit=False):
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,"w") as z:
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
    def test_schema_changes_fail_closed(self):
        with self.assertRaises(ValueError): inspect(archive(omit=True),2026)
    def test_numbers(self):
        self.assertIsNone(integer(""))
        self.assertEqual(integer("0"),0)
        self.assertEqual(integer("3.0"),3)
        for x in ("-2","1.5","nan","1001"):
            with self.assertRaises(ValueError): integer(x)
