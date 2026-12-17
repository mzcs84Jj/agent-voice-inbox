"""Provider-neutral AUDIO_BRIEF parsing and text cleanup."""

import re
from pathlib import Path

MAX_CHARS = 1200
BRIEF_RE = re.compile(
    r"(?:<!--\s*AUDIO_BRIEF\s*-->|\[\[AUDIO_BRIEF\]\])"
    r"(.*?)"
    r"(?:<!--\s*/AUDIO_BRIEF\s*-->|\[\[/AUDIO_BRIEF\]\])",
    re.DOTALL,
)
NO_AUDIO_RE = re.compile(r"(?:<!--\s*NO_AUDIO\s*-->|\[\[NO_AUDIO\]\])")
QUESTION_ROUND_RE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?Q(\d+)\b[^\n]*[?:]", re.MULTILINE)
ACTIVATION_START = "<!-- agent-voice-inbox:start -->"
ACTIVATION_END = "<!-- agent-voice-inbox:end -->"


def clean(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#*_>|-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


def suppresses_audio(message: str) -> bool:
    message = message or ""
    return bool(NO_AUDIO_RE.search(message) or len(set(QUESTION_ROUND_RE.findall(message))) >= 2)


def project_is_enabled(cwd: str, instruction_file: str) -> bool:
    """Return whether this event belongs to a project with an activation block.

    Hooks are global, but activation is intentionally local to a project. Search
    upward from the hook's working directory until the nearest Git root, so a
    nested repository cannot inherit activation from an outer repository.
    """
    if not cwd:
        return False
    try:
        current = Path(cwd).expanduser().resolve()
        home = Path.home().resolve()
    except OSError:
        return False
    if not current.is_dir():
        return False
    boundary = None
    probe = current
    while True:
        if (probe / ".git").exists():
            boundary = probe
            break
        if probe == home or probe.parent == probe:
            break
        probe = probe.parent
    while True:
        candidate = current / instruction_file
        try:
            contents = candidate.read_text(encoding="utf-8")
        except (FileNotFoundError, IsADirectoryError, OSError):
            contents = ""
        if ACTIVATION_START in contents and ACTIVATION_END in contents:
            return True
        if current == boundary or current == home or current.parent == current:
            return False
        current = current.parent


def extract_audio_brief(message: str) -> str:
    message = message or ""
    if suppresses_audio(message):
        return ""
    match = BRIEF_RE.search(message)
    return clean(match.group(1)) if match else ""
