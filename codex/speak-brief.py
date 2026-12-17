#!/usr/bin/env python3
"""Speak Codex voice briefs locally on macOS.

This lifecycle hook reads JSON from stdin and always returns JSON on stdout.
Audio runs in a detached child process, so Codex never waits for speech.
"""

import json
import os
import platform
import re
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

import fcntl

STATE_DIR = Path(os.environ.get("VOICE_BRIEF_STATE_DIR", Path.home() / ".codex" / "voice-brief"))
LAST_BRIEF = STATE_DIR / "last-brief.txt"
MUTED = STATE_DIR / "muted"
RECENT_DELIVERY = STATE_DIR / "recent-delivery.json"
DELIVERY_LOCK = STATE_DIR / "delivery.lock"
MAX_CHARS = 1200
DUPLICATE_WINDOW_SECONDS = 12

BRIEF_RE = re.compile(r"<!--\s*AUDIO_BRIEF\s*-->(.*?)<!--\s*/AUDIO_BRIEF\s*-->", re.DOTALL)
NO_AUDIO_RE = re.compile(r"<!--\s*NO_AUDIO\s*-->")
QUESTION_ROUND_RE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?Q(\d+)\b[^\n]*[?:]", re.MULTILINE)
NOTHING_NEEDED_RE = re.compile(
    r"\s*preciso de voc[eê]\s*:\s*nada(?:\s+por\s+agora)?\s*[.!?]?",
    re.IGNORECASE,
)


def clean(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#*_>|-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


def extract_brief(message: str) -> str:
    message = message or ""
    if NO_AUDIO_RE.search(message) or len(set(QUESTION_ROUND_RE.findall(message))) >= 2:
        return ""
    match = BRIEF_RE.search(message)
    return clean(match.group(1)) if match else ""


def speak(text: str) -> None:
    text = clean(text)
    if not text or MUTED.exists():
        return
    if os.environ.get("VOICE_BRIEF_DRY_RUN") == "1":
        print(text, file=sys.stderr)
        return
    if platform.system() == "Darwin":
        rate = os.environ.get("VOICE_BRIEF_RATE", os.environ.get("CLAUDE_VOICE_RATE", "190"))
        subprocess.run(["say", "-r", rate], input=text, text=True)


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


def speak_detached(text: str, remember: bool = True, dedupe_key: str = "") -> None:
    if not text or MUTED.exists():
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if is_recent_delivery(text, dedupe_key):
        return
    if remember:
        LAST_BRIEF.write_text(text, encoding="utf-8")
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--speak", text],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def speech_text(brief: str) -> str:
    """Keep the result audible while omitting an unnecessary call to action."""
    return clean(NOTHING_NEEDED_RE.sub(" ", brief))


def handle_hook() -> None:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    event = payload.get("hook_event_name", "")
    event_key = f"{event}:{payload.get('turn_id', '')}"
    if event == "PermissionRequest":
        speak_detached("O Codex precisa da sua aprovação.", remember=False, dedupe_key=event_key)
        return
    if event != "Stop" or payload.get("stop_hook_active"):
        return
    brief = extract_brief(payload.get("last_assistant_message", ""))
    if not brief:
        return
    spoken = speech_text(brief)
    if not spoken:
        return
    speak_detached(spoken, dedupe_key=event_key)


def main(argv: list[str]) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if "--hook" in argv:
        handle_hook()
        print("{}")
    elif "--repeat" in argv and LAST_BRIEF.exists():
        speak(LAST_BRIEF.read_text(encoding="utf-8"))
    elif "--speak" in argv:
        index = argv.index("--speak")
        speak(argv[index + 1] if index + 1 < len(argv) else "")
    elif "--mute" in argv:
        MUTED.touch()
        print("Voz desligada.")
    elif "--unmute" in argv:
        MUTED.unlink(missing_ok=True)
        print("Voz ligada.")
    elif "--status" in argv:
        state = "desligada" if MUTED.exists() else "ligada"
        last = "disponível" if LAST_BRIEF.exists() else "nenhum"
        print(f"Voz {state}. Último brief: {last}.")
    elif "--test" in argv:
        index = argv.index("--test")
        speak(argv[index + 1] if index + 1 < len(argv) else "Teste de voz funcionando.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
