import importlib.util
import io
import os
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "hooks" / "speak-brief.py"
SPEC = importlib.util.spec_from_file_location("claude_speak_brief", MODULE_PATH)
voice_brief = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(voice_brief)


class ClaudeVoiceBriefTests(unittest.TestCase):
    def enabled_project(self, directory: str) -> None:
        Path(directory, "CLAUDE.md").write_text(
            "<!-- agent-voice-inbox:start -->\n<!-- agent-voice-inbox:end -->\n",
            encoding="utf-8",
        )

    def test_fallback_preserves_both_explicit_silence_markers(self):
        with patch.dict(os.environ, {"CLAUDE_VOICE_FALLBACK": "1"}, clear=False):
            self.assertEqual(voice_brief.extract_brief("Answer.\n<!-- NO_AUDIO -->"), "")
            self.assertEqual(voice_brief.extract_brief("Answer.\n[[NO_AUDIO]]"), "")

    def test_fallback_preserves_numbered_question_round_silence(self):
        response = "**Q1** First question?\n**Q2** Second question?"
        with patch.dict(os.environ, {"CLAUDE_VOICE_FALLBACK": "1"}, clear=False):
            self.assertEqual(voice_brief.extract_brief(response), "")

    def test_permission_notification_uses_localized_message(self):
        with tempfile.TemporaryDirectory() as directory:
            self.enabled_project(directory)
            payload = '{"hook_event_name":"Notification","notification_type":"permission_prompt","cwd":"' + directory + '"}'
            with patch.object(voice_brief, "deliver") as deliver, patch.object(sys, "stdin", io.StringIO(payload)):
                voice_brief.hook()
            deliver.assert_called_once_with(directory, voice_brief.message(voice_brief.LOCALE, "permission"), "notification")

    def test_idle_notification_uses_localized_message(self):
        with tempfile.TemporaryDirectory() as directory:
            self.enabled_project(directory)
            payload = '{"hook_event_name":"Notification","notification_type":"idle_prompt","cwd":"' + directory + '"}'
            with patch.dict(os.environ, {"CLAUDE_VOICE_IDLE": "1"}, clear=False), patch.object(voice_brief, "user_name", return_value="Ana"), patch.object(voice_brief, "deliver") as deliver, patch.object(sys, "stdin", io.StringIO(payload)):
                voice_brief.hook()
            deliver.assert_called_once_with(directory, voice_brief.message(voice_brief.LOCALE, "idle", name="Ana, "), "notification")

    def test_notification_is_silent_outside_an_activated_project(self):
        with tempfile.TemporaryDirectory() as directory:
            payload = '{"hook_event_name":"Notification","notification_type":"permission_prompt","cwd":"' + directory + '"}'
            with patch.object(voice_brief, "deliver") as deliver, patch.object(sys, "stdin", io.StringIO(payload)):
                voice_brief.hook()
            deliver.assert_not_called()

    def test_stop_is_silent_after_project_deactivation(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, "CLAUDE.md")
            self.enabled_project(directory)
            payload = (
                '{"hook_event_name":"Stop","cwd":"' + directory
                + '","last_assistant_message":"[[AUDIO_BRIEF]] Brief. [[/AUDIO_BRIEF]]"}'
            )
            with patch.object(voice_brief, "deliver") as deliver, patch.object(sys, "stdin", io.StringIO(payload)):
                voice_brief.hook()
            deliver.assert_called_once_with(directory, "Brief.")

            target.write_text("Project instructions without voice briefs.\n", encoding="utf-8")
            with patch.object(voice_brief, "deliver") as deliver, patch.object(sys, "stdin", io.StringIO(payload)):
                voice_brief.hook()
            deliver.assert_not_called()

    def test_delivery_keeps_item_unheard_when_speech_does_not_start(self):
        with patch.object(voice_brief, "record", return_value=(17, "speak", "/project")), patch.object(
            voice_brief, "speak_detached", return_value=False
        ) as speak, patch.object(voice_brief, "mark_heard") as mark_heard:
            voice_brief.deliver("/project", "Brief atual.")
        speak.assert_called_once_with("Brief atual.", brief_id=17)
        mark_heard.assert_not_called()

    def test_delivery_leaves_heard_state_to_the_playback_worker(self):
        with patch.object(voice_brief, "record", return_value=(17, "speak", "/project")), patch.object(
            voice_brief, "speak_detached"
        ) as speak, patch.object(voice_brief, "mark_heard") as mark_heard:
            voice_brief.deliver("/project", "Brief atual.")
        speak.assert_called_once_with("Brief atual.", brief_id=17)
        mark_heard.assert_not_called()

    def test_playback_worker_delegates_heard_state_to_speech(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            with patch.object(voice_brief, "STATE_DIR", state), patch.object(
                voice_brief, "LAST_BRIEF", state / "last-brief.txt"
            ), patch.object(voice_brief, "speak", return_value=False), patch.object(
                voice_brief, "mark_heard"
            ) as mark_heard:
                voice_brief.main(["--speak", "Brief atual.", "--brief-id", "17"])
            mark_heard.assert_not_called()

            with patch.object(voice_brief, "STATE_DIR", state), patch.object(
                voice_brief, "LAST_BRIEF", state / "last-brief.txt"
            ), patch.object(voice_brief, "speak", return_value=True), patch.object(
                voice_brief, "mark_heard"
            ) as mark_heard:
                voice_brief.main(["--speak", "Brief atual.", "--brief-id", "17"])
            mark_heard.assert_not_called()

    def test_successful_speech_marks_pending_brief_inside_playback(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"CLAUDE_VOICE_DRY_RUN": "0"}, clear=False), patch.object(
                voice_brief, "MUTED", Path(directory) / "muted"
            ), patch.object(voice_brief.platform, "system", return_value="Darwin"), patch.object(
                voice_brief, "playback_lock", return_value=nullcontext()
            ), patch.object(voice_brief, "pending_brief_body", return_value="Brief atual."), patch.object(
                voice_brief, "run_active_process", return_value=0
            ), patch.object(voice_brief, "mark_heard") as mark_heard:
                self.assertTrue(voice_brief.speak("Brief atual.", brief_id=17, mark_on_success=True))
        mark_heard.assert_called_once_with(17)

    def test_stopped_speech_does_not_fall_back_to_a_new_voice_process(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"CLAUDE_VOICE_DRY_RUN": "0"}, clear=False), patch.object(
                voice_brief, "MUTED", Path(directory) / "muted"
            ), patch.object(voice_brief.platform, "system", return_value="Darwin"), patch.object(
                voice_brief, "playback_lock", return_value=nullcontext()
            ), patch.object(voice_brief, "run_active_process", return_value=-15) as speak:
                self.assertFalse(voice_brief.speak("Brief atual."))
        speak.assert_called_once()

    def test_speech_uses_the_shared_playback_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(voice_brief, "MUTED", Path(directory) / "muted"), patch.object(
                voice_brief.platform, "system", return_value="Darwin"
            ), patch.object(voice_brief, "playback_lock", return_value=nullcontext()) as lock, patch.object(
                voice_brief, "run_active_process", return_value=0
            ):
                self.assertTrue(voice_brief.speak("Brief atual."))
        lock.assert_called_once_with()

    def test_speech_skips_a_brief_discarded_while_waiting(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"CLAUDE_VOICE_DRY_RUN": "0"}, clear=False), patch.object(
                voice_brief, "MUTED", Path(directory) / "muted"
            ), patch.object(voice_brief.platform, "system", return_value="Darwin"), patch.object(
                voice_brief, "playback_lock", return_value=nullcontext()
            ), patch.object(voice_brief, "pending_brief_body", return_value=None), patch.object(
                voice_brief, "run_active_process"
            ) as say:
                self.assertFalse(voice_brief.speak("Brief atual.", brief_id=17))
        say.assert_not_called()


if __name__ == "__main__":
    unittest.main()
