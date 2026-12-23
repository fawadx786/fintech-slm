#!/usr/bin/env bash
# Stop the tester UI and the vLLM model server.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  cat <<'EOF'
Stop the tester UI and the model server.

  ./stop.sh
EOF
  exit 0
fi

"$ROOT/stop_ui.sh" || true
for pid_file in "$ROOT"/vllm_*.pid; do
  [[ -f "$pid_file" ]] || continue
  name="$(basename "$pid_file" .pid)"
  name="${name#vllm_}"
  ACTIVE_MODEL="$name" "$ROOT/stop_model.sh" || true
done
# Free the model port even if no pid file is present.
ACTIVE_MODEL="${ACTIVE_MODEL:-granite-4.1-8b}" "$ROOT/stop_model.sh" || true
log "Stopped UI and model server"
