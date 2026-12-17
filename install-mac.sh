#!/bin/bash
# Install the Agent Voice Inbox runtime and hook for Claude Code on this Mac.
# It preserves existing hooks and installs no project instructions.
set -euo pipefail

if [ "$(uname)" != "Darwin" ] && [ "${CLAUDE_VOICE_ALLOW_NON_MAC:-}" != "1" ]; then
  echo "This installer is for macOS. See README.md for other systems."
  exit 1
fi

cd "$(dirname "$0")"

install_args=()
if [ "${1:-}" = "--migrate-legacy" ]; then
  install_args=("--migrate-legacy")
fi

mkdir -p "$HOME/.claude/hooks" "$HOME/.agent-voice-inbox"
cp -R voice_brief "$HOME/.agent-voice-inbox/"
cp -R templates "$HOME/.agent-voice-inbox/"
cp agent-voice-inbox.py "$HOME/.agent-voice-inbox/agent-voice-inbox.py"
chmod +x "$HOME/.agent-voice-inbox/agent-voice-inbox.py"
hook_script="$HOME/.claude/hooks/agent-voice-inbox-claude-speak-brief.py"
if [ -e "$hook_script" ] && ! grep -Fq "agent-voice-inbox-managed" "$hook_script"; then
  echo "Refusing to overwrite an unrelated hook: $hook_script"
  exit 1
fi
cp hooks/speak-brief.py "$hook_script"
chmod +x "$hook_script"

python3 - "${install_args[@]:-}" <<'PY'
import json
import shutil
import time
from pathlib import Path

settings_path = Path.home() / ".claude" / "settings.json"
settings = {}
if settings_path.exists():
    backup = settings_path.with_suffix(f".json.bak-{int(time.time())}")
    shutil.copy(settings_path, backup)
    print(f"Backed up current settings to: {backup}")
    settings = json.loads(settings_path.read_text(encoding="utf-8") or "{}")

import sys

command = "python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --hook"
legacy_command = "python3 ~/.claude/hooks/speak-brief.py --hook"
hooks = settings.setdefault("hooks", {})
legacy_present = any(
    hook.get("command") == legacy_command
    for groups in hooks.values()
    for group in groups
    for hook in group.get("hooks", [])
)
if legacy_present and "--migrate-legacy" not in sys.argv:
    raise SystemExit(
        "Found a legacy Claude hook configuration. It was preserved to avoid duplicate audio; rerun with --migrate-legacy only if that hook belongs to Agent Voice Inbox."
    )
if legacy_present:
    for event, groups in list(hooks.items()):
        filtered_groups = []
        for group in groups:
            kept = [hook for hook in group.get("hooks", []) if hook.get("command") != legacy_command]
            if kept:
                filtered_groups.append({**group, "hooks": kept})
        if filtered_groups:
            hooks[event] = filtered_groups
        else:
            hooks.pop(event)
for event in ("Stop", "Notification"):
    groups = hooks.setdefault(event, [])
    already = any(
        h.get("command") == command
        for group in groups
        for h in group.get("hooks", [])
    )
    if not already:
        groups.append({"matcher": "", "hooks": [{"type": "command", "command": command}]})

settings_path.write_text(
    json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
print("Configured Stop and Notification hooks.")
PY

if [ "${CLAUDE_VOICE_LANG:-}" = "en" ]; then
  echo "Testing the voice (you should hear a sentence)..."
  python3 "$hook_script" --test \
    "Hello. The Claude Code voice brief is working."
else
  echo "Testing the voice (you should hear a sentence)..."
  python3 "$hook_script" --test \
    "Olá. O resumo falado do Claude Code está funcionando."
fi

cat <<'EOF'

Runtime installed. From a Claude project root, enable voice briefs with:

  python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent claude

Add --language en for an English brief. The command adds only a marked block
to the project's CLAUDE.md and preserves existing instructions. New sessions
generate briefs automatically; /output-style is not required.

To remove voice briefs from a project:

  python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent claude

Useful controls:
  python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --repeat
  python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --mute
  python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --unmute

The system voice is used by default. For a natural Siri voice, select one in
System Settings -> Accessibility -> Spoken Content -> System Voice. Siri voices
work only as the system voice, so the script intentionally calls `say` without -v.
EOF
