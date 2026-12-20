"""Cross-process coordination and controls for local audio playback."""

import json
import os
import platform
import signal
import socket
import subprocess
import tempfile
import threading
import uuid
from contextlib import contextmanager
from hashlib import sha256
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


def playback_socket_path() -> Path:
    """Keep the Unix socket below platform pathname limits.

    Database paths may be arbitrarily deep. `/tmp` is short on macOS, while
    the user ID and a database-derived digest keep simultaneous installations
    isolated from each other.
    """
    identity = str(playback_lock_path()).encode("utf-8")
    user_id = getattr(os, "getuid", lambda: 0)()
    return Path("/tmp") / f"agent-voice-{user_id}-{sha256(identity).hexdigest()[:12]}.sock"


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


def active_playback() -> Optional[Dict[str, object]]:
    state = _read_active_playback()
    if not state:
        return None
    response = _send_control_request(state, "status")
    if response and response.get("active"):
        return {"pid": int(response["pid"]), "paused": bool(response["paused"])}
    clear_active_playback(str(state.get("session", "")))
    return None


def clear_active_playback(session: Optional[str] = None) -> None:
    state = _read_active_playback()
    if session is not None and state and state.get("session") != session:
        return
    try:
        active_playback_path().unlink()
    except FileNotFoundError:
        return
    notify_playback_change()


def _send_control_request(state: Dict[str, object], action: str) -> Optional[Dict[str, object]]:
    session = state.get("session")
    if not isinstance(session, str):
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(0.5)
            client.connect(str(playback_socket_path()))
            client.sendall(json.dumps({"action": action, "session": session}).encode("utf-8"))
            return json.loads(client.recv(4096).decode("utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None


class PlaybackControlServer:
    """Owns control of one live child process through an identity-safe socket."""

    def __init__(self, process: subprocess.Popen, session: str):
        self.process = process
        self.session = session
        self.state: Dict[str, object] = {"pid": process.pid, "paused": False, "session": session}
        self.state_lock = threading.Lock()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.listener: Optional[socket.socket] = None

    def start(self) -> None:
        path = playback_socket_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(path))
        listener.listen(4)
        listener.settimeout(0.1)
        self.listener = listener
        _write_active_playback(self.state)
        self.thread.start()

    def close(self) -> None:
        self.stopped.set()
        if self.listener:
            self.listener.close()
        self.thread.join(timeout=1)
        try:
            playback_socket_path().unlink()
        except FileNotFoundError:
            pass
        clear_active_playback(self.session)

    def _serve(self) -> None:
        while not self.stopped.is_set():
            try:
                assert self.listener is not None
                connection, _ = self.listener.accept()
            except (OSError, socket.timeout):
                continue
            with connection:
                try:
                    request = json.loads(connection.recv(4096).decode("utf-8"))
                    response = self._handle(request)
                except (ValueError, json.JSONDecodeError, OSError):
                    response = {"active": False}
                connection.sendall(json.dumps(response).encode("utf-8"))

    def _handle(self, request: Dict[str, object]) -> Dict[str, object]:
        if request.get("session") != self.session or self.process.poll() is not None:
            return {"active": False}
        action = request.get("action")
        with self.state_lock:
            if action == "status":
                return {"active": True, "pid": self.process.pid, "paused": self.state["paused"]}
            signals = {"pause": signal.SIGSTOP, "resume": signal.SIGCONT, "stop": signal.SIGTERM}
            if action not in signals:
                return {"active": False}
            if action == "stop" and self.state["paused"]:
                # SIGTERM remains pending for a stopped process. Continue the
                # playback group first so Stop always takes effect.
                self._signal_process_group(signal.SIGCONT)
            self._signal_process_group(signals[action])
            if action != "stop":
                self.state["paused"] = action == "pause"
                _write_active_playback(self.state)
            return {"active": True, "pid": self.process.pid, "paused": self.state["paused"]}

    def _signal_process_group(self, value: signal.Signals) -> None:
        """Control `say` and every child it owns, not only its launcher."""
        try:
            os.killpg(self.process.pid, value)
        except (AttributeError, ProcessLookupError, PermissionError, OSError):
            # Unit-test doubles and older callers may not run in a dedicated
            # group. The direct signal still preserves their previous behavior.
            self.process.send_signal(value)


@contextmanager
def active_playback_process(process: subprocess.Popen) -> Iterator[None]:
    server = PlaybackControlServer(process, uuid.uuid4().hex)
    try:
        server.start()
    except Exception:
        _terminate_process(process)
        raise
    try:
        yield
    finally:
        server.close()


def _terminate_process(process: subprocess.Popen) -> None:
    """Avoid orphaned speech when control-server startup fails."""
    try:
        process.terminate()
        process.wait(timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        try:
            process.kill()
            process.wait(timeout=1)
        except (OSError, subprocess.TimeoutExpired):
            pass


def run_active_process(command: Sequence[str], text: str) -> int:
    """Run speech and make the process that emits audio controllable."""
    if platform.system() == "Darwin" and command and command[0] == "say":
        return _run_macos_speech(command, text)
    return _run_controllable_process(command, text)


def _run_macos_speech(command: Sequence[str], text: str) -> int:
    """Render with `say`, then control the actual local audio player.

    macOS may keep speaking through an internal service after the `say` launcher
    has received a signal. Rendering an ephemeral AIFF first lets Pause and Stop
    address `afplay`, the process that owns the audible playback.
    """
    with tempfile.TemporaryDirectory(prefix="agent-voice-inbox-") as directory:
        audio_path = Path(directory) / "brief.aiff"
        renderer = subprocess.Popen(
            [*command, "-o", str(audio_path)],
            stdin=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        renderer.communicate(text)
        if renderer.returncode:
            return renderer.returncode
        return _run_controllable_process(["afplay", str(audio_path)], "")


def _run_controllable_process(command: Sequence[str], text: str) -> int:
    """Run one local audio process in a dedicated controllable group."""
    # A dedicated group lets Pause and Stop reach the macOS speech worker that
    # `say` may launch below its own process.
    process = subprocess.Popen(list(command), stdin=subprocess.PIPE, text=True, start_new_session=True)
    with active_playback_process(process):
        process.communicate(text)
    return process.returncode


def control_active_playback(action: str) -> bool:
    """Pause, resume, or stop the active local speech process."""
    state = _read_active_playback()
    if not state:
        return False
    response = _send_control_request(state, action)
    if response and response.get("active"):
        return True
    clear_active_playback(str(state.get("session", "")))
    return False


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
