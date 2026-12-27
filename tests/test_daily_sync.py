import os
import unittest
from unittest.mock import patch
from golden_data.matchday import LEAGUES, sync_current

class DailySyncTests(unittest.TestCase):
    @patch("golden_data.matchday.refresh")
    @patch("golden_data.replay_jornada.replay")
    def test_existing_quota_and_leagues(self, replay, refresh):
        with patch.dict(os.environ, RENDER="true", GOLDEN_DAY="1", GOLDEN_DAY_AUTO="1",
                        GOLDEN_DAY_DATABASE_URL="postgresql://example", THE_ODDS_API_KEY="test-only"):
            sync_current()
        replay.assert_called_once()
        self.assertEqual(refresh.call_count, 2*len(LEAGUES))
        self.assertEqual({(c.args[2],c.args[3]) for c in refresh.call_args_list},
                         {(league,kind) for league in LEAGUES for kind in ("scores","odds")})

    @patch("golden_data.matchday.refresh")
    def test_disabled_does_not_query(self, refresh):
        with patch.dict(os.environ, RENDER="true", GOLDEN_DAY="1", GOLDEN_DAY_AUTO="0",
                        GOLDEN_DAY_DATABASE_URL="postgresql://example", THE_ODDS_API_KEY="test-only"):
            sync_current()
        refresh.assert_not_called()
