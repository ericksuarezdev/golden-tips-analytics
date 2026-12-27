import unittest
from unittest.mock import patch, MagicMock
from golden_data.openligadb_stage import normalize, collect


def fixture():
    return dict(matchID=123, matchIsFinished=True, leagueShortcut='bl1', leagueSeason=2025, matchDateTimeUTC='2025-10-01T18:00:00Z', team1={'teamName':'A'}, team2={'teamName':'B'}, matchResults=[{'resultTypeID':1,'pointsTeam1':1,'pointsTeam2':0},{'resultTypeID':2,'pointsTeam1':2,'pointsTeam2':1}])

class OpenLigaDBTests(unittest.TestCase):
    def test_final(self):
        row=normalize(fixture())
        self.assertEqual((row['home_score'],row['away_score']),(2,1))
        self.assertEqual(row['source_id'],123)
    def test_unfinished(self):
        m=fixture(); m['matchIsFinished']=False
        self.assertIsNone(normalize(m))
    def test_missing_final(self):
        m=fixture(); m['matchResults']=m['matchResults'][:1]
        self.assertIsNone(normalize(m))
    def test_invalid_score(self):
        m=fixture(); m['matchResults'][1]['pointsTeam1']=-1
        self.assertIsNone(normalize(m))
    def test_future(self):
        m=fixture(); m['matchDateTimeUTC']='2099-01-01T00:00:00Z'
        self.assertIsNone(normalize(m))
    @patch('golden_data.openligadb_stage.time.sleep')
    @patch('golden_data.openligadb_stage.requests.Session')
    def test_deduplication(self, session, sleep):
        response=MagicMock(); response.json.return_value=[fixture(),fixture()]
        session.return_value.__enter__.return_value.get.return_value=response
        result=collect(['bl1'],[2025])
        self.assertEqual(len(result['matches']),1)
        self.assertEqual(result['license'],'ODbL-1.0')
    @patch('golden_data.openligadb_stage.time.sleep')
    @patch('golden_data.openligadb_stage.requests.Session')
    def test_conflict(self, session, sleep):
        m=fixture(); m['matchResults'][1]['pointsTeam1']=3
        response=MagicMock(); response.json.return_value=[fixture(),m]
        session.return_value.__enter__.return_value.get.return_value=response
        with self.assertRaises(ValueError):
            collect(['bl1'],[2025])

if __name__=='__main__':
    unittest.main()
