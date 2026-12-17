#!/bin/bash
# Instala o voice brief para Codex no macOS, preservando hooks e instruções existentes.
set -euo pipefail

if [ "$(uname)" != "Darwin" ]; then
  echo "Este instalador é para macOS."
  exit 1
fi

cd "$(dirname "$0")"
mkdir -p "$HOME/.codex/hooks"
cp codex/speak-brief.py "$HOME/.codex/hooks/speak-brief.py"
chmod +x "$HOME/.codex/hooks/speak-brief.py"
python3 codex/install.py
python3 "$HOME/.codex/hooks/speak-brief.py" --test "Olá. O resumo falado do Codex está funcionando."

cat <<'EOF'

Pronto. Abra uma nova sessão do Codex e rode /hooks para revisar e confiar nos
dois hooks locais. Depois, cada resposta substantiva pode gerar um brief falado.

Controles:
  python3 ~/.codex/hooks/speak-brief.py --mute
  python3 ~/.codex/hooks/speak-brief.py --unmute
  python3 ~/.codex/hooks/speak-brief.py --repeat
EOF
