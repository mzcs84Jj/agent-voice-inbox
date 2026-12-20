#!/bin/bash
# Install Agent Voice Inbox for Codex on macOS, preserving existing hooks.
set -euo pipefail

if [ "$(uname)" != "Darwin" ]; then
  echo "This installer is for macOS."
  exit 1
fi

cd "$(dirname "$0")"
install_args=()
if [ "${1:-}" = "--migrate-legacy" ]; then
  install_args=("--migrate-legacy")
fi
mkdir -p "$HOME/.codex/hooks" "$HOME/.agent-voice-inbox"
cp -R voice_brief "$HOME/.agent-voice-inbox/"
cp -R templates "$HOME/.agent-voice-inbox/"
cp agent-voice-inbox.py "$HOME/.agent-voice-inbox/agent-voice-inbox.py"
chmod +x "$HOME/.agent-voice-inbox/agent-voice-inbox.py"
hook_script="$HOME/.codex/hooks/agent-voice-inbox-speak-brief.py"
if [ -e "$hook_script" ] && ! grep -Fq "agent-voice-inbox-managed" "$hook_script"; then
  echo "Refusing to overwrite an unrelated hook: $hook_script"
  exit 1
fi
cp codex/speak-brief.py "$hook_script"
chmod +x "$hook_script"
if [ "${#install_args[@]}" -gt 0 ]; then
  python3 codex/install.py "${install_args[@]}"
else
  python3 codex/install.py
fi
cat <<'EOF'

Runtime installed. To trust the hooks once, open Terminal and run `codex`.
In the Codex CLI, use `/hooks` to review and trust both local hooks. That
command is not available in the app or IDE chat.

From a Codex project root, enable voice briefs with:

  python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent codex

Add --language en for an English brief. The command adds only a marked block
to the project's AGENTS.md and preserves existing instructions. New sessions
generate briefs automatically.

To remove voice briefs from a project:

  python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent codex

Install the local inbox app with:

  bash install-mac-app.sh

Use the app to choose Inbox or Speak for each project, replay briefs, and
manage recent history.

The macOS app is the only playback owner. Open it before using Speak mode;
its Play control is also the supported way to test the configured system voice.
EOF
