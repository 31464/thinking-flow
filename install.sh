#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SCRIPT_DIR/.agents/plugins/thinking-flow"
DEST="${HOME}/.gemini/config/plugins/thinking-flow"
CLOUD_MODE=0

for arg in "$@"; do
  case "$arg" in
    --cloud)
      CLOUD_MODE=1
      ;;
    *)
      echo "Unknown option: $arg (supported: --cloud)" >&2
      exit 2
      ;;
  esac
done

if [ ! -d "$SRC" ]; then
  echo "Error: plugin source not found at $SRC" >&2
  exit 1
fi

mkdir -p "$DEST"
# Remove previous plugin files while preserving runtime/ if present
find "$DEST" -mindepth 1 -maxdepth 1 ! -name 'runtime' -exec rm -rf {} +
cp -R "$SRC"/. "$DEST"/
chmod +x "$DEST"/scripts/*.py "$DEST"/tests/*.py

if [ "$CLOUD_MODE" -eq 1 ]; then
  CONFIG_DIR="${HOME}/.gemini/config"
  SKILL_DIR="${HOME}/.gemini/skills/thinking-flow"
  mkdir -p "$CONFIG_DIR" "$SKILL_DIR/scripts"

  if [ -f "$SCRIPT_DIR/GEMINI.md" ]; then
    if [ -f "$CONFIG_DIR/GEMINI.md" ] && ! cmp -s "$SCRIPT_DIR/GEMINI.md" "$CONFIG_DIR/GEMINI.md"; then
      cp "$CONFIG_DIR/GEMINI.md" "$CONFIG_DIR/GEMINI.md.bak"
    fi
    cp "$SCRIPT_DIR/GEMINI.md" "$CONFIG_DIR/GEMINI.md"
  fi

  cp "$SRC/skills/thinking-flow/SKILL.md" "$SKILL_DIR/SKILL.md"
  rm -rf "$SKILL_DIR/scripts"
  mkdir -p "$SKILL_DIR/scripts"
  cp "$SRC"/scripts/*.py "$SKILL_DIR/scripts/"
  cp "$SRC/plugin.json" "$SKILL_DIR/scripts/plugin.json"
  cp "$SRC/hooks.json" "$SKILL_DIR/scripts/hooks.json"
  chmod +x "$SKILL_DIR"/scripts/*.py
  echo "Cloud sync staged: $CONFIG_DIR/GEMINI.md and $SKILL_DIR"
fi

echo "Installed thinking-flow v6.0.0 plugin to: $DEST"
echo "Running verification tests..."
python3 -X utf8 "$DEST/tests/run_tests.py"
