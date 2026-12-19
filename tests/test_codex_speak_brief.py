import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "codex" / "speak-brief.py"
SPEC = importlib.util.spec_from_file_location("codex_speak_brief", MODULE_PATH)
voice_brief = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(voice_brief)


class CodexVoiceBriefTests(unittest.TestCase):
    def test_permission_notification_requires_an_activated_project(self):
        with tempfile.TemporaryDirectory() as directory:
            payload = json.dumps({"hook_event_name": "PermissionRequest", "cwd": directory})
            with patch.object(voice_brief, "deliver") as deliver, patch("sys.stdin", io.StringIO(payload)):
                voice_brief.handle_hook()
            deliver.assert_not_called()

            Path(directory, "AGENTS.md").write_text(
                "<!-- agent-voice-inbox:start -->\n<!-- agent-voice-inbox:end -->\n",
                encoding="utf-8",
            )
            with patch.object(voice_brief, "deliver") as deliver, patch("sys.stdin", io.StringIO(payload)):
                voice_brief.handle_hook()
            deliver.assert_called_once_with(
                directory,
                voice_brief.message(voice_brief.LOCALE, "permission"),
                "notification",
                "PermissionRequest:",
            )

    def test_stop_is_silent_after_project_deactivation(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, "AGENTS.md")
            target.write_text(
                "<!-- agent-voice-inbox:start -->\n<!-- agent-voice-inbox:end -->\n",
                encoding="utf-8",
            )
            payload = json.dumps(
                {
                    "hook_event_name": "Stop",
                    "cwd": directory,
                    "last_assistant_message": "[[AUDIO_BRIEF]] Brief. [[/AUDIO_BRIEF]]",
                }
            )
            with patch.object(voice_brief, "deliver") as deliver, patch("sys.stdin", io.StringIO(payload)):
                voice_brief.handle_hook()
            deliver.assert_called_once_with(directory, "Brief.", "brief", "Stop:")

            target.write_text("Project instructions without voice briefs.\n", encoding="utf-8")
            with patch.object(voice_brief, "deliver") as deliver, patch("sys.stdin", io.StringIO(payload)):
                voice_brief.handle_hook()
            deliver.assert_not_called()
    def test_extracts_audio_brief(self):
        message = """Resposta visível.
<!-- AUDIO_BRIEF -->
Resultado: pronto. Mudança principal: nenhuma. Risco ou atenção: sem risco relevante.
<!-- /AUDIO_BRIEF -->"""
        self.assertEqual(
            voice_brief.extract_brief(message),
            "Resultado: pronto. Mudança principal: nenhuma. Risco ou atenção: sem risco relevante.",
        )

    def test_extracts_visible_audio_brief_delimiters(self):
        message = """Resposta visível.
[[AUDIO_BRIEF]]
Resultado: pronto.
[[/AUDIO_BRIEF]]"""
        self.assertEqual(voice_brief.extract_brief(message), "Resultado: pronto.")

    def test_question_round_is_silent(self):
        message = """**Q1** Primeiro?
**Q2** Segundo?
<!-- AUDIO_BRIEF -->
Pergunta.
<!-- /AUDIO_BRIEF -->"""
        self.assertEqual(voice_brief.extract_brief(message), "")

    def test_no_audio_marker_is_silent(self):
        self.assertEqual(voice_brief.extract_brief("Resposta.\n<!-- NO_AUDIO -->"), "")
        self.assertEqual(voice_brief.extract_brief("Resposta.\n[[NO_AUDIO]]"), "")

    def test_automatic_speech_receives_its_own_brief(self):
        original = (
            voice_brief.STATE_DIR,
            voice_brief.LAST_BRIEF,
            voice_brief.MUTED,
            voice_brief.RECENT_DELIVERY,
            voice_brief.DELIVERY_LOCK,
        )
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            voice_brief.STATE_DIR = state
            voice_brief.LAST_BRIEF = state / "last-brief.txt"
            voice_brief.MUTED = state / "muted"
            voice_brief.RECENT_DELIVERY = state / "recent-delivery.json"
            voice_brief.DELIVERY_LOCK = state / "delivery.lock"
            with patch.object(voice_brief.subprocess, "Popen") as popen:
                voice_brief.speak_detached("Brief atual.", dedupe_key="Stop:turn-1")
                command = popen.call_args.args[0]
                self.assertIn("--speak", command)
                self.assertEqual(command[command.index("--speak") + 1], "Brief atual.")
                self.assertIn("--remember", command)
                voice_brief.speak_detached("Brief atual.", dedupe_key="Stop:turn-1")
                self.assertEqual(popen.call_count, 1)
        (
            voice_brief.STATE_DIR,
            voice_brief.LAST_BRIEF,
            voice_brief.MUTED,
            voice_brief.RECENT_DELIVERY,
            voice_brief.DELIVERY_LOCK,
        ) = original

    def test_delivery_deduplicates_before_recording_an_inbox_item(self):
        with patch.object(voice_brief, "is_recent_delivery", return_value=True), patch.object(
            voice_brief, "record"
        ) as record, patch.object(voice_brief, "speak_detached") as speak:
            voice_brief.deliver("/project", "Brief atual.", "brief", "Stop:turn-1")
        record.assert_not_called()
        speak.assert_not_called()

    def test_delivery_keeps_item_unheard_when_speech_does_not_start(self):
        with patch.object(voice_brief, "is_recent_delivery", return_value=False), patch.object(
            voice_brief, "record", return_value=(17, "speak", "/project")
        ), patch.object(voice_brief, "speak_detached", return_value=False) as speak, patch.object(
            voice_brief, "mark_heard"
        ) as mark_heard:
            voice_brief.deliver("/project", "Brief atual.", "brief", "Stop:turn-1")
        speak.assert_called_once_with(
            "Brief atual.", remember=True, dedupe_key="Stop:turn-1", deduplicate=False, brief_id=17
        )
        mark_heard.assert_not_called()

    def test_delivery_leaves_heard_state_to_the_playback_worker(self):
        with patch.object(voice_brief, "is_recent_delivery", return_value=False), patch.object(
            voice_brief, "record", return_value=(17, "speak", "/project")
        ), patch.object(voice_brief, "speak_detached") as speak, patch.object(
            voice_brief, "mark_heard"
        ) as mark_heard:
            voice_brief.deliver("/project", "Brief atual.", "brief", "Stop:turn-1")
        speak.assert_called_once_with(
            "Brief atual.",
            remember=True,
            dedupe_key="Stop:turn-1",
            deduplicate=False,
            brief_id=17,
        )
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
            with patch.dict(os.environ, {"VOICE_BRIEF_DRY_RUN": "0"}, clear=False), patch.object(
                voice_brief, "MUTED", Path(directory) / "muted"
            ), patch.object(voice_brief.platform, "system", return_value="Darwin"), patch.object(
                voice_brief, "playback_lock", return_value=nullcontext()
            ), patch.object(voice_brief, "pending_brief_body", return_value="Brief atual."), patch.object(
                voice_brief.subprocess, "run", return_value=type("Result", (), {"returncode": 0})()
            ), patch.object(voice_brief, "mark_heard") as mark_heard:
                self.assertTrue(voice_brief.speak("Brief atual.", brief_id=17, mark_on_success=True))
        mark_heard.assert_called_once_with(17)

    def test_speech_uses_the_shared_playback_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(voice_brief, "MUTED", Path(directory) / "muted"), patch.object(
                voice_brief.platform, "system", return_value="Darwin"
            ), patch.object(voice_brief, "playback_lock", return_value=nullcontext()) as lock, patch.object(
                voice_brief.subprocess, "run", return_value=type("Result", (), {"returncode": 0})()
            ):
                self.assertTrue(voice_brief.speak("Brief atual."))
        lock.assert_called_once_with()

    def test_speech_skips_a_brief_discarded_while_waiting(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"VOICE_BRIEF_DRY_RUN": "0"}, clear=False), patch.object(
                voice_brief, "MUTED", Path(directory) / "muted"
            ), patch.object(voice_brief.platform, "system", return_value="Darwin"), patch.object(
                voice_brief, "playback_lock", return_value=nullcontext()
            ), patch.object(voice_brief, "pending_brief_body", return_value=None), patch.object(
                voice_brief.subprocess, "run"
            ) as say:
                self.assertFalse(voice_brief.speak("Brief atual.", brief_id=17))
        say.assert_not_called()


if __name__ == "__main__":
    unittest.main()
