import io
import multiprocessing
import os
import tempfile
import threading
import unittest
from contextlib import nullcontext, redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from voice_brief import inbox
from voice_brief.playback import playback_lock


def hold_playback_lock(ready, release):
    with playback_lock():
        ready.set()
        release.wait(5)


class InboxTests(unittest.TestCase):
    def test_records_history_and_respects_project_delivery_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, mode, project = inbox.record("codex", str(root), "First brief.")
                self.assertEqual(mode, "inbox")
                self.assertEqual(project, str(root.resolve()))
                inbox.set_delivery_mode(project, "speak")
                second_id, mode, _ = inbox.record("claude", str(root), "Second brief.")
                self.assertEqual(mode, "speak")
                items = inbox.list_briefs()
                self.assertEqual([item.id for item in items], [second_id, brief_id])
                inbox.discard(second_id)
                self.assertEqual([item.id for item in inbox.list_briefs()], [brief_id])

    def test_pruning_keeps_recent_items_and_limits_each_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                old_id, _, _ = inbox.record("codex", str(root), "Old brief.")
                with inbox.connect() as connection:
                    connection.execute(
                        "UPDATE briefs SET created_at = ? WHERE id = ?",
                        (0, old_id),
                    )
                self.assertEqual(inbox.list_briefs(), [])

                for number in range(inbox.MAX_BRIEFS_PER_PROJECT + 1):
                    inbox.record("codex", str(root), f"Brief {number}.")
                items = inbox.list_briefs()
                self.assertEqual(len(items), inbox.MAX_BRIEFS_PER_PROJECT)
                self.assertNotIn("Brief 0.", [item.body for item in items])

    def test_enabled_project_is_listed_before_its_first_brief(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                inbox.ensure_project(str(root))
                self.assertEqual(inbox.list_projects(), [inbox.Project(path=str(root), delivery_mode="inbox")])
                inbox.set_delivery_mode(str(root), "speak")
                self.assertEqual(inbox.list_projects(), [inbox.Project(path=str(root), delivery_mode="speak")])

    def test_add_project_command_registers_a_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                self.assertEqual(inbox.command(["add-project", "--project", str(root)]), 0)
                self.assertEqual(inbox.list_projects()[0].path, str(root.resolve()))

    def test_set_all_delivery_modes_updates_every_configured_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            first = root / "first"
            second = root / "second"
            first.mkdir()
            second.mkdir()
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                inbox.ensure_project(str(first))
                inbox.ensure_project(str(second))
                inbox.set_all_delivery_modes("inbox")
                self.assertEqual({project.delivery_mode for project in inbox.list_projects()}, {"inbox"})

    def test_mutations_update_the_local_change_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                inbox.ensure_project(str(root))
                token = inbox.change_token_path()
                before = token.stat().st_mtime_ns
                inbox.set_delivery_mode(str(root), "speak")
                self.assertGreaterEqual(token.stat().st_mtime_ns, before)

    def test_reading_does_not_update_the_local_change_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                inbox.ensure_project(str(root))
                token = inbox.change_token_path()
                before = token.stat().st_mtime_ns
                inbox.list_briefs()
                self.assertEqual(token.stat().st_mtime_ns, before)

    def test_failed_manual_playback_keeps_the_brief_unheard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, _, _ = inbox.record("codex", str(root), "First brief.")
                with patch.object(inbox.os, "uname", return_value=SimpleNamespace(sysname="Darwin")), patch.object(
                    inbox.subprocess, "run", return_value=SimpleNamespace(returncode=1)
                ):
                    with self.assertRaisesRegex(RuntimeError, "exit code 1"):
                        inbox.play(brief_id)
                item = next(item for item in inbox.list_briefs() if item.id == brief_id)
                self.assertIsNone(item.heard_at)

    def test_play_command_reports_a_clear_error_when_manual_playback_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, _, _ = inbox.record("codex", str(root), "First brief.")
                output = io.StringIO()
                with patch.object(inbox.os, "uname", return_value=SimpleNamespace(sysname="Darwin")), patch.object(
                    inbox.subprocess, "run", return_value=SimpleNamespace(returncode=1)
                ), redirect_stderr(output):
                    self.assertEqual(inbox.command(["play", "--id", str(brief_id)]), 1)
                self.assertIn("Agent Voice Inbox: local speech failed with exit code 1", output.getvalue())
                item = next(item for item in inbox.list_briefs() if item.id == brief_id)
                self.assertIsNone(item.heard_at)

    @unittest.skipIf(os.name == "nt", "fcntl locking is unavailable on Windows")
    def test_playback_lock_serializes_workers(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                context = multiprocessing.get_context("fork")
                ready = context.Event()
                release = context.Event()
                worker = context.Process(target=hold_playback_lock, args=(ready, release))
                worker.start()
                self.assertTrue(ready.wait(2))

                acquired = threading.Event()

                def wait_for_lock():
                    with playback_lock():
                        acquired.set()

                waiting_worker = threading.Thread(target=wait_for_lock)
                waiting_worker.start()
                self.assertFalse(acquired.wait(0.15))
                release.set()
                self.assertTrue(acquired.wait(2))
                waiting_worker.join(2)
                worker.join(2)
                self.assertEqual(worker.exitcode, 0)

    def test_manual_playback_uses_the_shared_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, _, _ = inbox.record("codex", str(root), "First brief.")
                with patch.object(inbox.os, "uname", return_value=SimpleNamespace(sysname="Darwin")), patch.object(
                    inbox.subprocess, "run", return_value=SimpleNamespace(returncode=0)
                ), patch.object(inbox, "playback_lock", return_value=nullcontext()) as lock:
                    inbox.play(brief_id)
                lock.assert_called_once_with()

    def test_history_brief_can_be_replayed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, _, _ = inbox.record("codex", str(root), "First brief.")
                inbox.mark_heard(brief_id)
                with patch.object(inbox.os, "uname", return_value=SimpleNamespace(sysname="Darwin")), patch.object(
                    inbox.subprocess, "run", return_value=SimpleNamespace(returncode=0)
                ) as say:
                    inbox.play(brief_id)
                say.assert_called_once()
                item = next(item for item in inbox.list_briefs() if item.id == brief_id)
                self.assertIsNotNone(item.heard_at)

    @unittest.skipIf(os.name == "nt", "fcntl locking is unavailable on Windows")
    def test_two_queued_unheard_plays_speak_only_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, _, _ = inbox.record("codex", str(root), "First brief.")
                context = multiprocessing.get_context("fork")
                ready = context.Event()
                release = context.Event()
                lock_holder = context.Process(target=hold_playback_lock, args=(ready, release))
                lock_holder.start()
                self.assertTrue(ready.wait(2))

                both_checked = threading.Event()
                checks_lock = threading.Lock()
                checks = [0]
                original_state = inbox.brief_was_heard

                def synchronized_state(identifier):
                    state = original_state(identifier)
                    with checks_lock:
                        checks[0] += 1
                        if checks[0] == 2:
                            both_checked.set()
                    return state

                outcomes = []

                def queued_play():
                    try:
                        inbox.play(brief_id)
                        outcomes.append("played")
                    except ValueError:
                        outcomes.append("skipped")

                with patch.object(inbox.os, "uname", return_value=SimpleNamespace(sysname="Darwin")), patch.object(
                    inbox, "brief_was_heard", side_effect=synchronized_state
                ), patch.object(inbox.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as say:
                    first = threading.Thread(target=queued_play)
                    second = threading.Thread(target=queued_play)
                    first.start()
                    second.start()
                    self.assertTrue(both_checked.wait(2))
                    release.set()
                    first.join(2)
                    second.join(2)

                lock_holder.join(2)
                self.assertEqual(lock_holder.exitcode, 0)
                self.assertEqual(say.call_count, 1)
                self.assertEqual(sorted(outcomes), ["played", "skipped"])

    @unittest.skipIf(os.name == "nt", "fcntl locking is unavailable on Windows")
    def test_discarded_brief_is_not_spoken_after_waiting_for_the_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "inbox.sqlite3"
            with patch.dict(os.environ, {"AGENT_VOICE_INBOX_DB": str(database)}, clear=False):
                brief_id, _, _ = inbox.record("codex", str(root), "First brief.")
                context = multiprocessing.get_context("fork")
                ready = context.Event()
                release = context.Event()
                lock_holder = context.Process(target=hold_playback_lock, args=(ready, release))
                lock_holder.start()
                self.assertTrue(ready.wait(2))

                errors = []
                started = threading.Event()

                def queued_play():
                    started.set()
                    try:
                        inbox.play(brief_id)
                    except ValueError as error:
                        errors.append(str(error))

                with patch.object(inbox.os, "uname", return_value=SimpleNamespace(sysname="Darwin")), patch.object(
                    inbox.subprocess, "run", return_value=SimpleNamespace(returncode=0)
                ) as say:
                    waiting_play = threading.Thread(target=queued_play)
                    waiting_play.start()
                    self.assertTrue(started.wait(1))
                    inbox.discard(brief_id)
                    release.set()
                    waiting_play.join(2)

                lock_holder.join(2)
                self.assertEqual(lock_holder.exitcode, 0)
                self.assertFalse(waiting_play.is_alive())
                self.assertEqual(len(errors), 1)
                self.assertIn("no longer available", errors[0])
                say.assert_not_called()
