import importlib.util
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "hooks" / "speak-brief.py"
SPEC = importlib.util.spec_from_file_location("claude_speak_brief", MODULE_PATH)
voice_brief = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(voice_brief)


class ClaudeVoiceBriefTests(unittest.TestCase):
    def test_fallback_preserves_both_explicit_silence_markers(self):
        with patch.dict(os.environ, {"CLAUDE_VOICE_FALLBACK": "1"}, clear=False):
            self.assertEqual(voice_brief.extract_brief("Answer.\n<!-- NO_AUDIO -->"), "")
            self.assertEqual(voice_brief.extract_brief("Answer.\n[[NO_AUDIO]]"), "")

    def test_fallback_preserves_numbered_question_round_silence(self):
        response = "**Q1** First question?\n**Q2** Second question?"
        with patch.dict(os.environ, {"CLAUDE_VOICE_FALLBACK": "1"}, clear=False):
            self.assertEqual(voice_brief.extract_brief(response), "")

    def test_permission_notification_uses_localized_message(self):
        payload = '{"hook_event_name":"Notification","notification_type":"permission_prompt"}'
        with patch.object(voice_brief, "speak_detached") as speak, patch.object(sys, "stdin", io.StringIO(payload)):
            voice_brief.hook()
        speak.assert_called_once_with(voice_brief.message(voice_brief.LOCALE, "permission"))

    def test_idle_notification_uses_localized_message(self):
        payload = '{"hook_event_name":"Notification","notification_type":"idle_prompt"}'
        with patch.dict(os.environ, {"CLAUDE_VOICE_IDLE": "1"}, clear=False), patch.object(voice_brief, "user_name", return_value="Ana"), patch.object(voice_brief, "speak_detached") as speak, patch.object(sys, "stdin", io.StringIO(payload)):
            voice_brief.hook()
        speak.assert_called_once_with(voice_brief.message(voice_brief.LOCALE, "idle", name="Ana, "))


if __name__ == "__main__":
    unittest.main()
