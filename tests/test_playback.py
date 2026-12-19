import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from voice_brief import playback


class PlaybackControlTests(unittest.TestCase):
    def test_pause_resume_and_stop_signal_the_active_speech_process(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False), patch.object(
                playback, "_process_is_running", return_value=True
            ), patch.object(playback.os, "kill") as kill:
                playback._write_active_playback({"pid": 1234, "paused": False})
                self.assertTrue(playback.control_active_playback("pause"))
                kill.assert_called_with(1234, signal.SIGSTOP)
                self.assertTrue(playback.active_playback()["paused"])

                self.assertTrue(playback.control_active_playback("resume"))
                kill.assert_called_with(1234, signal.SIGCONT)
                self.assertFalse(playback.active_playback()["paused"])

                self.assertTrue(playback.control_active_playback("stop"))
                kill.assert_called_with(1234, signal.SIGTERM)

    def test_controls_report_no_active_playback(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                self.assertFalse(playback.control_active_playback("pause"))

    def test_active_process_is_published_only_while_speech_runs(self):
        class FakeProcess:
            pid = 1234
            returncode = 0

            def communicate(self, text):
                self.text = text

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            process = FakeProcess()
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False), patch.object(
                playback.subprocess, "Popen", return_value=process
            ), patch.object(playback, "active_playback") as status:
                self.assertEqual(playback.run_active_process(["say"], "Brief."), 0)
            self.assertEqual(process.text, "Brief.")
            status.assert_not_called()
            self.assertIsNone(playback._read_active_playback())
