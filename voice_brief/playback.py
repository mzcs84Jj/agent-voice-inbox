"""Cross-process coordination for local audio playback."""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl.
    fcntl = None


def playback_lock_path() -> Path:
    """Use the shared inbox directory so every provider uses one lock."""
    database = os.environ.get("AGENT_VOICE_INBOX_DB")
    if database:
        return Path(database).expanduser().parent / "playback.lock"
    return Path.home() / ".agent-voice-inbox" / "playback.lock"


@contextmanager
def playback_lock() -> Iterator[None]:
    """Serialize local speech without keeping hooks or the UI on the main thread."""
    path = playback_lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
