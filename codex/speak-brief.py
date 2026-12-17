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
from pathlib import Path

STATE_DIR = Path(os.environ.get("VOICE_BRIEF_STATE_DIR", Path.home() / ".codex" / "voice-brief"))
LAST_BRIEF = STATE_DIR / "last-brief.txt"
MUTED = STATE_DIR / "muted"
MAX_CHARS = 1200

BRIEF_RE = re.compile(r"<!--\s*AUDIO_BRIEF\s*-->(.*?)<!--\s*/AUDIO_BRIEF\s*-->", re.DOTALL)
NO_AUDIO_RE = re.compile(r"<!--\s*NO_AUDIO\s*-->")
QUESTION_ROUND_RE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?Q(\d+)\b[^\n]*[?:]", re.MULTILINE)
NOTHING_NEEDED_RE = re.compile(r"preciso de voc[eê]\s*:\s*nada\b", re.IGNORECASE)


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


def speak_detached(text: str, remember: bool = True) -> None:
    if not text or MUTED.exists():
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if remember:
        LAST_BRIEF.write_text(text, encoding="utf-8")
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--repeat"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def should_speak(brief: str) -> bool:
    """Only interrupt when the agent explicitly needs the user's attention."""
    return bool(brief) and not NOTHING_NEEDED_RE.search(brief)


def handle_hook() -> None:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    event = payload.get("hook_event_name", "")
    if event == "PermissionRequest":
        speak_detached("O Codex precisa da sua aprovação.", remember=False)
        return
    if event != "Stop" or payload.get("stop_hook_active"):
        return
    brief = extract_brief(payload.get("last_assistant_message", ""))
    if not brief:
        return
    if not should_speak(brief):
        return
    speak_detached(brief)


def main(argv: list[str]) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if "--hook" in argv:
        handle_hook()
        print("{}")
    elif "--repeat" in argv and LAST_BRIEF.exists():
        speak(LAST_BRIEF.read_text(encoding="utf-8"))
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
