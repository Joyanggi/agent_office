#!/usr/bin/env python3
from __future__ import annotations

import shutil
import sys

from agent_office.settings import Settings


def mark(ok: bool) -> str:
    return "OK" if ok else "MISSING"


def main() -> int:
    settings = Settings.load()
    print(f"Python: {sys.version.split()[0]}")
    print(f"Claude CLI: {mark(bool(shutil.which('claude')))}")
    print(f"Codex CLI: {mark(bool(shutil.which('codex')))}")
    print(f"Provider mode: {settings.provider_mode}")
    print(f"Model execution: {settings.allow_model_execution}")
    print(f"API billing allowed: {settings.allow_api_billing}")
    print(f"Database: {settings.database_path}")
    print(f"Worktrees: {settings.worktree_root}")
    print(f"Discord configured: {bool(settings.discord_bot_token)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
