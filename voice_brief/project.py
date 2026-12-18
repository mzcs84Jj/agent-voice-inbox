"""Manage the small, provider-specific voice-brief block in a project."""

import argparse
import os
from pathlib import Path
from typing import Optional, Sequence

from voice_brief.inbox import ensure_project, remove_project


START = "<!-- agent-voice-inbox:start -->"
END = "<!-- agent-voice-inbox:end -->"
ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "claude": ("CLAUDE.md", "claude-brief.md"),
    "codex": ("AGENTS.md", "codex-brief.md"),
}


def locale_name(value: str) -> str:
    return "Portuguese (Brazil)" if value.lower().startswith("pt") else "English"


def example_brief(language: str) -> str:
    if language.lower().startswith("pt"):
        return "O endpoint permite o cadastro e nenhuma alteração foi feita. Não há risco relevante."
    return "The endpoint allows registration and no code was changed. There is no relevant risk."


def section(agent: str, language: str) -> str:
    _, template_name = TARGETS[agent]
    template = (ROOT / "templates" / template_name).read_text(encoding="utf-8")
    return f"{START}\n{template.format(language=locale_name(language), example=example_brief(language)).strip()}\n{END}\n"


def replace_section(existing: str, replacement: str) -> str:
    if START in existing and END in existing:
        before, remainder = existing.split(START, 1)
        _, after = remainder.split(END, 1)
        return before.rstrip() + "\n\n" + replacement + after.lstrip()
    prefix = existing.rstrip()
    return (prefix + "\n\n" if prefix else "") + replacement


def remove_section(existing: str) -> str:
    if START not in existing or END not in existing:
        return existing
    before, remainder = existing.split(START, 1)
    _, after = remainder.split(END, 1)
    result = before.rstrip() + ("\n\n" if before.rstrip() and after.lstrip() else "") + after.lstrip()
    return result.rstrip() + ("\n" if result.strip() else "")


def target_path(project: Path, agent: str) -> Path:
    return project / TARGETS[agent][0]


def enable(project: Path, agent: str, language: str) -> None:
    path = target_path(project, agent)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(replace_section(existing, section(agent, language)), encoding="utf-8")
    ensure_project(str(project))
    print(f"Enabled voice briefs for {agent} in {path}.")


def disable(project: Path, agent: str) -> None:
    path = target_path(project, agent)
    if not path.exists():
        print(f"No {path.name} found; nothing to disable for {agent}.")
        return
    existing = path.read_text(encoding="utf-8")
    updated = remove_section(existing)
    if updated == existing:
        print(f"No Agent Voice Inbox block found in {path}.")
        return
    if updated:
        path.write_text(updated, encoding="utf-8")
    else:
        path.unlink()
    if not any(
        target_path(project, candidate).exists()
        and START in target_path(project, candidate).read_text(encoding="utf-8")
        and END in target_path(project, candidate).read_text(encoding="utf-8")
        for candidate in TARGETS
    ):
        remove_project(str(project))
    print(f"Disabled voice briefs for {agent} in {path}.")


def status(project: Path, agent: str) -> None:
    path = target_path(project, agent)
    enabled = path.exists() and START in path.read_text(encoding="utf-8") and END in path.read_text(encoding="utf-8")
    print(f"{agent}: {'enabled' if enabled else 'disabled'} ({path})")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Enable or disable Agent Voice Inbox for one project.")
    parser.add_argument("action", choices=("enable", "disable", "status"))
    parser.add_argument("--agent", required=True, choices=(*TARGETS, "all"))
    parser.add_argument("--path", default=".", help="Project root (default: current directory)")
    parser.add_argument(
        "--language",
        default=os.environ.get("VOICE_BRIEF_LOCALE", "pt-BR"),
        help="Brief language for enable (default: VOICE_BRIEF_LOCALE or pt-BR)",
    )
    args = parser.parse_args(argv)
    project = Path(args.path).expanduser().resolve()
    if not project.is_dir():
        parser.error(f"project directory does not exist: {project}")
    agents = tuple(TARGETS) if args.agent == "all" else (args.agent,)
    for agent in agents:
        if args.action == "enable":
            enable(project, agent, args.language)
        elif args.action == "disable":
            disable(project, agent)
        else:
            status(project, agent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
