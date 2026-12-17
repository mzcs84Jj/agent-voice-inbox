#!/usr/bin/env python3
"""Remove only Agent Voice Inbox entries from the user's Codex configuration."""

import json
import os
import shutil
import time
from pathlib import Path

ROOT = Path(os.environ.get("HOME", str(Path.home()))) / ".codex"
HOOKS_PATH = ROOT / "hooks.json"
SCRIPT_PATH = ROOT / "hooks" / "agent-voice-inbox-speak-brief.py"
COMMAND = "python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --hook"
MANAGED_MARKER = "# agent-voice-inbox-managed"


def backup(path: Path) -> None:
    target = path.with_suffix(f"{path.suffix}.bak-{int(time.time())}")
    shutil.copy2(path, target)
    print(f"Backed up: {target}")


def remove_hooks() -> None:
    if not HOOKS_PATH.exists():
        return
    config = json.loads(HOOKS_PATH.read_text(encoding="utf-8") or "{}")
    changed = False
    hooks = config.get("hooks", {})
    for event in ("Stop", "PermissionRequest"):
        groups = hooks.get(event, [])
        filtered = []
        for group in groups:
            kept = [hook for hook in group.get("hooks", []) if hook.get("command") != COMMAND]
            if len(kept) != len(group.get("hooks", [])):
                changed = True
            if kept:
                group = {**group, "hooks": kept}
                filtered.append(group)
        if filtered:
            hooks[event] = filtered
        elif event in hooks:
            hooks.pop(event)
    if changed:
        backup(HOOKS_PATH)
        HOOKS_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def remove_managed_script() -> None:
    if not SCRIPT_PATH.exists():
        return
    contents = SCRIPT_PATH.read_text(encoding="utf-8", errors="replace")
    if MANAGED_MARKER not in contents:
        print(f"Preserved unrelated hook: {SCRIPT_PATH}")
        return
    SCRIPT_PATH.unlink()
    print(f"Removed Agent Voice Inbox hook: {SCRIPT_PATH}")


if __name__ == "__main__":
    remove_hooks()
    remove_managed_script()
    print("Removed Agent Voice Inbox integration from Codex.")
