import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "codex" / "speak-brief.py"
SPEC = importlib.util.spec_from_file_location("codex_speak_brief", MODULE_PATH)
voice_brief = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(voice_brief)


class CodexVoiceBriefTests(unittest.TestCase):
    def test_extracts_audio_brief(self):
        message = """Resposta visível.
<!-- AUDIO_BRIEF -->
Resultado: pronto. Preciso de você: confirmar.
<!-- /AUDIO_BRIEF -->"""
        self.assertEqual(
            voice_brief.extract_brief(message),
            "Resultado: pronto. Preciso de você: confirmar.",
        )

    def test_question_round_is_silent(self):
        message = """**Q1** Primeiro?
**Q2** Segundo?
<!-- AUDIO_BRIEF -->
Pergunta.
<!-- /AUDIO_BRIEF -->"""
        self.assertEqual(voice_brief.extract_brief(message), "")

    def test_no_audio_marker_is_silent(self):
        self.assertEqual(voice_brief.extract_brief("Resposta.\n<!-- NO_AUDIO -->"), "")

    def test_nothing_needed_is_removed_from_spoken_brief(self):
        brief = "Risco ou atenção: revise os testes. Preciso de você: nada por agora."
        self.assertEqual(voice_brief.speech_text(brief), "Risco ou atenção: revise os testes.")

    def test_action_needed_is_spoken(self):
        brief = "Risco ou atenção: sem risco relevante. Preciso de você: confirmar o plano."
        self.assertEqual(voice_brief.speech_text(brief), brief)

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
                self.assertEqual(command[-2:], ["--speak", "Brief atual."])
                voice_brief.speak_detached("Brief atual.", dedupe_key="Stop:turn-1")
                self.assertEqual(popen.call_count, 1)
        (
            voice_brief.STATE_DIR,
            voice_brief.LAST_BRIEF,
            voice_brief.MUTED,
            voice_brief.RECENT_DELIVERY,
            voice_brief.DELIVERY_LOCK,
        ) = original


if __name__ == "__main__":
    unittest.main()
