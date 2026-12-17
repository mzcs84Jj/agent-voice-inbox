#!/usr/bin/env python3
"""Merge Agent Voice Inbox into the user's Codex hooks and instructions."""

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


def backup(path: Path) -> None:
    target = path.with_suffix(f"{path.suffix}.bak-{int(time.time())}")
    shutil.copy2(path, target)
    print(f"Backup criado: {target}")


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
            "Encontrada uma configuração legada em ~/.codex/hooks/speak-brief.py. "
            "Ela foi preservada; execute o instalador com --migrate-legacy somente se esse hook for seu."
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


def install_instructions() -> None:
    start = "<!-- agent-voice-inbox:start -->"
    end = "<!-- agent-voice-inbox:end -->"
    brief = (Path(__file__).parent / "AGENTS.md").read_text(encoding="utf-8").strip()
    section = f"{start}\n{brief}\n{end}\n"
    existing = INSTRUCTIONS_PATH.read_text(encoding="utf-8") if INSTRUCTIONS_PATH.exists() else ""
    if start in existing and end in existing:
        before, remainder = existing.split(start, 1)
        _, after = remainder.split(end, 1)
        updated = before.rstrip() + "\n\n" + section + after.lstrip()
    else:
        if INSTRUCTIONS_PATH.exists():
            backup(INSTRUCTIONS_PATH)
        updated = (existing.rstrip() + "\n\n" if existing.strip() else "") + section
    INSTRUCTIONS_PATH.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    install_hooks(migrate_legacy="--migrate-legacy" in sys.argv)
    install_instructions()
    print("Hooks Stop e PermissionRequest configurados.")
    print("Instruções de AUDIO_BRIEF adicionadas ao AGENTS.md global.")
