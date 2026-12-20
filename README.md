# Agent Voice Inbox

Agent Voice Inbox gives Claude Code and Codex a short, local spoken summary at
the end of every final response. It adds a macOS inbox for reviewing those
briefs when it suits you. Install it once on a Mac, then enable it only in the
repositories where you want it.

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

## Requirements

- macOS 14 or later for the inbox app.
- Python 3.
- Xcode Command Line Tools for the app (`xcode-select --install` when needed).

## Install on macOS

```bash
git clone https://github.com/mzcs84Jj/agent-voice-inbox.git
cd agent-voice-inbox

# Install Claude Code and Codex support as needed.
bash install-mac.sh
bash install-mac-codex.sh

# Build, install, and open the menu-bar inbox app.
bash install-mac-app.sh
```

The installers preserve existing hook configurations and create backups before
editing them. The Codex installer never writes to global `AGENTS.md`; project
instructions are always opt-in.

For Codex, trust the two hooks once in the Codex CLI: run `codex`, then
`/hooks`. That command is not available in the app or IDE chat.

Run the same three installer commands again after pulling a later version.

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

Open a new Claude Code or Codex session after enabling a project, so it loads
the new instructions.

You can do this from the macOS app too: open **Projects**, choose **Enable
project**, select the folder, then select Claude, Codex, or both and the brief
language. The app adds only its own marked block to the selected `CLAUDE.md`
and/or `AGENTS.md`.

Check or remove activation:

```bash
python3 ~/.agent-voice-inbox/agent-voice-inbox.py status --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent claude
python3 ~/.agent-voice-inbox/agent-voice-inbox.py disable --agent codex
```

You can also remove the marked section manually. The block is deliberately
small so teams can adapt its language, length, and wording to their workflow.

## Language and voice

Use `--language pt-BR` or `--language en` while enabling a project to choose the
brief language. `VOICE_BRIEF_LOCALE` controls the language of system notices.
`VOICE_BRIEF_RATE` controls Codex speaking speed (default: `190`).

## Natural macOS voice

The inbox app renders audio with `say` without a voice name, so it uses the
macOS system voice. Choose a natural Siri voice in **System Settings → Accessibility
→ Spoken Content → System Voice**. Siri voices are available to `say` through
the system voice, rather than as an explicit `-v` selection.

## Inbox workflow

Every brief is recorded locally. New projects default to **Inbox**, which saves
without immediate playback. In **Projects**, choose **Speak** for a project
when you want playback as soon as the brief arrives. Speak mode is handled by
the menu-bar app, so keep it running when you want automatic playback.

The app separates unread briefs in **Inbox** from played briefs in **History**.
Use **Play** to listen and move an item to History, **Show more** to expand a
long brief, and **Discard** to delete it. History keeps the most recent 30 days
and up to 100 briefs per project. The unread indicator updates from a local
filesystem notification when the inbox changes; it does not poll the database
on a timer.

The macOS app is the single playback owner for Claude, Codex, and manual Play.
It renders a temporary local audio file using the configured macOS system voice,
then uses the native player for playback controls. The file is deleted when
playback ends. A brief moves to History only when its own playback succeeds.

While audio is playing, the app shows **Pause**, **Resume**, and **Stop**.
Stop ends the current audio without marking its brief heard, so it remains in
Inbox. It does not discard other briefs.

Existing Claude and Codex mute flags are still honored by the app. A muted
provider does not start automatic or manual playback until it is unmuted with
that provider's existing `--unmute` command.

## Inbox app (macOS)

The app runs from the menu bar and is installed at
`~/Applications/AgentVoiceInbox.app`. Its local database is
`~/.agent-voice-inbox/inbox.sqlite3`; no brief text or audio is sent by this
project to an external service.

Use **Open window** from the menu-bar app to keep a resizable inbox window on a
screen. macOS remembers its last size and position; closing it keeps the
menu-bar app running.

Use **Projects** to add an enabled repository and manage delivery for
individual projects. Right-click the menu-bar icon for shortcuts, including
**Open Inbox Window**, **Manage Projects**, and **Send All Projects to Inbox**.

`Send All Projects to Inbox` stops immediate playback everywhere while keeping
incoming briefs available in the Inbox.

## Limitations

- macOS is the polished installation path. Claude's runtime still includes
  less-tested local TTS fallbacks for Windows and Linux.
- A brief is only as accurate as the agent that produces it. Review diffs and
  tests before committing.

## License

MIT.
