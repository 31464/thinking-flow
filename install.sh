#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SCRIPT_DIR/.agents/plugins/thinking-flow"
DEST="${HOME}/.gemini/config/plugins/thinking-flow"

if [ ! -d "$SRC" ]; then
  echo "Error: plugin source not found at $SRC" >&2
  exit 1
fi

mkdir -p "${HOME}/.gemini/config/plugins"
rm -rf "$DEST"
cp -R "$SRC" "$DEST"
chmod +x "$DEST"/scripts/*.py "$DEST"/tests/*.py

echo "Installed thinking-flow plugin to: $DEST"
echo "Running regression tests..."
python3 "$DEST/tests/run_tests.py"
