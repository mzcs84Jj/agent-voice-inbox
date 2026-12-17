import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "codex" / "install.py"
SPEC = importlib.util.spec_from_file_location("codex_install", MODULE_PATH)
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class CodexInstallTests(unittest.TestCase):
    def test_migrates_only_marked_legacy_global_instructions(self):
        original_path = installer.INSTRUCTIONS_PATH
        try:
            with tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "AGENTS.md"
                installer.INSTRUCTIONS_PATH = target
                target.write_text(
                    "Existing rule.\n\n"
                    "<!-- agent-voice-inbox:start -->\nold brief\n<!-- agent-voice-inbox:end -->\n\n"
                    "Another rule.\n",
                    encoding="utf-8",
                )
                installer.remove_legacy_global_instructions()
                self.assertEqual(target.read_text(encoding="utf-8"), "Existing rule.\n\nAnother rule.\n")
        finally:
            installer.INSTRUCTIONS_PATH = original_path


if __name__ == "__main__":
    unittest.main()
