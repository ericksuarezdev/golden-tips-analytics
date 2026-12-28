"""Daily capture must not require login or make real provider requests in CI."""
import os
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from golden_data import public_update as updater

ROOT = Path(__file__).resolve().parents[1]


class WorkerSchedulerTests(unittest.TestCase):
    @patch("golden_data.public_update.Thread")
    def test_disabled_outside_render_or_by_switch(self, thread):
        for env in ({"RENDER": "false", "GOLDEN_ARCHIVE_REFRESH": "1"},
                    {"RENDER": "true", "GOLDEN_ARCHIVE_REFRESH": "0"}):
            with patch.dict(os.environ, env):
                self.assertFalse(updater.start_worker_scheduler())
        thread.assert_not_called()

    @patch("golden_data.public_update.Thread")
    @patch("golden_data.public_update.Event")
    @patch("golden_data.public_update.schedule")
    def test_runs_without_http_or_snapshot_initialization(self, schedule, event, thread):
        event.return_value.is_set.side_effect = [False, False, True]
        with patch.dict(os.environ, RENDER="true", GOLDEN_ARCHIVE_REFRESH="1",
                        GOLDEN_PERSONAL_MODE="1"):
            self.assertTrue(updater.start_worker_scheduler())
        self.assertTrue(thread.call_args.kwargs["daemon"])
        thread.return_value.start.assert_called_once_with()
        thread.call_args.kwargs["target"]()
        self.assertEqual(schedule.call_count, 2)
        self.assertTrue(callable(schedule.call_args.args[0]))
        self.assertEqual(event.return_value.wait.call_count, 2)

    @patch("golden_data.public_update.Thread")
    def test_thread_failure_does_not_crash_worker(self, thread):
        thread.return_value.start.side_effect = RuntimeError("sensitive")
        with patch.dict(os.environ, RENDER="true", GOLDEN_ARCHIVE_REFRESH="1"):
            with self.assertLogs(updater.log, "WARNING") as logs:
                self.assertFalse(updater.start_worker_scheduler())
        self.assertNotIn("sensitive", str(logs.output))

    @patch("golden_data.public_update.refresh")
    @patch("golden_data.cups.sync_partial")
    @patch("golden_data.extended_capture.sync")
    @patch("golden_data.calendar_bridge.sync")
    @patch("golden_data.matchday.sync_current")
    @patch("golden_data.multi_source.schedule_all")
    def test_private_capture_survives_archive_initialization_failure(
        self, supplemental, jornada, calendar, extended, cups, refresh
    ):
        snapshot = Mock(side_effect=RuntimeError("storage"))
        observed_order=Mock()
        observed_order.attach_mock(jornada,"jornada")
        observed_order.attach_mock(calendar,"calendar")
        with self.assertLogs(updater.log, "WARNING"):
            updater.run(snapshot)
        for stage in (supplemental, jornada, calendar, extended, cups, snapshot):
            stage.assert_called_once_with()
        self.assertEqual([call[0] for call in observed_order.mock_calls],["jornada","calendar"])
        refresh.assert_not_called()

    @patch("golden_data.public_update.start_worker_scheduler")
    def test_hook_scoped_to_deployed_wsgi_app(self, start):
        hook = runpy.run_path(str(ROOT / "gunicorn.conf.py"))["post_worker_init"]
        hook(SimpleNamespace(app=SimpleNamespace(app_uri="wsgi:app")))
        start.assert_not_called()
        hook(SimpleNamespace(app=SimpleNamespace(app_uri="run:app")))
        start.assert_called_once_with()
