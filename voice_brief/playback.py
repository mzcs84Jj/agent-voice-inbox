"""Cross-process coordination and controls for local audio playback."""

import json
import os
import signal
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, Optional, Sequence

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


def playback_directory() -> Path:
    return playback_lock_path().parent


def active_playback_path() -> Path:
    return playback_directory() / "active-playback.json"


def playback_change_token_path() -> Path:
    return playback_directory() / "playback.changed"


def notify_playback_change() -> None:
    playback_directory().mkdir(parents=True, exist_ok=True)
    playback_change_token_path().touch()


def _write_active_playback(state: Dict[str, object]) -> None:
    path = active_playback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    temporary.replace(path)
    notify_playback_change()


def _read_active_playback() -> Optional[Dict[str, object]]:
    try:
        state = json.loads(active_playback_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None
    return state if isinstance(state, dict) and isinstance(state.get("pid"), int) else None


def _process_is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def active_playback() -> Optional[Dict[str, object]]:
    state = _read_active_playback()
    if not state:
        return None
    if _process_is_running(int(state["pid"])):
        return state
    clear_active_playback(int(state["pid"]))
    return None


def clear_active_playback(pid: Optional[int] = None) -> None:
    state = _read_active_playback()
    if pid is not None and state and state.get("pid") != pid:
        return
    try:
        active_playback_path().unlink()
    except FileNotFoundError:
        return
    notify_playback_change()


@contextmanager
def active_playback_process(pid: int) -> Iterator[None]:
    _write_active_playback({"pid": pid, "paused": False})
    try:
        yield
    finally:
        clear_active_playback(pid)


def run_active_process(command: Sequence[str], text: str) -> int:
    """Run one speech command and make its exact child PID controllable."""
    process = subprocess.Popen(list(command), stdin=subprocess.PIPE, text=True)
    with active_playback_process(process.pid):
        process.communicate(text)
    return process.returncode


def control_active_playback(action: str) -> bool:
    """Pause, resume, or stop the active local speech process."""
    state = active_playback()
    if not state:
        return False
    pid = int(state["pid"])
    signals = {"pause": signal.SIGSTOP, "resume": signal.SIGCONT, "stop": signal.SIGTERM}
    if action not in signals:
        raise ValueError(f"unknown playback action: {action}")
    try:
        os.kill(pid, signals[action])
    except OSError:
        clear_active_playback(pid)
        return False
    if action == "stop":
        return True
    state["paused"] = action == "pause"
    _write_active_playback(state)
    return True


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
