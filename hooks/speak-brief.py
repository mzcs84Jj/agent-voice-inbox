#!/usr/bin/env python3
# agent-voice-inbox-managed
"""Speak a short Claude Code audio brief using only local TTS.

Modes:
  --hook            Read a Claude Code Stop/Notification hook JSON from stdin.
  --repeat          Speak the last brief again.
  --mute/--unmute   Toggle speaking (useful in meetings).
  --test "text"     Speak arbitrary text, to check the local voice.

Set CLAUDE_VOICE_DRY_RUN=1 to print instead of speaking.
Nothing here makes a network call. The only state kept is the last brief
text, a mute flag, and an idle-suppression flag, under
~/.claude/voice-brief/.
"""

import json
import os
import platform
import re
import signal
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

SOURCE_HOME = Path(__file__).resolve().parents[1]
PACKAGE_HOME = Path(os.environ.get("AGENT_VOICE_INBOX_HOME", Path.home() / ".agent-voice-inbox"))
if (SOURCE_HOME / "voice_brief").is_dir():
    sys.path.insert(0, str(SOURCE_HOME))
elif PACKAGE_HOME.is_dir():
    sys.path.insert(0, str(PACKAGE_HOME))

from voice_brief.core import clean, extract_audio_brief, project_is_enabled, suppresses_audio
from voice_brief.inbox import mark_heard, pending_brief_body, record
from voice_brief.locales import message, resolve_locale
from voice_brief.playback import playback_lock, run_active_process

STATE_DIR = Path.home() / ".claude" / "voice-brief"
LAST_BRIEF = STATE_DIR / "last-brief.txt"
MUTED = STATE_DIR / "muted"
MAX_CHARS = 1200
LOCALE = resolve_locale(os.environ.get("VOICE_BRIEF_LOCALE") or os.environ.get("CLAUDE_VOICE_LANG"), "pt-BR")
EN = LOCALE == "en"

def user_name() -> str:
    """First name for the idle nudge, never hardcoded.

    CLAUDE_VOICE_USER_NAME wins when set (set it empty for no name).
    Otherwise the macOS account's full name (`id -F`), first word only,
    falling back to the login name.
    """
    if "CLAUDE_VOICE_USER_NAME" in os.environ:
        return os.environ["CLAUDE_VOICE_USER_NAME"].strip()
    if platform.system() == "Darwin":
        try:
            full = subprocess.run(
                ["id", "-F"], capture_output=True, text=True, timeout=2
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            full = ""
        if full:
            return full.split()[0]
    login = os.environ.get("USER", "").strip()
    return login.split(".")[0].capitalize() if login else ""


def extract_brief(message: str) -> str:
    """The AUDIO_BRIEF block is the only thing that triggers speech.

    No block, no voice. That is what keeps numbered interview rounds, plain
    replies without the project instruction, and anything ending in
    <!-- NO_AUDIO --> silent. Set
    CLAUDE_VOICE_FALLBACK=1 to restore the old behaviour of speaking the
    first two sentences when no block is present.
    """
    brief = extract_audio_brief(message)
    if brief:
        return brief
    if suppresses_audio(message):
        return ""
    if os.environ.get("CLAUDE_VOICE_FALLBACK") == "1":
        plain = clean(message)
        sentences = re.split(r"(?<=[.!?])\s+", plain)
        return " ".join(sentences[:2]).strip()
    return ""


def finish_playback(success: bool, brief_id: Optional[int], mark_on_success: bool) -> bool:
    if success and brief_id is not None and mark_on_success:
        mark_heard(brief_id)
    return success


def speak(text: str, brief_id: Optional[int] = None, mark_on_success: bool = False) -> bool:
    text = clean(text)
    if not text or MUTED.exists():
        return False
    if os.environ.get("CLAUDE_VOICE_DRY_RUN") == "1":
        print(text)
        return finish_playback(True, brief_id, mark_on_success)

    with playback_lock():
        if MUTED.exists():
            return False
        if brief_id is not None and pending_brief_body(brief_id) is None:
            return False
        system = platform.system()
        if system == "Darwin":
            # Default: the system voice, with no -v. Siri voices (the natural
            # ones) cannot be selected with -v; they only speak when they are
            # the system voice in Settings > Accessibility > Spoken Content
            # and `say` runs without -v. Set CLAUDE_VOICE_NAME=Luciana (or any
            # non-Siri voice from `say -v '?'`) to force a specific voice.
            # Rate is words per minute.
            voice = os.environ.get("CLAUDE_VOICE_NAME", "").strip()
            cmd = ["say", "-r", os.environ.get("CLAUDE_VOICE_RATE", "190")]
            if voice and voice.lower() != "system":
                cmd[1:1] = ["-v", voice]
            primary_returncode = run_active_process(cmd, text)
            if primary_returncode != 0 and primary_returncode != -signal.SIGTERM:
                success = run_active_process(["say"], text) == 0
            else:
                success = primary_returncode == 0
            return finish_playback(success, brief_id, mark_on_success)
        if system == "Windows":
            # Text travels via stdin, never interpolated into the script.
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Rate = 1; $s.Speak([Console]::In.ReadToEnd())"
            )
            success = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                input=text, text=True,
            ).returncode == 0
            return finish_playback(success, brief_id, mark_on_success)
        # Linux: prefer a local neural voice if Piper is set up.
        piper_model = os.environ.get("CLAUDE_VOICE_PIPER_MODEL")
        if piper_model and shutil.which("piper") and shutil.which("aplay"):
            piper = subprocess.Popen(
                ["piper", "--model", piper_model, "--output-raw"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            )
            result = subprocess.run(
                ["aplay", "-r", "22050", "-f", "S16_LE", "-t", "raw", "-"],
                stdin=piper.stdout,
            )
            piper.communicate(text)
            return finish_playback(result.returncode == 0, brief_id, mark_on_success)
        if shutil.which("espeak-ng"):
            success = subprocess.run(["espeak-ng", "-v", "en" if EN else "pt-br", "-s", "165"], input=text, text=True).returncode == 0
            return finish_playback(success, brief_id, mark_on_success)
        if shutil.which("spd-say"):
            success = subprocess.run(["spd-say", "-l", "en" if EN else "pt-BR", text]).returncode == 0
            return finish_playback(success, brief_id, mark_on_success)
        print("No local TTS found (piper, espeak-ng or spd-say).", file=sys.stderr)
        return False


def speak_detached(text: str, brief_id: Optional[int] = None) -> bool:
    """Start a worker; the worker marks a brief heard after successful speech."""
    if os.environ.get("CLAUDE_VOICE_DRY_RUN") == "1" or MUTED.exists():
        return speak(text)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    kwargs = {}
    if platform.system() != "Windows":
        kwargs["start_new_session"] = True
    command = [sys.executable, str(Path(__file__).resolve()), "--speak", text]
    if brief_id is not None:
        command.extend(["--brief-id", str(brief_id)])
    try:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, **kwargs,
        )
    except OSError:
        return False
    return True


def deliver(cwd: str, text: str, kind: str = "brief") -> None:
    """Store every event locally, then speak only for projects set to speak."""
    try:
        brief_id, mode, _ = record("claude", cwd, text, kind)
    except (OSError, ValueError):
        speak_detached(text)
        return
    # The macOS inbox app owns native playback for projects in Speak mode.
    # Keeping hooks to storage only makes Pause, Resume, and Stop reliable.


def hook() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    if payload.get("stop_hook_active"):
        return 0  # avoid loops
    event = payload.get("hook_event_name", "")
    if event == "Notification":
        if not project_is_enabled(payload.get("cwd", ""), "CLAUDE.md"):
            return 0
        # Never speak Claude Code's raw (English) notification text.
        # The idle reminder fires ~60s after a reply you have not typed
        # after. It is silent by default; set CLAUDE_VOICE_IDLE=1 if you
        # want to be called back by name.
        kind = payload.get("notification_type", "")
        notification_text = (payload.get("message") or "").strip()
        if kind == "idle_prompt" or notification_text == "Claude is waiting for your input":
            if os.environ.get("CLAUDE_VOICE_IDLE") == "1":
                name = user_name()
                prefix = f"{name}, " if name else ""
                deliver(payload.get("cwd", ""), message(LOCALE, "idle", name=prefix), "notification")
            return 0
        spoken = {
            "permission_prompt": message(LOCALE, "permission"),
            "elicitation_dialog": message(LOCALE, "answer"),
            "elicitation_url_dialog": message(LOCALE, "answer"),
            "agent_needs_input": message(LOCALE, "answer"),
        }.get(kind)
        if kind == "auth_success":
            return 0
        deliver(payload.get("cwd", ""), spoken or message(LOCALE, "attention"), "notification")
    else:  # Stop and anything else carrying the final message
        if not project_is_enabled(payload.get("cwd", ""), "CLAUDE.md"):
            return 0
        brief = extract_brief(payload.get("last_assistant_message", ""))
        if brief:
            deliver(payload.get("cwd", ""), brief)
    return 0


def optional_brief_id(argv) -> Optional[int]:
    if "--brief-id" not in argv:
        return None
    index = argv.index("--brief-id") + 1
    try:
        return int(argv[index])
    except (IndexError, ValueError):
        return None


def main(argv) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if "--hook" in argv:
        return hook()
    if "--mute" in argv:
        MUTED.touch()
        print(message(LOCALE, "voice_off"))
    elif "--unmute" in argv:
        MUTED.unlink(missing_ok=True)
        print(message(LOCALE, "voice_on"))
    elif "--repeat" in argv:
        if LAST_BRIEF.exists():
            speak(LAST_BRIEF.read_text(encoding="utf-8"))
    elif "--speak" in argv:
        idx = argv.index("--speak")
        text = argv[idx + 1] if idx + 1 < len(argv) else ""
        brief_id = optional_brief_id(argv)
        if speak(text, brief_id=brief_id, mark_on_success=brief_id is not None):
            LAST_BRIEF.write_text(text, encoding="utf-8")
    elif "--test" in argv:
        idx = argv.index("--test")
        speak(argv[idx + 1] if idx + 1 < len(argv) else message(LOCALE, "test"))
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
