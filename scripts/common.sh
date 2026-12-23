#!/usr/bin/env bash
# Shared helpers for setup, deploy, start, stop, and status.
# Source this file from the other scripts. Do not run it directly.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

load_dotenv() {
  local file="$ROOT/.env"
  [[ -f "$file" ]] || return 0
  set -a
  # shellcheck disable=SC1090
  source "$file"
  set +a
}

load_dotenv

PYTHON_BIN="${PYTHON_BIN:-python3}"
ACTIVE_MODEL="${ACTIVE_MODEL:-}"
VLLM_PORT="${VLLM_PORT:-8000}"
UI_PORT="${UI_PORT:-8501}"
UI_HOST="${UI_HOST:-0.0.0.0}"
export ACTIVE_MODEL VLLM_PORT UI_PORT UI_HOST

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

have() {
  command -v "$1" >/dev/null 2>&1
}

python_version() {
  "$PYTHON_BIN" - <<'PY'
import sys
print(f"{sys.version_info.major}.{sys.version_info.minor}")
PY
}

python_include_dir() {
  "$PYTHON_BIN" - <<'PY'
import sysconfig
print(sysconfig.get_path("include"))
PY
}

activate_app_venv() {
  if [[ -f "$ROOT/.venv/bin/activate" ]]; then
    # shellcheck disable=SC1091
    source "$ROOT/.venv/bin/activate"
  fi
  export PATH="$ROOT/.venv/bin:$PATH"
  export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
}

activate_dbt_venv() {
  if [[ -f "$ROOT/.venv-dbt/bin/activate" ]]; then
    # shellcheck disable=SC1091
    source "$ROOT/.venv-dbt/bin/activate"
  fi
  export PATH="$ROOT/.venv-dbt/bin:$PATH"
}

ensure_python_headers() {
  local include_dir pyver
  include_dir="$(python_include_dir)"
  pyver="$(python_version)"
  if [[ -f "$include_dir/Python.h" ]]; then
    log "Python headers found at $include_dir/Python.h"
    return 0
  fi
  if [[ -f "$ROOT/.python-dev/usr/include/python${pyver}/Python.h" ]]; then
    log "Python headers found in .python-dev"
    return 0
  fi

  log "Python.h is missing. Triton needs it to compile a CUDA helper at vLLM startup."

  if have apt-get && have dpkg-deb; then
    local tmp deb
    tmp="$(mktemp -d)"
    log "Downloading python${pyver}-dev headers into .python-dev (no root required)."
    (
      cd "$tmp"
      apt-get download "python${pyver}-dev" "libpython${pyver}-dev"
    ) || true
    mkdir -p "$ROOT/.python-dev"
    for deb in "$tmp"/*.deb; do
      [[ -f "$deb" ]] || continue
      dpkg-deb -x "$deb" "$ROOT/.python-dev"
    done
    rm -rf "$tmp"
  fi

  if [[ -f "$ROOT/.python-dev/usr/include/python${pyver}/Python.h" ]]; then
    log "Extracted Python headers to .python-dev"
    return 0
  fi

  fail "Install python${pyver}-dev, then rerun. Example: sudo apt-get install -y python${pyver}-dev"
}

create_venv() {
  local dest="$1"
  if [[ -x "$dest/bin/python3" ]]; then
    log "Virtual environment already exists: $dest"
    return 0
  fi

  if "$PYTHON_BIN" -c "import ensurepip" >/dev/null 2>&1; then
    log "Creating $dest with python3 -m venv"
    "$PYTHON_BIN" -m venv "$dest"
    return 0
  fi

  log "python3-venv/ensurepip is missing. Creating $dest with virtualenv."
  if have virtualenv; then
    virtualenv "$dest"
    return 0
  fi
  if "$PYTHON_BIN" -m pip --version >/dev/null 2>&1; then
    "$PYTHON_BIN" -m pip install --user virtualenv
    "$PYTHON_BIN" -m virtualenv "$dest"
    return 0
  fi
  fail "Cannot create a virtual environment. Install python3-venv or virtualenv, then rerun."
}

model_dir_ready() {
  local name="$1"
  local dir
  dir="$("$PYTHON_BIN" - <<PY
from config import get_model
print(get_model("$name")["local_dir"])
PY
)"
  [[ -f "$dir/config.json" ]]
}

wait_for_http() {
  local url="$1"
  local timeout_s="${2:-60}"
  local i
  for i in $(seq 1 "$timeout_s"); do
    if curl -sf "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

ui_pid_file() {
  printf '%s\n' "$ROOT/ui.pid"
}

model_is_ready() {
  curl -sf "http://127.0.0.1:${VLLM_PORT}/v1/models" >/dev/null 2>&1
}

ui_is_ready() {
  curl -sf "http://127.0.0.1:${UI_PORT}/api/status" >/dev/null 2>&1
}
