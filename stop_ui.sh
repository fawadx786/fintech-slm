#!/usr/bin/env bash
# Stop the tester UI started by serve_ui.sh --daemon or start.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"

PID_FILE="$(ui_pid_file)"
PORT="${UI_PORT:-8501}"

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID" || true
    for _ in $(seq 1 20); do
      if ! kill -0 "$PID" 2>/dev/null; then
        break
      fi
      sleep 1
    done
    if kill -0 "$PID" 2>/dev/null; then
      kill -9 "$PID" || true
    fi
  fi
  rm -f "$PID_FILE"
fi

if have fuser; then
  fuser -k "${PORT}/tcp" >/dev/null 2>&1 || true
fi

echo "Stopped tester UI on port ${PORT}"
