"""Provider-neutral AUDIO_BRIEF parsing and text cleanup."""

import re

MAX_CHARS = 1200
BRIEF_RE = re.compile(
    r"(?:<!--\s*AUDIO_BRIEF\s*-->|\[\[AUDIO_BRIEF\]\])"
    r"(.*?)"
    r"(?:<!--\s*/AUDIO_BRIEF\s*-->|\[\[/AUDIO_BRIEF\]\])",
    re.DOTALL,
)
NO_AUDIO_RE = re.compile(r"(?:<!--\s*NO_AUDIO\s*-->|\[\[NO_AUDIO\]\])")
QUESTION_ROUND_RE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?Q(\d+)\b[^\n]*[?:]", re.MULTILINE)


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


def extract_audio_brief(message: str) -> str:
    message = message or ""
    if suppresses_audio(message):
        return ""
    match = BRIEF_RE.search(message)
    return clean(match.group(1)) if match else ""
