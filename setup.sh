#!/usr/bin/env bash
# Install Python environments, generate local data, build the dbt semantic layer,
# and download model weights. This script does not start the model server or UI.
#
# Usage:
#   ./setup.sh
#   ./setup.sh --skip-models
#   ./setup.sh --models gemma-4-26b-moe
#   ./setup.sh --rebuild-data --rebuild-analytics
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"

SKIP_MODELS=0
REBUILD_DATA=0
REBUILD_ANALYTICS=0
MODELS_TO_GET=()

usage() {
  cat <<'EOF'
Install everything needed to run the SLM router, without starting servers.

  ./setup.sh                         Install envs, data, dbt, and all registry models
  ./setup.sh --skip-models           Skip Hugging Face downloads
  ./setup.sh --models NAME [NAME...] Download only the named registry models
  ./setup.sh --rebuild-data          Recreate SQLite and DuckDB files
  ./setup.sh --rebuild-analytics     Rerun dbt build and metric verification

Environment:
  HF_TOKEN     Optional Hugging Face token
  ACTIVE_MODEL Used only for later serving; setup downloads the requested models
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --skip-models)
      SKIP_MODELS=1
      shift
      ;;
    --rebuild-data)
      REBUILD_DATA=1
      shift
      ;;
    --rebuild-analytics)
      REBUILD_ANALYTICS=1
      shift
      ;;
    --models)
      shift
      while [[ $# -gt 0 && "$1" != --* ]]; do
        MODELS_TO_GET+=("$1")
        shift
      done
      ;;
    *)
      fail "Unknown argument: $1"
      ;;
  esac
done

if [[ ${#MODELS_TO_GET[@]} -eq 0 ]]; then
  MODELS_TO_GET=(granite-4.1-8b gemma-4-26b-moe gemma-4-e4b)
fi

log "==> Checking the machine"
have "$PYTHON_BIN" || fail "python3 is required"
have curl || fail "curl is required"
PY_VERSION="$(python_version)"
"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 10):
    raise SystemExit("Python 3.10 or newer is required")
print(f"Python {sys.version.split()[0]}")
PY

if have nvidia-smi; then
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
else
  log "WARNING: nvidia-smi is not available. Setup can finish, but serving a model needs an NVIDIA GPU and driver."
fi

FREE_GB="$(df -Pk "$ROOT" | awk 'NR==2 {printf "%d", $4/1024/1024}')"
log "Free disk: ${FREE_GB} GB"
if [[ "$SKIP_MODELS" -eq 0 && "$FREE_GB" -lt 20 ]]; then
  fail "Need more free disk before downloading models. All three checkpoints need about 90 GB."
fi

log "==> Ensuring Python headers for vLLM/Triton"
ensure_python_headers

log "==> Creating the application environment in .venv"
create_venv "$ROOT/.venv"
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
python3 -m pip install --upgrade pip
python3 -m pip install -r "$ROOT/requirements.txt"

log "==> Creating the dbt environment in .venv-dbt"
create_venv "$ROOT/.venv-dbt"
"$ROOT/.venv-dbt/bin/python3" -m pip install --upgrade pip
"$ROOT/.venv-dbt/bin/python3" -m pip install -r "$ROOT/requirements-dbt.txt"

log "==> Generating local databases"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
if [[ "$REBUILD_DATA" -eq 1 || ! -f "$ROOT/data/usage.sqlite" ]]; then
  python3 "$ROOT/data/generate_query_data.py"
else
  log "Keeping existing data/usage.sqlite"
fi
if [[ "$REBUILD_DATA" -eq 1 || ! -f "$ROOT/data/billing.duckdb" ]]; then
  python3 "$ROOT/data/generate_usage.py"
else
  log "Keeping existing data/billing.duckdb"
fi

log "==> Building the dbt semantic layer"
if [[ "$REBUILD_ANALYTICS" -eq 1 || ! -f "$ROOT/analytics/target/semantic_manifest.json" ]]; then
  (
    cd "$ROOT/analytics"
    export DBT_PROFILES_DIR="$ROOT/analytics"
    "$ROOT/.venv-dbt/bin/dbt" build
    "$ROOT/.venv-dbt/bin/mf" validate-configs
  )
  python3 "$ROOT/analytics/verify_metrics.py"
else
  log "Keeping existing analytics/target/semantic_manifest.json"
fi

if [[ "$SKIP_MODELS" -eq 1 ]]; then
  log "==> Skipping model downloads"
else
  log "==> Downloading model weights"
  "$ROOT/download_models.sh" "${MODELS_TO_GET[@]}"
fi

log
log "Setup finished."
log "Next: ./start.sh"
log "Or run the full path with: ./deploy.sh"
