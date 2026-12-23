#!/usr/bin/env bash
# Serve whichever model ACTIVE_MODEL selects. The OpenAI-compatible name is always router-slm.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/common.sh"
activate_app_venv

# Triton compiles a small CUDA helper at startup and needs Python.h.
PY_VERSION="$(python_version)"
if [[ -f "$ROOT/.python-dev/usr/include/python${PY_VERSION}/Python.h" ]]; then
  export CPATH="$ROOT/.python-dev/usr/include/python${PY_VERSION}:$ROOT/.python-dev/usr/include${CPATH:+:$CPATH}"
  export C_INCLUDE_PATH="$CPATH"
  export LIBRARY_PATH="$ROOT/.python-dev/usr/lib/x86_64-linux-gnu${LIBRARY_PATH:+:$LIBRARY_PATH}"
fi
export PATH="$ROOT/.venv/bin:$PATH"

ACTIVE_MODEL="${ACTIVE_MODEL:-granite-4.1-8b}"
export ACTIVE_MODEL

eval "$(python3 - <<'PY'
import os, shlex
from config import get_model, VLLM_HOST, VLLM_PORT, SERVED_MODEL_NAME, GPU_MEMORY_UTILIZATION

entry = get_model(os.environ["ACTIVE_MODEL"])
pairs = {
    "LOCAL_DIR": entry["local_dir"],
    "HF_ID": entry["hf_id"],
    "TOOL_PARSER": entry["tool_parser"] or "",
    "REASONING_PARSER": entry["reasoning_parser"] or "",
    "CHAT_TEMPLATE": entry["chat_template"] or "",
    "MAX_LEN": str(entry["max_model_len"]),
    "DTYPE": entry.get("dtype") or "auto",
    "QUANTIZATION": entry.get("quantization") or "",
    "QUANTIZATION_CONFIG": entry.get("quantization_config") or "",
    "LANGUAGE_MODEL_ONLY": "1" if entry.get("language_model_only") else "",
    "HOST": VLLM_HOST,
    "PORT": str(VLLM_PORT),
    "SERVED_NAME": SERVED_MODEL_NAME,
    "GPU_MEM": entry.get("gpu_memory_utilization") or GPU_MEMORY_UTILIZATION,
}
for key, value in pairs.items():
    print(f"{key}={shlex.quote(str(value))}")
PY
)"

if [[ ! -d "$LOCAL_DIR" ]]; then
  echo "Model directory $LOCAL_DIR is missing. Download $HF_ID first." >&2
  exit 1
fi

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "nvidia-smi is not available. Install the NVIDIA driver before serving." >&2
  exit 1
fi

if ! command -v vllm >/dev/null 2>&1; then
  echo "vllm is not installed in this environment." >&2
  exit 1
fi

LOG_FILE="$ROOT/vllm_${ACTIVE_MODEL}.log"
PID_FILE="$ROOT/vllm_${ACTIVE_MODEL}.pid"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "A server for $ACTIVE_MODEL is already running (pid $(cat "$PID_FILE"))." >&2
  exit 1
fi

CMD=(
  vllm serve "$LOCAL_DIR"
  --served-model-name "$SERVED_NAME"
  --host "$HOST"
  --port "$PORT"
  --max-model-len "$MAX_LEN"
  --dtype "$DTYPE"
  --gpu-memory-utilization "$GPU_MEM"
  --enable-auto-tool-choice
  --tool-call-parser "$TOOL_PARSER"
)

if [[ -n "$REASONING_PARSER" ]]; then
  CMD+=(--reasoning-parser "$REASONING_PARSER")
fi
if [[ -n "$CHAT_TEMPLATE" ]]; then
  CMD+=(--chat-template "$CHAT_TEMPLATE")
fi
if [[ -n "$QUANTIZATION" ]]; then
  CMD+=(--quantization "$QUANTIZATION")
fi
if [[ -n "$QUANTIZATION_CONFIG" ]]; then
  CMD+=(--quantization-config "$QUANTIZATION_CONFIG")
fi
if [[ -n "$LANGUAGE_MODEL_ONLY" ]]; then
  CMD+=(--language-model-only)
fi

echo "Starting ${ACTIVE_MODEL} as ${SERVED_NAME} on port ${PORT}"
echo "Logging to ${LOG_FILE}"
nohup "${CMD[@]}" >"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"
echo "pid $(cat "$PID_FILE")"

READY_TIMEOUT_S="${READY_TIMEOUT_S:-600}"
for _ in $(seq 1 "$READY_TIMEOUT_S"); do
  if curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1; then
    echo "Server is ready on port ${PORT}"
    curl -s "http://127.0.0.1:${PORT}/v1/models"
    echo
    exit 0
  fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "vLLM exited before becoming ready. Last log lines:" >&2
    tail -n 40 "$LOG_FILE" >&2 || true
    exit 1
  fi
  sleep 1
done

echo "Timed out waiting for vLLM on port ${PORT}" >&2
tail -n 40 "$LOG_FILE" >&2 || true
exit 1
