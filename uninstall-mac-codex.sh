#!/bin/bash
# Remove somente a integração Agent Voice Inbox do Codex.
set -euo pipefail

cd "$(dirname "$0")"
python3 codex/uninstall.py
