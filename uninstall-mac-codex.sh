#!/bin/bash
# Remove only the Agent Voice Inbox integration from Codex.
set -euo pipefail

cd "$(dirname "$0")"
python3 codex/uninstall.py
