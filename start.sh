#!/usr/bin/env bash
# Start the selected model server and the tester UI.
# Run ./setup.sh first so environments, data, dbt, and weights exist.
#
# Usage:
#   ./start.sh
#   ACTIVE_MODEL=granite-4.1-8b ./start.sh
#   ./start.sh --restart
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
ACTIVE_MODEL="${ACTIVE_MODEL:-gemma-4-26b-moe}"
export ACTIVE_MODEL

RESTART=0
if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  cat <<'EOF'
Start the model server on port 8000 and the tester UI on port 8501.

  ./start.sh
  ACTIVE_MODEL=granite-4.1-8b ./start.sh
  ./start.sh --restart     Stop any current servers, then start again

The served OpenAI name is always router-slm.
EOF
  exit 0
fi
if [[ "${1:-}" == "--restart" ]]; then
  RESTART=1
fi

[[ -x "$ROOT/.venv/bin/python3" ]] || fail "Run ./setup.sh first. .venv is missing."
activate_app_venv

if [[ "$RESTART" -eq 1 ]]; then
  "$ROOT/stop.sh" || true
fi

if model_is_ready; then
  log "Model server is already ready on port ${VLLM_PORT}"
else
  log "Starting ${ACTIVE_MODEL} as router-slm"
  ACTIVE_MODEL="$ACTIVE_MODEL" "$ROOT/serve_model.sh"
fi

if ui_is_ready; then
  log "Tester UI is already ready on port ${UI_PORT}"
else
  log "Starting tester UI"
  "$ROOT/serve_ui.sh" --daemon
  wait_for_http "http://127.0.0.1:${UI_PORT}/api/status" 30 || fail "UI did not become ready. See ui.log"
fi

log
"$ROOT/status.sh"
