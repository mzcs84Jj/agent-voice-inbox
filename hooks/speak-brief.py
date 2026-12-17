#!/usr/bin/env python3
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
import shutil
import subprocess
import sys
from pathlib import Path

STATE_DIR = Path.home() / ".claude" / "voice-brief"
LAST_BRIEF = STATE_DIR / "last-brief.txt"
MUTED = STATE_DIR / "muted"
MAX_CHARS = 1200
LANG = os.environ.get("CLAUDE_VOICE_LANG", "pt").strip().lower()
EN = LANG.startswith("en")

BRIEF_RE = re.compile(
    r"<!--\s*AUDIO_BRIEF\s*-->(.*?)<!--\s*/AUDIO_BRIEF\s*-->", re.DOTALL
)
NO_AUDIO_RE = re.compile(r"<!--\s*NO_AUDIO\s*-->")
# A round of numbered questions (Q1, Q2, Q3 ...), as interview skills
# like /grill-me produce. Those replies are read, not heard.
QUESTION_ROUND_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\*\*)?Q(\d+)\b[^\n]*[?:]", re.MULTILINE
)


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


def clean(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)      # code blocks
    text = re.sub(r"`[^`]*`", " ", text)                          # inline code
    text = re.sub(r"https?://\S+", " ", text)                     # urls
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)          # md links
    text = re.sub(r"[#*_>|-]+", " ", text)                        # md symbols
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_CHARS]


def extract_brief(message: str) -> str:
    """The AUDIO_BRIEF block is the only thing that triggers speech.

    No block, no voice. That is what keeps interview rounds (Q1, Q2, Q3
    from skills like /grill-me), plain replies under the default style,
    and anything ending in <!-- NO_AUDIO --> silent. Set
    CLAUDE_VOICE_FALLBACK=1 to restore the old behaviour of speaking the
    first two sentences when no block is present.
    """
    message = message or ""
    if NO_AUDIO_RE.search(message):
        return ""
    if len(set(QUESTION_ROUND_RE.findall(message))) >= 2:
        return ""
    match = BRIEF_RE.search(message)
    if match:
        return clean(match.group(1))
    if os.environ.get("CLAUDE_VOICE_FALLBACK") == "1":
        plain = clean(message)
        sentences = re.split(r"(?<=[.!?])\s+", plain)
        return " ".join(sentences[:2]).strip()
    return ""


def speak(text: str) -> None:
    text = clean(text)
    if not text or MUTED.exists():
        return
    if os.environ.get("CLAUDE_VOICE_DRY_RUN") == "1":
        print(text)
        return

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
        if subprocess.run(cmd, input=text, text=True).returncode != 0:
            subprocess.run(["say"], input=text, text=True)
    elif system == "Windows":
        # Text travels via stdin, never interpolated into the script.
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = 1; $s.Speak([Console]::In.ReadToEnd())"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            input=text, text=True,
        )
    else:  # Linux: prefer a local neural voice if Piper is set up
        piper_model = os.environ.get("CLAUDE_VOICE_PIPER_MODEL")
        if piper_model and shutil.which("piper") and shutil.which("aplay"):
            piper = subprocess.Popen(
                ["piper", "--model", piper_model, "--output-raw"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            )
            subprocess.run(
                ["aplay", "-r", "22050", "-f", "S16_LE", "-t", "raw", "-"],
                stdin=piper.stdout,
            )
            piper.communicate(text)
        elif shutil.which("espeak-ng"):
            subprocess.run(["espeak-ng", "-v", "en" if EN else "pt-br", "-s", "165"], input=text, text=True)
        elif shutil.which("spd-say"):
            subprocess.run(["spd-say", "-l", "en" if EN else "pt-BR", text])
        else:
            print("No local TTS found (piper, espeak-ng or spd-say).", file=sys.stderr)


def speak_detached(text: str) -> None:
    """Return immediately so the hook never blocks Claude Code."""
    if os.environ.get("CLAUDE_VOICE_DRY_RUN") == "1" or MUTED.exists():
        speak(text)
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    LAST_BRIEF.write_text(text, encoding="utf-8")
    kwargs = {}
    if platform.system() != "Windows":
        kwargs["start_new_session"] = True
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--repeat"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, **kwargs,
    )


def hook() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    if payload.get("stop_hook_active"):
        return 0  # avoid loops
    event = payload.get("hook_event_name", "")
    if event == "Notification":
        # Never speak Claude Code's raw (English) notification text.
        # The idle reminder fires ~60s after a reply you have not typed
        # after. It is silent by default; set CLAUDE_VOICE_IDLE=1 if you
        # want to be called back by name.
        kind = payload.get("notification_type", "")
        message = (payload.get("message") or "").strip()
        if kind == "idle_prompt" or message == "Claude is waiting for your input":
            if os.environ.get("CLAUDE_VOICE_IDLE") == "1":
                name = user_name()
                if EN:
                    speak_detached(f"{name + ', ' if name else ''}Claude is waiting for you.")
                else:
                    prefix = f"{name}, o" if name else "O"
                    speak_detached(f"{prefix} Claude está esperando você.")
            return 0
        spoken = ({
            "permission_prompt": "Claude needs your approval.",
            "elicitation_dialog": "Claude needs your answer.",
            "elicitation_url_dialog": "Claude needs your answer.",
            "agent_needs_input": "Claude needs your answer.",
        } if EN else {
            "permission_prompt": "O Claude precisa da sua aprovação.",
            "elicitation_dialog": "O Claude precisa da sua resposta.",
            "elicitation_url_dialog": "O Claude precisa da sua resposta.",
            "agent_needs_input": "O Claude precisa da sua resposta.",
        }).get(kind)
        if kind == "auth_success":
            return 0
        speak_detached(spoken or ("Claude needs your attention." if EN else "O Claude precisa da sua atenção."))
    else:  # Stop and anything else carrying the final message
        brief = extract_brief(payload.get("last_assistant_message", ""))
        if brief:
            speak_detached(brief)
    return 0


def main(argv) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if "--hook" in argv:
        return hook()
    if "--mute" in argv:
        MUTED.touch()
        print("Voice off." if EN else "Voz desligada.")
    elif "--unmute" in argv:
        MUTED.unlink(missing_ok=True)
        print("Voice on." if EN else "Voz ligada.")
    elif "--repeat" in argv:
        if LAST_BRIEF.exists():
            speak(LAST_BRIEF.read_text(encoding="utf-8"))
    elif "--test" in argv:
        idx = argv.index("--test")
        speak(argv[idx + 1] if idx + 1 < len(argv) else "Voice test working." if EN else "Teste de voz funcionando.")
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
