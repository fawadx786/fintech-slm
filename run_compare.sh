#!/usr/bin/env bash
# Serve each registry model in turn, run the live suite, then write COMPARISON.md.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
activate_app_venv

MODELS=("$@")
if [[ ${#MODELS[@]} -eq 0 ]]; then
  MODELS=(granite-4.1-8b gemma-4-26b-moe gemma-4-e4b)
fi

for model in "${MODELS[@]}"; do
  echo "===== $model ====="
  ACTIVE_MODEL="$model" ./stop_model.sh || true
  ACTIVE_MODEL="$model" ./serve_model.sh
  ACTIVE_MODEL="$model" python3 tests/test_routing.py
  ACTIVE_MODEL="$model" ./stop_model.sh
done

python3 tests/compare.py
echo "Wrote COMPARISON.md"
