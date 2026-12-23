#!/usr/bin/env bash
# Checkout-and-run deploy: install logic, download models, build data/dbt,
# then start the model server and tester UI.
#
# Usage:
#   ./deploy.sh
#   ./deploy.sh --model granite-4.1-8b
#   ./deploy.sh --skip-models
#   ./deploy.sh --setup-only
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
ACTIVE_MODEL="${ACTIVE_MODEL:-gemma-4-26b-moe}"
export ACTIVE_MODEL

SETUP_ONLY=0
SKIP_MODELS=0
RESTART=0
SETUP_ARGS=()

usage() {
  cat <<'EOF'
Deploy the SLM router from a fresh checkout.

  ./deploy.sh                         Setup, download all models, start Gemma 4 26B MoE and the UI
  ./deploy.sh --model NAME            Serve this registry model after setup
  ./deploy.sh --models NAME [NAME...] Download only these models
  ./deploy.sh --skip-models           Do not download weights
  ./deploy.sh --setup-only            Install and download, but do not start servers
  ./deploy.sh --restart               Restart servers after setup
  ./deploy.sh --rebuild-data          Recreate local databases
  ./deploy.sh --rebuild-analytics     Rebuild dbt models and re-verify metrics

Registry names:
  granite-4.1-8b
  gemma-4-26b-moe
  gemma-4-e4b

After a successful deploy:
  UI:    http://127.0.0.1:8501
  Model: http://127.0.0.1:8000/v1   served name router-slm
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --setup-only)
      SETUP_ONLY=1
      shift
      ;;
    --skip-models)
      SKIP_MODELS=1
      SETUP_ARGS+=(--skip-models)
      shift
      ;;
    --restart)
      RESTART=1
      shift
      ;;
    --rebuild-data)
      SETUP_ARGS+=(--rebuild-data)
      shift
      ;;
    --rebuild-analytics)
      SETUP_ARGS+=(--rebuild-analytics)
      shift
      ;;
    --model)
      [[ $# -ge 2 ]] || fail "--model needs a registry name"
      ACTIVE_MODEL="$2"
      export ACTIVE_MODEL
      shift 2
      ;;
    --models)
      shift
      SETUP_ARGS+=(--models)
      while [[ $# -gt 0 && "$1" != --* ]]; do
        SETUP_ARGS+=("$1")
        shift
      done
      ;;
    *)
      fail "Unknown argument: $1"
      ;;
  esac
done

log "Deploying SLM router from $ROOT"
log "Model to serve: $ACTIVE_MODEL"
log

"$ROOT/setup.sh" "${SETUP_ARGS[@]}"

if [[ "$SETUP_ONLY" -eq 1 ]]; then
  log
  log "Setup-only deploy finished. Start later with: ./start.sh"
  exit 0
fi

START_ARGS=()
if [[ "$RESTART" -eq 1 ]]; then
  START_ARGS+=(--restart)
fi
ACTIVE_MODEL="$ACTIVE_MODEL" "$ROOT/start.sh" "${START_ARGS[@]}"
