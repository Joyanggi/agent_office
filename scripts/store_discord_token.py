#!/usr/bin/env python3
"""Store the Discord token currently on the macOS clipboard without printing it."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import Path


TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("key")
    parser.add_argument("--env", default=str(Path(__file__).resolve().parents[1] / ".env"))
    args = parser.parse_args()
    if not re.fullmatch(r"DISCORD_BOT_TOKEN(?:_[A-Z0-9_]+)?", args.key):
        raise SystemExit("invalid environment key")

    token = subprocess.run(
        ["pbpaste"], check=True, capture_output=True, text=True
    ).stdout.strip()
    if not TOKEN_RE.fullmatch(token):
        raise SystemExit("clipboard does not contain a Discord bot token")

    path = Path(args.env).expanduser().resolve()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    assignment = f"{args.key}={token}"
    replaced = False
    output = []
    for line in lines:
        if line.startswith(f"{args.key}="):
            output.append(assignment)
            replaced = True
        else:
            output.append(line)
    if not replaced:
        insert_at = next(
            (
                index + 1
                for index, line in enumerate(output)
                if line.startswith("DISCORD_BOT_TOKEN=")
            ),
            len(output),
        )
        output.insert(insert_at, assignment)
    path.write_text("\n".join(output) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    print(f"stored {args.key}")


if __name__ == "__main__":
    main()
