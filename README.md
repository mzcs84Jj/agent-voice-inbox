# Agent Voice Inbox

Agent Voice Inbox gives Claude Code and Codex a short, local spoken summary at
the end of every final response. It is installed once on a Mac and enabled only
in the repositories where you want it.

The model writes a visible `[[AUDIO_BRIEF]]` block; a local hook extracts that
block and uses the macOS system voice. No audio service or response text is
sent anywhere by this project.

[Leia em português](README.pt-BR.md)

## Design

- **Machine installation** installs only the runtime, hooks, and local voice
  controls. It does not change any project instructions.
- **Project activation** adds one marked block to the project's `CLAUDE.md`
  (Claude Code) or `AGENTS.md` (Codex). Existing instructions remain intact.
- **Project removal** removes only that marked block. It never removes the
  project's own instructions.

This means a new session already knows to produce an audio brief in enabled
projects. There is no output-style command to remember.

## Install on macOS

```bash
git clone https://github.com/mzcs84Jj/agent-voice-inbox.git
cd agent-voice-inbox

# Install either integration, or both.
bash install-mac.sh
bash install-mac-codex.sh
```

The installers preserve existing hook configurations and create backups before
editing them. The Codex installer never writes to global `AGENTS.md`; project
instructions are always opt-in.

For Codex, trust the two hooks once in the Codex CLI: run `codex`, then
`/hooks`. That command is not available in the app or IDE chat.

## Enable a project

Run the appropriate command from the project root.

```bash
# Claude Code, Portuguese (Brazil) is the default.
python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent claude

# Codex, in English.
python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent codex --language en

# Enable both agents in the same project.
python3 ~/.agent-voice-inbox/agent-voice-inbox.py enable --agent all
```

The command is idempotent: running it again updates its own marked block. It
does not make a Git commit or stage files, so review the resulting project file
and commit it only when that is appropriate for the repository.

Check or remove activation:

```bash
python3 ~/.agent-voice-inbox/agent-voice-inbox.py status --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent codex
```

You can also remove the marked section manually. The block is deliberately
small so teams can adapt its language, length, and wording to their workflow.

## Voice controls

Claude Code:

```bash
python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --mute
python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --unmute
python3 ~/.claude/hooks/agent-voice-inbox-claude-speak-brief.py --repeat
```

Codex:

```bash
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --mute
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --unmute
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --repeat
```

Set `VOICE_BRIEF_LOCALE=pt-BR` or `VOICE_BRIEF_LOCALE=en` for system messages.
`VOICE_BRIEF_RATE` controls Codex speaking speed (default: `190`). Claude also
accepts its previous `CLAUDE_VOICE_*` variables for voice, rate, idle
notifications, and fallback behaviour.

## Natural macOS voice

The hooks call `say` without a voice name by default so they use the macOS
system voice. Choose a natural Siri voice in **System Settings → Accessibility
→ Spoken Content → System Voice**. Siri voices are available to `say` through
the system voice, rather than as an explicit `-v` selection.

## Current scope

The runtime speaks a brief immediately. A future local menu-bar application can
reuse the same project activation model while adding an inbox, per-project
mute, queued playback, notifications, and discard controls.

## Limitations

- macOS is the polished installation path. Claude's runtime still includes
  less-tested local TTS fallbacks for Windows and Linux.
- A brief is only as accurate as the agent that produces it. Review diffs and
  tests before committing.

## License

MIT.
