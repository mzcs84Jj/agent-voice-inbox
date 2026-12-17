import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "codex" / "uninstall.py"
SPEC = importlib.util.spec_from_file_location("codex_uninstall", MODULE_PATH)
uninstall = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(uninstall)


class CodexUninstallTests(unittest.TestCase):
    def test_removes_only_a_marked_hook_script(self):
        original_path = uninstall.SCRIPT_PATH
        try:
            with tempfile.TemporaryDirectory() as directory:
                script = Path(directory) / "agent-voice-inbox-speak-brief.py"
                uninstall.SCRIPT_PATH = script

                script.write_text("#!/usr/bin/env python3\nprint('foreign')\n", encoding="utf-8")
                uninstall.remove_managed_script()
                self.assertTrue(script.exists())

                script.write_text("#!/usr/bin/env python3\n# agent-voice-inbox-managed\n", encoding="utf-8")
                uninstall.remove_managed_script()
                self.assertFalse(script.exists())
        finally:
            uninstall.SCRIPT_PATH = original_path


if __name__ == "__main__":
    unittest.main()
