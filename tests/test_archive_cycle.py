import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from golden_data import public_update as updater


class ArchiveCycleTests(unittest.TestCase):
    def setUp(self):
        for ctx in (patch.object(updater, "last", None), patch.object(updater, "running", False),
                    patch.dict(os.environ, RENDER="true", GOLDEN_ARCHIVE_REFRESH="1")):
            self.enterContext(ctx)

    @patch("golden_data.public_update.Thread")
    @patch("golden_data.public_update.datetime")
    def test_earlier_trigger_next_day(self, clock, thread):
        def trigger(day, hour, minute):
            clock.now.return_value = datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)
            updater.schedule("test")

        trigger(27, 15, 4)
        self.assertEqual(thread.call_count, 1)
        trigger(28, 11, 37)
        self.assertEqual(thread.call_count, 1)  # still running
        with patch.object(updater, "run"):
            updater._worker("test")
        trigger(28, 11, 36)
        self.assertEqual(thread.call_count, 1)
        trigger(28, 11, 37)
        self.assertEqual(thread.call_count, 2)
        with patch.object(updater, "run"):
            updater._worker("test")
        trigger(28, 12, 10)
        self.assertEqual(thread.call_count, 2)

    @patch("golden_data.public_update.Thread")
    def test_start_failure_can_retry(self, thread):
        thread.return_value.start.side_effect = [RuntimeError(), None]
        updater.schedule("test")
        self.assertFalse(updater.running)
        self.assertIsNone(updater.last)
        updater.schedule("test")
        self.assertTrue(updater.running)

    @patch("golden_data.public_update.refresh")
    @patch("golden_data.cups.sync_partial", side_effect=RuntimeError("private"))
    @patch("golden_data.matchday.sync_current")
    @patch("golden_data.multi_source.schedule_all", side_effect=ValueError("private"))
    def test_independent_stages(self, supplemental, jornada, cups, archive):
        with self.assertLogs(updater.log, level="WARNING") as logs:
            updater.run("test")
        jornada.assert_called_once_with()
        archive.assert_called_once_with("test")
        self.assertEqual(len(logs.output), 2)
        self.assertNotIn("private", str(logs.output))
