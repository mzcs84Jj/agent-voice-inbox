# Claude Code Voice Brief

Stop reading every long agent response. Hear the part that matters.

Claude Code Voice Brief makes Claude Code end each substantive reply with a
short spoken summary — **result, main change, risk, and what it needs from
you** — and reads only that summary aloud, locally, on your Mac.

Pair it with dictation (hold `fn` with the Muse Mac app, or macOS Dictation)
and the loop becomes conversational: you speak the prompt, Claude works,
you hear the brief. When it needs your approval or an answer, it says so
out loud — and stays quiet otherwise.

[Leia em português](README.pt-BR.md)

## Why

Coding agents produce a lot of text: plans, logs, diffs, explanations of
explanations. Reading all of it, all day, is exhausting — and most of it
doesn't need your eyes. It needs a decision.

So this setup splits the channels:

- **Audio** for status, plans, risks, and decisions.
- **Eyes** for the final diff, tests, and anything security-sensitive,
  right before commit or PR.

## How it works

1. An **output style** (`Voice` in English, `Voz` in Portuguese) tells Claude to answer
   concisely and finish every substantive reply with an `AUDIO_BRIEF`
   block of at most 90 words, written to be heard.
2. A **`Stop` hook** runs a local script when Claude finishes responding.
   It extracts only the brief and speaks it with the macOS system voice.
   The brief is the only thing that triggers speech: no brief, no voice.
   Interview rounds (Q1, Q2, Q3 ... from skills like /grill-me) end with
   `<!-- NO_AUDIO -->` instead, so they stay silent and are read, not
   heard. (Set `CLAUDE_VOICE_FALLBACK=1` if you prefer the old behaviour
   of speaking the first two sentences when no brief is present.)
3. A **`Notification` hook** speaks when Claude needs your approval or
answer. The ~60s idle nudge ("Ana, Claude is waiting for you") is off
by default; set `CLAUDE_VOICE_IDLE=1` to enable it.

Nothing leaves your machine beyond what Claude Code already sends. Speech
is the local macOS voice; the script makes no network calls and stores
only the last brief text and a mute flag under `~/.claude/voice-brief/`.

## Install (macOS)

```bash
git clone https://github.com/mzcs84Jj/agent-voice-inbox.git
cd agent-voice-inbox
bash install-mac.sh
```

The installer copies the output style and hook script to `~/.claude/`,
merges the hooks into your existing `~/.claude/settings.json` (with a
backup, preserving your other hooks), and tests the voice.

Then, in a new Claude Code session:

```
/output-style Voice
```

For spoken notifications in English too, add
`export CLAUDE_VOICE_LANG=en` to your shell profile (Portuguese is the
default; use `/output-style Voz` for the Portuguese brief).

### Pick a natural voice

The script calls `say` **without** `-v`, on purpose: Siri voices — the
natural-sounding ones — cannot be selected with `-v`; they only speak
when they are the system voice. Set one in
**System Settings → Accessibility → Spoken Content → System Voice**
(e.g. a Portuguese Siri voice), and the briefs will use it.

To force a specific non-Siri voice instead, set
`CLAUDE_VOICE_NAME=Luciana` (any name from `say -v '?'`).

## Controls

```bash
python3 ~/.claude/hooks/speak-brief.py --repeat   # hear the last brief again
python3 ~/.claude/hooks/speak-brief.py --mute     # silence (meetings!)
python3 ~/.claude/hooks/speak-brief.py --unmute   # speak again
```

Handy aliases for `~/.zshrc`:

```bash
alias repetir='python3 ~/.claude/hooks/speak-brief.py --repeat'
alias silencio='python3 ~/.claude/hooks/speak-brief.py --mute'
alias voz='python3 ~/.claude/hooks/speak-brief.py --unmute'
```

## Configuration

| Variable | Effect |
| --- | --- |
| `CLAUDE_VOICE_RATE` | Speaking rate in words per minute (default `190`) |
| `CLAUDE_VOICE_NAME` | Force a non-Siri voice by name; unset = system voice |
| `CLAUDE_VOICE_USER_NAME` | Name used in the idle nudge; unset = your macOS account's first name, empty = no name |
| `CLAUDE_VOICE_IDLE` | Set to `1` to enable the ~60s idle nudge (off by default) |
| `CLAUDE_VOICE_FALLBACK` | Set to `1` to speak the first two sentences when no brief is present |
| `CLAUDE_VOICE_LANG` | `en` for English notifications; default Portuguese |

## Interview by voice: /grill-voice

The installer also adds a `/grill-voice` skill. It interviews you about a
plan one spoken question at a time: ask back or say "I don't understand"
and it stays on the same question; it only moves on after a clear answer
or when you say "next question". "Repeat", "go back", "skip" and "wrap
up" work too. (The skill's instructions are in Portuguese; answers in
English work fine.)

## Speak your prompts too

- **Muse Mac app**: hold `fn` to dictate into the front app, including
  your terminal. Keys are configurable in Settings → Dictation.
- **macOS Dictation**: System Settings → Keyboard → Dictation. Add your
  language and pick a shortcut.

Tip: dictate in your own language, keeping technical names in English.
Glance at names, numbers, and paths before pressing Enter — that's where
transcription trips.

## Codex (macOS)

The repository also includes a Codex integration: the `Stop` hook reads the
final response's `AUDIO_BRIEF` and speaks it with the system voice; the
`PermissionRequest` hook announces when Codex asks for approval.

```bash
bash install-mac-codex.sh
```

The installer preserves existing global hooks and instructions in `~/.codex/`,
creating a backup before editing. It adds the brief instruction to global
`AGENTS.md`, so it applies to new Codex sessions. To trust the hooks, open a
terminal, run `codex`, then run `/hooks` in the **Codex CLI**. That command is
not available in the app/IDE chat. Review and trust the local hooks once before
using them in other clients.

Older releases used the generic path `~/.codex/hooks/speak-brief.py`. To avoid
overwriting or enabling two hooks, the installer preserves that configuration
and stops with a message. If you are certain the old hook belongs to this
integration, migrate it explicitly:

```bash
bash install-mac-codex.sh --migrate-legacy
```

The legacy script is retained on disk and the configuration is backed up.

Codex does not have the same idle reminder available in Claude Code. Voice
controls are the same, now under `~/.codex/hooks/agent-voice-inbox-speak-brief.py`.

```bash
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --status  # current state and last brief
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --mute    # mute
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --unmute  # unmute
python3 ~/.codex/hooks/agent-voice-inbox-speak-brief.py --repeat  # replay the last brief
```

Use `VOICE_BRIEF_RATE` to set the speaking speed (default: `190`). The spoken
brief contains only the result, main change, and risk or attention.

To remove the Codex integration without deleting other hooks or instructions:

```bash
bash uninstall-mac-codex.sh
```

## Limitations

- macOS is the polished path today. The script also has Windows
  (System.Speech) and Linux (Piper / espeak-ng / spd-say) branches, but
  they are less tested — contributions welcome.
- The brief is only as honest as the model writing it. Keep reviewing
  diffs and tests with your eyes before committing.

## Uninstall

Remove the `Stop`/`Notification` hooks from `~/.claude/settings.json`,
then delete `~/.claude/output-styles/voz.md` and `voice.md`,
`~/.claude/hooks/speak-brief.py`, and `~/.claude/voice-brief/`.

## License

MIT. Built in a day of pairing with Muse, after one too many walls of
agent text.
