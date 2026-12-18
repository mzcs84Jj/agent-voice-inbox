import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from voice_brief.core import project_is_enabled


MODULE_PATH = Path(__file__).parents[1] / "voice_brief" / "project.py"
SPEC = importlib.util.spec_from_file_location("project_activation", MODULE_PATH)
project = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(project)


class ProjectActivationTests(unittest.TestCase):
    def setUp(self):
        self.inbox_directory = tempfile.TemporaryDirectory()
        self.environment = patch.dict(
            os.environ,
            {"AGENT_VOICE_INBOX_DB": str(Path(self.inbox_directory.name) / "inbox.sqlite3")},
            clear=False,
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.inbox_directory.cleanup()

    def test_enable_preserves_existing_claude_instructions_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "CLAUDE.md"
            target.write_text("# Existing instructions\n\nKeep tests fast.\n", encoding="utf-8")

            project.enable(root, "claude", "pt-BR")
            project.enable(root, "claude", "en")

            content = target.read_text(encoding="utf-8")
            self.assertIn("Keep tests fast.", content)
            self.assertEqual(content.count(project.START), 1)
            self.assertIn("natural spoken summary\nin English", content)
            self.assertIn("The endpoint allows registration", content)

    def test_enable_registers_project_for_inbox_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project.enable(root, "claude", "pt-BR")
            from voice_brief.inbox import list_projects

            self.assertEqual(list_projects()[0].path, str(root))

    def test_disable_removes_only_managed_codex_block(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "AGENTS.md"
            target.write_text("Existing instruction.\n", encoding="utf-8")
            project.enable(root, "codex", "pt-BR")
            project.disable(root, "codex")

            content = target.read_text(encoding="utf-8")
            self.assertEqual(content, "Existing instruction.\n")
            self.assertNotIn(project.START, content)

    def test_portuguese_template_uses_a_natural_portuguese_example(self):
        content = project.section("claude", "pt-BR")
        self.assertIn("O endpoint permite o cadastro", content)
        self.assertIn("Portuguese (Brazil)", content)
        self.assertIn("[[AUDIO_BRIEF]]", content)
        self.assertIn("no labels, headings, or fixed sections", content)

    def test_disable_removes_file_created_only_for_the_managed_block(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "CLAUDE.md"
            project.enable(root, "claude", "pt-BR")
            project.disable(root, "claude")
            self.assertFalse(target.exists())

    def test_activation_lookup_follows_project_ancestors_and_stops_after_disable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "src" / "feature"
            nested.mkdir(parents=True)
            project.enable(root, "codex", "pt-BR")
            self.assertTrue(project_is_enabled(nested, "AGENTS.md"))
            project.disable(root, "codex")
            self.assertFalse(project_is_enabled(nested, "AGENTS.md"))

    def test_nested_git_repository_does_not_inherit_outer_activation(self):
        with tempfile.TemporaryDirectory() as directory:
            outer = Path(directory)
            (outer / ".git").mkdir()
            project.enable(outer, "codex", "pt-BR")
            inner = outer / "packages" / "nested"
            (inner / ".git").mkdir(parents=True)
            self.assertFalse(project_is_enabled(inner, "AGENTS.md"))


if __name__ == "__main__":
    unittest.main()
