#!/usr/bin/env python3
# agent-voice-inbox-managed
"""Speak Codex voice briefs locally on macOS.

This lifecycle hook reads JSON from stdin and always returns JSON on stdout.
Audio runs in a detached child process, so Codex never waits for speech.
"""

import json
import os
import platform
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path
from typing import Optional

import fcntl

SOURCE_HOME = Path(__file__).resolve().parents[1]
PACKAGE_HOME = Path(os.environ.get("AGENT_VOICE_INBOX_HOME", Path.home() / ".agent-voice-inbox"))
if (SOURCE_HOME / "voice_brief").is_dir():
    sys.path.insert(0, str(SOURCE_HOME))
elif PACKAGE_HOME.is_dir():
    sys.path.insert(0, str(PACKAGE_HOME))

from voice_brief.core import clean, extract_audio_brief, project_is_enabled
from voice_brief.inbox import mark_heard, pending_brief_body, record
from voice_brief.locales import message, resolve_locale
from voice_brief.playback import playback_lock

STATE_DIR = Path(os.environ.get("VOICE_BRIEF_STATE_DIR", Path.home() / ".codex" / "voice-brief"))
LAST_BRIEF = STATE_DIR / "last-brief.txt"
MUTED = STATE_DIR / "muted"
RECENT_DELIVERY = STATE_DIR / "recent-delivery.json"
DELIVERY_LOCK = STATE_DIR / "delivery.lock"
MAX_CHARS = 1200
DUPLICATE_WINDOW_SECONDS = 12

LOCALE = resolve_locale(os.environ.get("VOICE_BRIEF_LOCALE"), "pt-BR")


def extract_brief(message: str) -> str:
    """Compatibility wrapper for provider tests and callers."""
    return extract_audio_brief(message)


def finish_playback(success: bool, brief_id: Optional[int], mark_on_success: bool) -> bool:
    if success and brief_id is not None and mark_on_success:
        mark_heard(brief_id)
    return success


def speak(text: str, brief_id: Optional[int] = None, mark_on_success: bool = False) -> bool:
    text = clean(text)
    if not text or MUTED.exists():
        return False
    if os.environ.get("VOICE_BRIEF_DRY_RUN") == "1":
        print(text, file=sys.stderr)
        return finish_playback(True, brief_id, mark_on_success)
    if platform.system() == "Darwin":
        with playback_lock():
            if MUTED.exists():
                return False
            if brief_id is not None and pending_brief_body(brief_id) is None:
                return False
            rate = os.environ.get("VOICE_BRIEF_RATE", os.environ.get("CLAUDE_VOICE_RATE", "190"))
            try:
                success = subprocess.run(["say", "-r", rate], input=text, text=True).returncode == 0
            except OSError:
                success = False
            return finish_playback(success, brief_id, mark_on_success)
    return False


def is_recent_delivery(text: str, key: str) -> bool:
    """Suppress duplicate hook events without suppressing a later manual replay."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    fingerprint = sha256(f"{key}\n{text}".encode("utf-8")).hexdigest()
    now = time.time()
    with DELIVERY_LOCK.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            previous = json.loads(RECENT_DELIVERY.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            previous = {}
        duplicate = (
            previous.get("fingerprint") == fingerprint
            and now - previous.get("timestamp", 0) < DUPLICATE_WINDOW_SECONDS
        )
        if not duplicate:
            RECENT_DELIVERY.write_text(
                json.dumps({"fingerprint": fingerprint, "timestamp": now}),
                encoding="utf-8",
            )
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    return duplicate


def speak_detached(
    text: str,
    remember: bool = True,
    dedupe_key: str = "",
    deduplicate: bool = True,
    brief_id: Optional[int] = None,
) -> bool:
    """Start a worker; the worker marks a brief heard after successful speech."""
    if not text or MUTED.exists():
        return False
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if deduplicate and is_recent_delivery(text, dedupe_key):
        return False
    command = [sys.executable, str(Path(__file__).resolve()), "--speak", text]
    if remember:
        command.append("--remember")
    if brief_id is not None:
        command.extend(["--brief-id", str(brief_id)])
    try:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True


def deliver(cwd: str, text: str, kind: str, dedupe_key: str) -> None:
    """Deduplicate an event, store it, then speak it when the project allows it."""
    if is_recent_delivery(text, dedupe_key):
        return
    try:
        brief_id, mode, _ = record("codex", cwd, text, kind)
    except (OSError, ValueError):
        speak_detached(text, remember=kind == "brief", dedupe_key=dedupe_key, deduplicate=False)
        return
    if mode == "speak":
        speak_detached(
            text,
            remember=kind == "brief",
            dedupe_key=dedupe_key,
            deduplicate=False,
            brief_id=brief_id,
        )


def handle_hook() -> None:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    event = payload.get("hook_event_name", "")
    event_key = f"{event}:{payload.get('turn_id', '')}"
    if event == "PermissionRequest":
        if not project_is_enabled(payload.get("cwd", ""), "AGENTS.md"):
            return
        deliver(payload.get("cwd", ""), message(LOCALE, "permission"), "notification", event_key)
        return
    if event != "Stop" or payload.get("stop_hook_active"):
        return
    if not project_is_enabled(payload.get("cwd", ""), "AGENTS.md"):
        return
    brief = extract_brief(payload.get("last_assistant_message", ""))
    if not brief:
        return
    deliver(payload.get("cwd", ""), brief, "brief", event_key)


def optional_brief_id(argv: list[str]) -> Optional[int]:
    if "--brief-id" not in argv:
        return None
    index = argv.index("--brief-id") + 1
    try:
        return int(argv[index])
    except (IndexError, ValueError):
        return None


def main(argv: list[str]) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if "--hook" in argv:
        handle_hook()
        print("{}")
    elif "--repeat" in argv and LAST_BRIEF.exists():
        speak(LAST_BRIEF.read_text(encoding="utf-8"))
    elif "--speak" in argv:
        index = argv.index("--speak")
        text = argv[index + 1] if index + 1 < len(argv) else ""
        brief_id = optional_brief_id(argv)
        if speak(text, brief_id=brief_id, mark_on_success=brief_id is not None):
            if "--remember" in argv:
                LAST_BRIEF.write_text(text, encoding="utf-8")
    elif "--mute" in argv:
        MUTED.touch()
        print(message(LOCALE, "voice_off"))
    elif "--unmute" in argv:
        MUTED.unlink(missing_ok=True)
        print(message(LOCALE, "voice_on"))
    elif "--status" in argv:
        print(message(LOCALE, "status", state=message(LOCALE, "off" if MUTED.exists() else "on"), last=message(LOCALE, "available" if LAST_BRIEF.exists() else "none")))
    elif "--test" in argv:
        index = argv.index("--test")
        speak(argv[index + 1] if index + 1 < len(argv) else message(LOCALE, "test"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
