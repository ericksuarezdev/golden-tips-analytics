import unittest
from werkzeug.test import Client
from run import app


class PublicEntry(unittest.TestCase):
    def test_isolated_archive(self):
        c = Client(app)
        self.assertIn(b'/archivo/', c.get('/').data)
        for path in ('', 'archive.js', 'stitch-theme.css', 'seasons.js'):
            self.assertEqual(c.get('/archivo/' + path).status_code, 200)
        for path in ('/api/intelligence/v1/coverage', '/archivo/golden-data/players',
                     '/archivo/golden-data/upcoming', '/archivo/../run.py'):
            self.assertEqual(c.get(path).status_code, 404)
        path = '/archivo/golden-data/seasons'
        self.assertEqual(c.post(path).status_code, 405)
        items = c.get(path).json['seasons']
        for nba in (False, True):
            item = next(i for i in items if i['competition_id'].startswith('nba') == nba)
            result = c.get('/archivo/golden-data/season', query_string={
                'league': item['competition_id'], 'season': item['season']})
            self.assertEqual(len(result.json['matches']), item['total'])
            self.assertTrue(result.json['teams'])
            self.assertTrue(result.json['credit'])
