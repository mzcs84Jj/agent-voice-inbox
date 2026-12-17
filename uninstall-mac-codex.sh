#!/bin/bash
# Remove somente a integração Agent Voice Inbox do Codex.
set -euo pipefail

cd "$(dirname "$0")"
python3 codex/uninstall.py
rm -f "$HOME/.codex/hooks/speak-brief.py"
echo "Script de voz removido. O histórico em ~/.codex/voice-brief/ foi preservado."
