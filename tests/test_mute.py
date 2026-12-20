import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from voice_brief import mute


class MuteStateTests(unittest.TestCase):
    def test_unmute_notifies_the_inbox_after_removing_the_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "provider-mute-paths" / "codex"
            muted = Path(directory) / "custom-codex-state" / "muted"
            notifications = []
            with patch.object(mute, "state_file", return_value=state), patch.object(
                mute, "notify_change", side_effect=lambda: notifications.append(muted.exists())
            ):
                mute.set_muted("codex", muted, True)
                mute.set_muted("codex", muted, False)

            self.assertEqual(notifications, [True, False])
            self.assertFalse(muted.exists())
            self.assertEqual(state.read_text(encoding="utf-8").strip(), '["' + str(muted) + '"]')

    def test_default_environment_registration_preserves_a_custom_codex_mute(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "provider-mute-paths" / "codex"
            custom_muted = Path(directory) / "custom-codex-state" / "muted"
            default_muted = Path(directory) / "default-codex-state" / "muted"
            with patch.object(mute, "state_file", return_value=state), patch.object(mute, "notify_change"):
                mute.set_muted("codex", custom_muted, True)
                mute.remember_mute_path("codex", default_muted)

            self.assertTrue(custom_muted.exists())
            self.assertEqual(
                mute._read_mute_paths(state),
                [str(custom_muted), str(default_muted)],
            )


if __name__ == "__main__":
    unittest.main()
