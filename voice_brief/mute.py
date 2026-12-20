"""Shared mute-state locations for hooks and the macOS inbox app."""

import json
import os
from pathlib import Path
from typing import Optional

from voice_brief.inbox import notify_change

try:
    import fcntl
except ImportError:  # Windows has no fcntl; the macOS inbox is unaffected.
    fcntl = None


STATE_DIRECTORY_NAME = "provider-mute-paths"


def state_file(provider: str, home: Optional[Path] = None) -> Path:
    root = home or Path.home()
    return root / ".agent-voice-inbox" / STATE_DIRECTORY_NAME / provider


def remember_mute_path(provider: str, mute_path: Path, notify: bool = True) -> None:
    """Persist a provider's effective mute location for the GUI process.

    Codex can be launched with VOICE_BRIEF_STATE_DIR while the menu-bar app is
    launched by Finder without that environment. Storing the resolved path in a
    fixed per-user runtime directory lets both processes observe the same flag.
    """
    path = state_file(provider)
    resolved = str(mute_path.expanduser())
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / f".{provider}.lock"
    changed = False
    with lock_path.open("a+") as lock:
        if fcntl:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            paths = _read_mute_paths(path)
            if resolved not in paths:
                temporary = path.parent / f".{provider}.{os.getpid()}.tmp"
                paths.append(resolved)
                temporary.write_text(json.dumps(paths, ensure_ascii=False) + "\n", encoding="utf-8")
                temporary.replace(path)
                changed = True
        finally:
            if fcntl:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    if changed and notify:
        notify_change()


def set_muted(provider: str, mute_path: Path, muted: bool) -> None:
    """Update the provider flag and wake the inbox app to reconsider briefs."""
    remember_mute_path(provider, mute_path, notify=False)
    if muted:
        mute_path.parent.mkdir(parents=True, exist_ok=True)
        mute_path.touch()
    else:
        mute_path.unlink(missing_ok=True)
    notify_change()


def _read_mute_paths(path: Path) -> list[str]:
    """Read the path registry, accepting the earlier one-path file format."""
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return [value] if value else []
    if not isinstance(parsed, list):
        return [value] if value else []
    return [item for item in parsed if isinstance(item, str) and item]
