#!/usr/bin/env bash
# Print whether setup artifacts, the model server, and the tester UI are ready.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  cat <<'EOF'
Show deploy status for environments, data, models, and running servers.

  ./status.sh
EOF
  exit 0
fi

check() {
  local label="$1"
  local ok="$2"
  if [[ "$ok" == "1" ]]; then
    printf '  [ok]   %s\n' "$label"
  else
    printf '  [miss] %s\n' "$label"
  fi
}

log "SLM router status"
log "Root: $ROOT"
log "ACTIVE_MODEL: ${ACTIVE_MODEL:-"(not set; start.sh serves gemma-4-26b-moe)"}"
log

log "Setup"
check ".venv application environment" "$([[ -x $ROOT/.venv/bin/python3 ]] && echo 1 || echo 0)"
check ".venv-dbt analytics environment" "$([[ -x $ROOT/.venv-dbt/bin/dbt ]] && echo 1 || echo 0)"
check "data/usage.sqlite" "$([[ -f $ROOT/data/usage.sqlite ]] && echo 1 || echo 0)"
check "data/billing.duckdb" "$([[ -f $ROOT/data/billing.duckdb ]] && echo 1 || echo 0)"
check "analytics/target/semantic_manifest.json" "$([[ -f $ROOT/analytics/target/semantic_manifest.json ]] && echo 1 || echo 0)"
check "templates/tool_chat_template_gemma4.jinja" "$([[ -f $ROOT/templates/tool_chat_template_gemma4.jinja ]] && echo 1 || echo 0)"

if [[ -x "$ROOT/.venv/bin/python3" ]]; then
  activate_app_venv
  for name in granite-4.1-8b gemma-4-26b-moe gemma-4-e4b; do
    if model_dir_ready "$name"; then
      check "models/$name" 1
    else
      check "models/$name" 0
    fi
  done
fi

log
log "Runtime"
if have nvidia-smi; then
  nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader | sed 's/^/  GPU: /'
else
  log "  GPU: nvidia-smi not available"
fi

if model_is_ready; then
  check "model server http://127.0.0.1:${VLLM_PORT}/v1/models" 1
  curl -s "http://127.0.0.1:${VLLM_PORT}/v1/models" | python3 - <<'PY' || true
import json, sys
try:
    data = json.load(sys.stdin)
    names = [item.get("id") for item in data.get("data", [])]
    print("         served:", ", ".join(names) or "(none)")
except Exception:
    pass
PY
else
  check "model server http://127.0.0.1:${VLLM_PORT}/v1/models" 0
fi

if ui_is_ready; then
  check "tester UI http://127.0.0.1:${UI_PORT}" 1
else
  check "tester UI http://127.0.0.1:${UI_PORT}" 0
fi

PRIMARY_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
log
log "Open:"
log "  Local UI:    http://127.0.0.1:${UI_PORT}"
if [[ -n "${PRIMARY_IP}" ]]; then
  log "  Internal UI: http://${PRIMARY_IP}:${UI_PORT}"
fi
if [[ -n "${UI_PUBLIC_HOST:-}" ]]; then
  log "  Public UI:   http://${UI_PUBLIC_HOST}:${UI_PORT}"
fi
log "  Model API:   http://127.0.0.1:${VLLM_PORT}/v1"
