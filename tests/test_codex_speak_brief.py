import importlib.util
import unittest
from pathlib import Path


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

    def test_nothing_needed_is_silent_even_with_risk(self):
        brief = "Risco ou atenção: revise os testes. Preciso de você: nada por agora."
        self.assertFalse(voice_brief.should_speak(brief))

    def test_action_needed_is_spoken(self):
        brief = "Risco ou atenção: sem risco relevante. Preciso de você: confirmar o plano."
        self.assertTrue(voice_brief.should_speak(brief))


if __name__ == "__main__":
    unittest.main()
