#!/usr/bin/env python3
"""Merge Agent Voice Inbox hooks into the user's Codex configuration."""

import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("HOME", str(Path.home()))) / ".codex"
HOOKS_PATH = ROOT / "hooks.json"
INSTRUCTIONS_PATH = ROOT / "AGENTS.md"
COMMAND = "python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --hook"
LEGACY_COMMAND = "python3 ~/.codex/hooks/speak-brief.py --hook"
START = "<!-- agent-voice-inbox:start -->"
END = "<!-- agent-voice-inbox:end -->"


def backup(path: Path) -> None:
    target = path.with_suffix(f"{path.suffix}.bak-{int(time.time())}")
    shutil.copy2(path, target)
    print(f"Backed up: {target}")


def remove_command(hooks: dict, command: str) -> bool:
    changed = False
    for event in ("Stop", "PermissionRequest"):
        groups = hooks.get(event, [])
        filtered = []
        for group in groups:
            kept = [hook for hook in group.get("hooks", []) if hook.get("command") != command]
            changed = changed or len(kept) != len(group.get("hooks", []))
            if kept:
                filtered.append({**group, "hooks": kept})
        if filtered:
            hooks[event] = filtered
        elif event in hooks:
            hooks.pop(event)
    return changed


def install_hooks(migrate_legacy: bool = False) -> None:
    if HOOKS_PATH.exists():
        backup(HOOKS_PATH)
        config = json.loads(HOOKS_PATH.read_text(encoding="utf-8") or "{}")
    else:
        config = {}
    hooks = config.setdefault("hooks", {})
    legacy_present = any(
        hook.get("command") == LEGACY_COMMAND
        for groups in hooks.values()
        for group in groups
        for hook in group.get("hooks", [])
    )
    if legacy_present and not migrate_legacy:
        raise RuntimeError(
            "Found a legacy configuration at ~/.codex/hooks/speak-brief.py. "
            "It was preserved; use --migrate-legacy only if that hook belongs to Agent Voice Inbox."
        )
    if migrate_legacy:
        remove_command(hooks, LEGACY_COMMAND)
    definitions = {
        "Stop": {"type": "command", "command": COMMAND, "timeout": 3},
        "PermissionRequest": {"type": "command", "command": COMMAND, "timeout": 3},
    }
    for event, definition in definitions.items():
        groups = hooks.setdefault(event, [])
        exists = False
        for group in groups:
            for hook in group.get("hooks", []):
                if hook.get("command") == COMMAND:
                    hook.clear()
                    hook.update(definition)
                    exists = True
        if not exists:
            groups.append({"hooks": [definition]})
    HOOKS_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def remove_legacy_global_instructions() -> None:
    """Migrate old releases that added this project's block to global AGENTS.md."""
    if not INSTRUCTIONS_PATH.exists():
        return
    existing = INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    if START not in existing or END not in existing:
        return
    before, remainder = existing.split(START, 1)
    _, after = remainder.split(END, 1)
    updated = before.rstrip() + ("\n\n" if before.rstrip() and after.lstrip() else "") + after.lstrip()
    backup(INSTRUCTIONS_PATH)
    if updated.strip():
        INSTRUCTIONS_PATH.write_text(updated.rstrip() + "\n", encoding="utf-8")
    else:
        INSTRUCTIONS_PATH.unlink()
    print("Removed the legacy global Agent Voice Inbox block from AGENTS.md.")


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    install_hooks(migrate_legacy="--migrate-legacy" in sys.argv)
    remove_legacy_global_instructions()
    print("Configured Stop and PermissionRequest hooks.")
