"""Bootstrap advanced capture without increasing the free-plan quota."""

import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.db import db_session
from golden_data import detail_stats as detail, nba_play_context as plays


class DunkScheduleTests(unittest.TestCase):
    def test_first_game_after_empty_tuesday(self):
        with TemporaryDirectory() as root:
            target = str(Path(root) / "detail.db")
            detail.init_local(target)
            tuesday = datetime(2026, 12, 29, tzinfo=timezone.utc)
            wednesday = datetime(2026, 12, 30, tzinfo=timezone.utc)
            friday = datetime(2027, 1, 1, tzinfo=timezone.utc)
            with patch.dict(os.environ, {"DUNKAPI_API_KEY": "test-only", "GOLDEN_DETAIL_DUNKAPI_FREE": "1"}):
                self.assertTrue(plays.due(target, tuesday))
                self.assertFalse(plays.due(target, wednesday))
                self.assertTrue(detail.claim(target, "dunkapi", "nba-plays", tuesday))
                detail.finish(target, "dunkapi", "nba-plays", tuesday, "unchanged", 0, 0)
                game=detail.game_record("dunkapi","nba","g",tuesday.date(),"A","B",100,90,{},
                                        "https://dunkapi.com/docs/get-game","https://dunkapi.com/docs/usage-rights","r",tuesday)
                detail.save(target, [game], [])
                self.assertTrue(plays.due(target, wednesday))
                self.assertTrue(detail.claim(target, "dunkapi", "nba-plays", wednesday))
                detail.finish(target, "dunkapi", "nba-plays", wednesday, "failed", 0, 0)
                self.assertFalse(plays.due(target, wednesday))
                self.assertTrue(plays.due(target, friday))
                # Even when advanced is scheduled, no daily budget bypass.
                detail.reserve(target, "dunkapi", wednesday, 2)
                detail.reserve(target, "dunkapi", wednesday, 5)
                detail.reserve(target, "dunkapi", wednesday, 5)
                with self.assertRaises(ValueError):
                    detail.reserve(target, "dunkapi", wednesday, 10)
                with db_session(target) as db:
                    q=db.execute("SELECT used FROM golden_detail_quota WHERE source=? AND period=?",("dunkapi","2026-12-30-credits")).fetchone()
                self.assertEqual(q["used"],12)
            with patch.dict(os.environ, {"DUNKAPI_API_KEY": "", "GOLDEN_DETAIL_DUNKAPI_FREE": "1"}):
                self.assertFalse(plays.due(target, tuesday))

    def test_already_aggregated_game_is_not_bootstrap_candidate(self):
        with TemporaryDirectory() as root:
            target = str(Path(root) / "detail.db")
            detail.init_local(target)
            now = datetime(2026, 12, 30, tzinfo=timezone.utc)
            game=detail.game_record("dunkapi","nba","g",now.date(),"A","B",100,90,{"nba_events_v1":{}},
                                    "https://dunkapi.com/docs/get-game","https://dunkapi.com/docs/usage-rights","r",now)
            detail.save(target,[game],[])
            with patch.dict(os.environ, {"DUNKAPI_API_KEY":"test-only","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}):
                self.assertFalse(plays.due(target, now))
