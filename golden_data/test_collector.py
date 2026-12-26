import unittest
from unittest.mock import patch
from golden_data.collector import ReviewedSource, collect_json
from golden_data.policy import Permissions

class CollectorTests(unittest.TestCase):
    @patch("golden_data.collector._read")
    def test_unreviewed_never_downloads(self, read):
        with self.assertRaises(PermissionError):
            collect_json(ReviewedSource("https://example.org/data.json", Permissions()), "production")
        read.assert_not_called()

    @patch("golden_data.collector._read")
    def test_robots_denial(self, read):
        read.return_value = b"User-agent: *\nDisallow: /"
        p = Permissions(storage=True, commercial_publication=True, evidence="test")
        with self.assertRaises(PermissionError):
            collect_json(ReviewedSource("https://example.org/data.json", p, True), "production")
        self.assertEqual(read.call_count, 1)

    @patch("golden_data.collector._read")
    def test_reviewed_json(self, read):
        read.side_effect = [b"User-agent: *\nAllow: /", b'{"matches":[]}']
        p = Permissions(storage=True, commercial_publication=True, evidence="test")
        self.assertEqual(collect_json(ReviewedSource("https://example.org/data.json", p, True), "production"), {"matches":[]})
