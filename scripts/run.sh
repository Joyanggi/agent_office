#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

export PATH="$HOME/.local/bin:/Applications/Codex.app/Contents/Resources:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

if [ ! -x .venv/bin/agent-office ]; then
  echo "Missing virtual environment. Run scripts/bootstrap.sh first." >&2
  exit 1
fi

exec .venv/bin/agent-office
