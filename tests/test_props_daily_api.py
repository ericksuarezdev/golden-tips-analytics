import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from golden_data.props_daily import capture, market_keys

class PropsBudgetTests(unittest.TestCase):
    @patch("requests.get")
    @patch("app.v4data.quota")
    def test_uses_existing_daily_monthly_limits(self,quota,get):
        now=datetime(2026,12,26,12,tzinfo=timezone.utc)
        event="b"*32
        games={event:dict(home="A",away="B",start=(now+timedelta(hours=5)).isoformat())}
        get.return_value.status_code=429
        self.assertEqual(capture("test","private-test-key",games,now),0)
        self.assertEqual(quota.call_args.args[2],1)
        self.assertIn(("golden-props-slot-2026-12-26-preview",1),quota.call_args.args[1])
        self.assertIn(("golden-props-2026-12",62),quota.call_args.args[1])
        self.assertIn(("odds-2026-12",450),quota.call_args.args[1])
        self.assertIn(("odds-2026-12-26",15),quota.call_args.args[1])
        self.assertIn(("golden-props-2026-12-26",2),quota.call_args.args[1])
        self.assertEqual(get.call_args.kwargs["params"]["markets"],market_keys(now)[0])
        self.assertIn(f"/events/{event}/odds",get.call_args.args[0])
        quota.side_effect=ValueError("quota")
        self.assertEqual(capture("test","private-test-key",games,now),0)
        self.assertEqual(get.call_count,1)
