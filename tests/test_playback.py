import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from voice_brief import playback


class FakeProcess:
    pid = 1234
    returncode = 0

    def __init__(self):
        self.signals = []
        self.text = None

    def communicate(self, text):
        self.text = text

    def poll(self):
        return None

    def send_signal(self, value):
        self.signals.append(value)


class PlaybackControlTests(unittest.TestCase):
    def test_pause_resume_and_stop_reach_the_live_control_server(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            process = FakeProcess()
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                server = playback.PlaybackControlServer(process, "session-a")
                server.start()
                try:
                    self.assertTrue(playback.control_active_playback("pause"))
                    self.assertEqual(process.signals[-1], signal.SIGSTOP)
                    self.assertTrue(playback.active_playback()["paused"])

                    self.assertTrue(playback.control_active_playback("resume"))
                    self.assertEqual(process.signals[-1], signal.SIGCONT)
                    self.assertFalse(playback.active_playback()["paused"])

                    self.assertTrue(playback.control_active_playback("stop"))
                    self.assertEqual(process.signals[-1], signal.SIGTERM)
                finally:
                    server.close()

    def test_stale_or_reused_pid_has_no_control_socket_and_is_discarded(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                playback._write_active_playback({"pid": 1234, "paused": False, "session": "stale"})
                self.assertIsNone(playback.active_playback())
                self.assertFalse(playback.control_active_playback("stop"))
                self.assertIsNone(playback._read_active_playback())

    def test_control_does_not_overwrite_a_replacement_playback_state(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            replacement = {"pid": 5678, "paused": False, "session": "replacement"}
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                playback._write_active_playback({"pid": 1234, "paused": False, "session": "original"})

                def replace_during_control(state, action):
                    playback._write_active_playback(replacement)
                    return {"active": True, "pid": 1234, "paused": True}

                with patch.object(playback, "_send_control_request", side_effect=replace_during_control):
                    self.assertTrue(playback.control_active_playback("pause"))
                self.assertEqual(playback._read_active_playback(), replacement)

    def test_active_process_is_published_only_while_speech_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            process = FakeProcess()
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False), patch.object(
                playback.subprocess, "Popen", return_value=process
            ):
                self.assertEqual(playback.run_active_process(["say"], "Brief."), 0)
            self.assertEqual(process.text, "Brief.")
            self.assertIsNone(playback._read_active_playback())
