"""Persistent local inbox shared by Agent Voice Inbox hooks and the macOS app."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Sequence

from voice_brief.core import clean
from voice_brief.playback import active_playback, control_active_playback, playback_lock, run_active_process


DEFAULT_DB_PATH = Path.home() / ".agent-voice-inbox" / "inbox.sqlite3"
DELIVERY_MODES = ("speak", "inbox")
HISTORY_RETENTION_SECONDS = 30 * 24 * 60 * 60
MAX_BRIEFS_PER_PROJECT = 100
CHANGE_TOKEN_NAME = "inbox.changed"


@dataclass
class Brief:
    id: int
    provider: str
    project_path: str
    kind: str
    body: str
    created_at: int
    heard_at: Optional[int]
    discarded_at: Optional[int]
    delivery_mode: str


@dataclass
class Project:
    path: str
    delivery_mode: str


def database_path() -> Path:
    return Path(os.environ.get("AGENT_VOICE_INBOX_DB", DEFAULT_DB_PATH)).expanduser()


def change_token_path() -> Path:
    return database_path().parent / CHANGE_TOKEN_NAME


def notify_change() -> None:
    """Signal local app instances without polling the SQLite database."""
    change_token_path().touch()


def connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    token = change_token_path()
    if not token.exists():
        token.touch()
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            path TEXT PRIMARY KEY,
            delivery_mode TEXT NOT NULL CHECK(delivery_mode IN ('speak', 'inbox')),
            updated_at INTEGER NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS briefs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            provider TEXT NOT NULL,
            project_path TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('brief', 'notification')),
            body TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            heard_at INTEGER,
            discarded_at INTEGER
        )
        """
    )
    connection.execute("CREATE INDEX IF NOT EXISTS briefs_inbox_idx ON briefs(discarded_at, heard_at, created_at DESC)")
    return connection


def project_root(cwd: str) -> Path:
    current = Path(cwd or Path.cwd()).expanduser().resolve()
    home = Path.home().resolve()
    probe = current
    while True:
        if (probe / ".git").exists():
            return probe
        if probe == home or probe.parent == probe:
            return current
        probe = probe.parent


def delivery_mode(project_path: str) -> str:
    with connect() as connection:
        row = connection.execute("SELECT delivery_mode FROM projects WHERE path = ?", (project_path,)).fetchone()
    return row["delivery_mode"] if row else "inbox"


def set_delivery_mode(project_path: str, mode: str) -> None:
    if mode not in DELIVERY_MODES:
        raise ValueError(f"unknown delivery mode: {mode}")
    timestamp = int(time.time())
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO projects(path, delivery_mode, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET delivery_mode = excluded.delivery_mode, updated_at = excluded.updated_at
            """,
            (project_path, mode, timestamp),
        )
    notify_change()


def set_all_delivery_modes(mode: str) -> None:
    if mode not in DELIVERY_MODES:
        raise ValueError(f"unknown delivery mode: {mode}")
    with connect() as connection:
        connection.execute(
            "UPDATE projects SET delivery_mode = ?, updated_at = ?",
            (mode, int(time.time())),
        )
    notify_change()


def ensure_project(project_path: str) -> None:
    """Register an enabled project so its delivery preference is configurable."""
    with connect() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO projects(path, delivery_mode, updated_at) VALUES (?, 'inbox', ?)",
            (project_path, int(time.time())),
        )
    notify_change()


def remove_project(project_path: str) -> None:
    with connect() as connection:
        connection.execute("DELETE FROM projects WHERE path = ?", (project_path,))
    notify_change()


def prune() -> None:
    """Keep the local inbox as recent working context, not a permanent archive."""
    cutoff = int(time.time()) - HISTORY_RETENTION_SECONDS
    with connect() as connection:
        connection.execute("DELETE FROM briefs WHERE created_at < ?", (cutoff,))
        projects = connection.execute("SELECT DISTINCT project_path FROM briefs").fetchall()
        for project in projects:
            old_rows = connection.execute(
                """
                SELECT id FROM briefs WHERE project_path = ?
                ORDER BY created_at DESC, id DESC
                LIMIT -1 OFFSET ?
                """,
                (project["project_path"], MAX_BRIEFS_PER_PROJECT),
            ).fetchall()
            if old_rows:
                connection.executemany("DELETE FROM briefs WHERE id = ?", [(row["id"],) for row in old_rows])


def record(provider: str, cwd: str, body: str, kind: str = "brief") -> tuple[int, str, str]:
    text = clean(body)
    if not text:
        raise ValueError("cannot record an empty brief")
    if kind not in ("brief", "notification"):
        raise ValueError(f"unknown inbox item kind: {kind}")
    root = str(project_root(cwd))
    timestamp = int(time.time())
    with connect() as connection:
        row = connection.execute("SELECT delivery_mode FROM projects WHERE path = ?", (root,)).fetchone()
        mode = row["delivery_mode"] if row else "inbox"
        cursor = connection.execute(
            "INSERT INTO briefs(provider, project_path, kind, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (provider, root, kind, text, timestamp),
        )
    prune()
    notify_change()
    return cursor.lastrowid, mode, root


def list_briefs(include_discarded: bool = False) -> list[Brief]:
    prune()
    query = """
        SELECT briefs.id, provider, project_path, kind, body, created_at, heard_at, discarded_at,
               COALESCE(projects.delivery_mode, 'inbox') AS delivery_mode
        FROM briefs LEFT JOIN projects ON projects.path = briefs.project_path
    """
    if not include_discarded:
        query += " WHERE discarded_at IS NULL"
    query += " ORDER BY created_at DESC, id DESC"
    with connect() as connection:
        rows = connection.execute(query).fetchall()
    return [Brief(**dict(row)) for row in rows]


def list_projects() -> list[Project]:
    query = """
        SELECT path, delivery_mode FROM projects
        UNION
        SELECT briefs.project_path AS path, COALESCE(projects.delivery_mode, 'inbox') AS delivery_mode
        FROM briefs LEFT JOIN projects ON projects.path = briefs.project_path
        ORDER BY path
    """
    with connect() as connection:
        rows = connection.execute(query).fetchall()
    return [Project(**dict(row)) for row in rows]


def mark_heard(brief_id: int) -> None:
    with connect() as connection:
        connection.execute("UPDATE briefs SET heard_at = ? WHERE id = ?", (int(time.time()), brief_id))
    notify_change()


def discard(brief_id: int) -> None:
    with connect() as connection:
        connection.execute("DELETE FROM briefs WHERE id = ?", (brief_id,))
    notify_change()


def pending_brief_body(brief_id: int) -> Optional[str]:
    """Return a brief only while it can still be played exactly once."""
    with connect() as connection:
        row = connection.execute(
            "SELECT body FROM briefs WHERE id = ? AND discarded_at IS NULL AND heard_at IS NULL",
            (brief_id,),
        ).fetchone()
    return row["body"] if row else None


def available_brief_body(brief_id: int) -> Optional[str]:
    """Return a brief unless it was discarded."""
    with connect() as connection:
        row = connection.execute(
            "SELECT body FROM briefs WHERE id = ? AND discarded_at IS NULL",
            (brief_id,),
        ).fetchone()
    return row["body"] if row else None


def brief_was_heard(brief_id: int) -> Optional[bool]:
    """Capture whether Play was an explicit History replay before it waits."""
    with connect() as connection:
        row = connection.execute(
            "SELECT heard_at IS NOT NULL AS heard FROM briefs WHERE id = ? AND discarded_at IS NULL",
            (brief_id,),
        ).fetchone()
    return bool(row["heard"]) if row else None


def play(brief_id: int) -> None:
    if os.uname().sysname != "Darwin":
        raise RuntimeError("playback is currently available on macOS only")
    replaying_history = brief_was_heard(brief_id)
    if replaying_history is None:
        raise ValueError(f"brief is no longer available for playback: {brief_id}")
    with playback_lock():
        body = available_brief_body(brief_id) if replaying_history else pending_brief_body(brief_id)
        if not body:
            raise ValueError(f"brief is no longer available for playback: {brief_id}")
        try:
            returncode = run_active_process(
                ["say", "-r", os.environ.get("VOICE_BRIEF_RATE", "190")], body
            )
        except OSError as error:
            raise RuntimeError(f"could not start local speech: {error}") from error
        if returncode == -15:
            return
        if returncode != 0:
            raise RuntimeError(f"local speech failed with exit code {returncode}")
        mark_heard(brief_id)


def command(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Manage the local Agent Voice Inbox history.")
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("list").add_argument("--json", action="store_true")
    subparsers.add_parser("projects").add_argument("--json", action="store_true")
    add_project_parser = subparsers.add_parser("add-project")
    add_project_parser.add_argument("--project", required=True)
    mode_parser = subparsers.add_parser("set-mode")
    mode_parser.add_argument("--project", required=True)
    mode_parser.add_argument("--mode", required=True, choices=DELIVERY_MODES)
    all_mode_parser = subparsers.add_parser("set-all-mode")
    all_mode_parser.add_argument("--mode", required=True, choices=DELIVERY_MODES)
    play_parser = subparsers.add_parser("play")
    play_parser.add_argument("--id", required=True, type=int)
    heard_parser = subparsers.add_parser("mark-heard")
    heard_parser.add_argument("--id", required=True, type=int)
    discard_parser = subparsers.add_parser("discard")
    discard_parser.add_argument("--id", required=True, type=int)
    subparsers.add_parser("playback-status").add_argument("--json", action="store_true")
    playback_parser = subparsers.add_parser("playback")
    playback_parser.add_argument("action", choices=("pause", "resume", "stop"))
    args = parser.parse_args(argv)

    if args.action == "list":
        items = [asdict(item) for item in list_briefs()]
        if args.json:
            print(json.dumps(items, ensure_ascii=False))
        else:
            for item in items:
                print(f"{item['id']} | {item['provider']} | {item['project_path']} | {item['body']}")
    elif args.action == "projects":
        items = [asdict(item) for item in list_projects()]
        if args.json:
            print(json.dumps(items, ensure_ascii=False))
        else:
            for item in items:
                print(f"{item['path']} | {item['delivery_mode']}")
    elif args.action == "add-project":
        ensure_project(str(Path(args.project).expanduser().resolve()))
    elif args.action == "set-mode":
        set_delivery_mode(str(Path(args.project).expanduser().resolve()), args.mode)
    elif args.action == "set-all-mode":
        set_all_delivery_modes(args.mode)
    elif args.action == "play":
        try:
            play(args.id)
        except (RuntimeError, ValueError) as error:
            print(f"Agent Voice Inbox: {error}", file=sys.stderr)
            return 1
    elif args.action == "mark-heard":
        mark_heard(args.id)
    elif args.action == "discard":
        discard(args.id)
    elif args.action == "playback-status":
        status = active_playback()
        if args.json:
            print(json.dumps(status))
        elif status:
            print("paused" if status.get("paused") else "playing")
        else:
            print("idle")
    elif args.action == "playback":
        if not control_active_playback(args.action):
            print("No active playback.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(command())
