#!/usr/bin/env bash
# Stop the vLLM process for ACTIVE_MODEL and free the configured model port.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
ACTIVE_MODEL="${ACTIVE_MODEL:-granite-4.1-8b}"
PID_FILE="$ROOT/vllm_${ACTIVE_MODEL}.pid"

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID" || true
    for _ in $(seq 1 30); do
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

# Also stop any leftover vLLM process bound to the configured port.
PORT="${VLLM_PORT:-8000}"
if command -v fuser >/dev/null 2>&1; then
  fuser -k "${PORT}/tcp" >/dev/null 2>&1 || true
fi
echo "Stopped model server for ${ACTIVE_MODEL}"
