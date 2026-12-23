#!/usr/bin/env bash
# Serve the manual test UI. Default port is 8501, bound on all interfaces.
# Use --daemon to run in the background and write ui.pid / ui.log.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
activate_app_venv

DAEMON=0
if [[ "${1:-}" == "--daemon" ]]; then
  DAEMON=1
fi

HOST="${UI_HOST:-0.0.0.0}"
PORT="${UI_PORT:-8501}"
PRIMARY_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
PUBLIC_HOST="${UI_PUBLIC_HOST:-}"

echo "Starting SLM router UI on ${HOST}:${PORT} (all interfaces)"
echo "Local:    http://127.0.0.1:${PORT}"
if [[ -n "${PRIMARY_IP}" ]]; then
  echo "Internal: http://${PRIMARY_IP}:${PORT}"
fi
if [[ -n "${PUBLIC_HOST}" ]]; then
  echo "External: http://${PUBLIC_HOST}:${PORT}"
fi

CMD=(python3 -m uvicorn ui.app:app --host "$HOST" --port "$PORT")
if [[ "$DAEMON" -eq 1 ]]; then
  if ui_is_ready; then
    echo "Tester UI is already running on port ${PORT}"
    exit 0
  fi
  nohup "${CMD[@]}" >"$ROOT/ui.log" 2>&1 &
  echo $! >"$ROOT/ui.pid"
  echo "pid $(cat "$ROOT/ui.pid")"
  echo "Logging to $ROOT/ui.log"
  exit 0
fi

exec "${CMD[@]}"
