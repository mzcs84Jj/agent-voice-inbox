#!/usr/bin/env python3
"""Command-line entry point for project activation and inbox control."""

import sys

from voice_brief.inbox import command as inbox_command
from voice_brief.project import main as project_command


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "inbox":
        raise SystemExit(inbox_command(sys.argv[2:]))
    raise SystemExit(project_command(sys.argv[1:]))
