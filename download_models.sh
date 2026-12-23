#!/usr/bin/env bash
# Download registry models into ./models. Reads HF_TOKEN from the environment if needed.
# Existing directories with config.json are skipped unless FORCE_DOWNLOAD=1.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
activate_app_venv

if [[ $# -eq 0 ]]; then
  MODELS_TO_GET=(granite-4.1-8b gemma-4-26b-moe gemma-4-e4b)
else
  MODELS_TO_GET=("$@")
fi

python3 - <<'PY' "${MODELS_TO_GET[@]}"
import os, sys
from pathlib import Path
from huggingface_hub import snapshot_download
from config import get_model

token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
force = os.environ.get("FORCE_DOWNLOAD") == "1"
for name in sys.argv[1:]:
    entry = get_model(name)
    local_dir = Path(entry["local_dir"])
    if not force and (local_dir / "config.json").is_file():
        print(f"Skipping {name}: {local_dir} already has config.json")
        continue
    print(f"Downloading {entry['hf_id']} -> {entry['local_dir']}")
    snapshot_download(
        repo_id=entry["hf_id"],
        local_dir=entry["local_dir"],
        token=token,
    )
    print(f"Finished {name}")
PY
