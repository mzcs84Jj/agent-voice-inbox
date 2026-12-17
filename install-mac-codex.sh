#!/bin/bash
# Instala o voice brief para Codex no macOS, preservando hooks e instruções existentes.
set -euo pipefail

if [ "$(uname)" != "Darwin" ]; then
  echo "Este instalador é para macOS."
  exit 1
fi

cd "$(dirname "$0")"
install_args=()
if [ "${1:-}" = "--migrate-legacy" ]; then
  install_args=("--migrate-legacy")
fi
mkdir -p "$HOME/.codex/hooks"
hook_script="$HOME/.codex/hooks/agent-voice-inbox-speak-brief.py"
if [ -e "$hook_script" ] && ! grep -Fq "agent-voice-inbox-managed" "$hook_script"; then
  echo "Recusando sobrescrever um hook que não pertence ao Agent Voice Inbox: $hook_script"
  exit 1
fi
cp codex/speak-brief.py "$hook_script"
chmod +x "$hook_script"
python3 codex/install.py "${install_args[@]}"
python3 "$hook_script" --test "Olá. O resumo falado do Codex está funcionando."

cat <<'EOF'

Pronto. Para confiar os hooks uma única vez, abra o Terminal e rode `codex`.
No Codex CLI, use `/hooks` para revisar e confiar nos dois hooks locais. Esse
comando não existe no chat do app/IDE. Depois, abra uma nova sessão no cliente
que preferir; cada resposta substantiva pode gerar um brief falado.

Controles:
  python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --mute
  python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --unmute
  python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --repeat
EOF
