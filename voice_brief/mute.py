"""Shared mute-state locations for hooks and the macOS inbox app."""

import os
from pathlib import Path
from typing import Optional

from voice_brief.inbox import notify_change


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
    try:
        current = path.read_text(encoding="utf-8").strip()
    except OSError:
        current = ""
    if current == resolved:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / f".{provider}.{os.getpid()}.tmp"
    temporary.write_text(resolved + "\n", encoding="utf-8")
    temporary.replace(path)
    if notify:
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
