#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_DIR="$(dirname "$SCRIPT_DIR")"
VENV_PY="$WORKSPACE_DIR/Megumin_Live_Playground/.venv_qwen/bin/python"

if [[ -x "$VENV_PY" ]]; then
  PY="$VENV_PY"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
else
  echo "[Studio] Error: Python 3 not found." >&2
  exit 1
fi

HOST="127.0.0.1"
PORT="${STUDIO_PORT:-8790}"
PREV=""
for arg in "$@"; do
  if [[ "$PREV" == "--host" ]]; then
    HOST="$arg"
  elif [[ "$PREV" == "--port" ]]; then
    PORT="$arg"
  fi
  PREV="$arg"
done

echo "============================================================"
echo "  Megumin Live2D + Qwen3-TTS Lip-Sync Studio"
echo "  URL: http://${HOST}:${PORT}/"
echo "  Python: ${PY}"
echo "============================================================"

exec "$PY" -u "$SCRIPT_DIR/server.py" "$@"
