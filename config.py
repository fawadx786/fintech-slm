"""Model registry and runtime settings. All values come from this file or the environment."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs from .env without overriding variables already set."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(ROOT / ".env")

ACTIVE_MODEL = os.environ.get("ACTIVE_MODEL", "granite-4.1-8b")
VLLM_HOST = os.environ.get("VLLM_HOST", "0.0.0.0")
VLLM_PORT = int(os.environ.get("VLLM_PORT", "8000"))
UI_HOST = os.environ.get("UI_HOST", "0.0.0.0")
UI_PORT = int(os.environ.get("UI_PORT", "8501"))
UI_PUBLIC_HOST = os.environ.get("UI_PUBLIC_HOST", "")
VLLM_BASE_URL = os.environ.get("VLLM_BASE_URL", f"http://127.0.0.1:{VLLM_PORT}/v1")
SERVED_MODEL_NAME = os.environ.get("SERVED_MODEL_NAME", "router-slm")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "dummy")

MAX_TOOL_ITERATIONS = int(os.environ.get("MAX_TOOL_ITERATIONS", "5"))
ROUTER_TEMPERATURE = float(os.environ.get("ROUTER_TEMPERATURE", "0"))
ROUTER_MAX_TOKENS = int(os.environ.get("ROUTER_MAX_TOKENS", "1024"))
REQUEST_TIMEOUT_S = float(os.environ.get("REQUEST_TIMEOUT_S", "120"))

DEFAULT_TENANT_ID = os.environ.get("DEFAULT_TENANT_ID", "tenant_a")
DEFAULT_USER_ID = os.environ.get("DEFAULT_USER_ID", "cfo")
DEFAULT_CUSTOMER_ID = os.environ.get("DEFAULT_CUSTOMER_ID", "")

BILLING_DB = Path(os.environ.get("BILLING_DB", str(ROOT / "data" / "billing.duckdb")))
QUERY_DB = Path(os.environ.get("QUERY_DB", str(ROOT / "data" / "usage.sqlite")))
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", str(ROOT / "results")))
ANALYTICS_DIR = Path(os.environ.get("ANALYTICS_DIR", str(ROOT / "analytics")))
DBT_VENV = Path(os.environ.get("DBT_VENV", str(ROOT / ".venv-dbt")))
METRIC_ENGINE = os.environ.get("METRIC_ENGINE", "auto")  # auto | metricflow | fallback
GPU_MEMORY_UTILIZATION = os.environ.get("GPU_MEMORY_UTILIZATION", "0.90")
SCENARIO_RUNS = int(os.environ.get("SCENARIO_RUNS", "3"))

# Gemma 4 chat template used by vLLM for tool calling. Downloaded from the vLLM repo.
GEMMA4_CHAT_TEMPLATE = str(ROOT / "templates" / "tool_chat_template_gemma4.jinja")

MODELS = {
    "granite-4.1-8b": {
        "hf_id": "ibm-granite/granite-4.1-8b",
        "local_dir": str(ROOT / "models" / "granite-4.1-8b"),
        "tool_parser": "granite4",
        "reasoning_parser": None,
        "chat_template": None,
        "max_model_len": int(os.environ.get("GRANITE_MAX_MODEL_LEN", "8192")),
        "dtype": os.environ.get("GRANITE_DTYPE", "auto"),
        "quantization": os.environ.get("GRANITE_QUANTIZATION") or None,
        "display_name": "Granite 4.1 8B",
        "license": "Apache-2.0",
        "publisher": "IBM",
        "origin": "US",
        "weights_signed": True,
    },
    "gemma-4-26b-moe": {
        "hf_id": "google/gemma-4-26B-A4B-it",
        "local_dir": str(ROOT / "models" / "gemma-4-26b-moe"),
        "tool_parser": "gemma4",
        "reasoning_parser": "gemma4",
        "chat_template": GEMMA4_CHAT_TEMPLATE,
        "max_model_len": int(os.environ.get("GEMMA26_MAX_MODEL_LEN", "4096")),
        "dtype": os.environ.get("GEMMA26_DTYPE", "auto"),
        # L4 has 24 GB. BF16 is ~48 GB and INT8 still OOMs because linear layers stay BF16.
        # mxfp4 is the 4-bit online path that quantizes both linear and MoE layers on NVIDIA.
        "quantization": os.environ.get("GEMMA26_QUANTIZATION", "mxfp4") or None,
        "quantization_config": os.environ.get("GEMMA26_QUANTIZATION_CONFIG") or None,
        "language_model_only": os.environ.get("GEMMA26_LANGUAGE_MODEL_ONLY", "1") == "1",
        "display_name": "Gemma 4 26B MoE",
        "license": "Apache-2.0",
        "publisher": "Google DeepMind",
        "origin": "US",
        "weights_signed": False,
    },
    "gemma-4-e4b": {
        "hf_id": "google/gemma-4-E4B-it",
        "local_dir": str(ROOT / "models" / "gemma-4-e4b"),
        "tool_parser": "gemma4",
        "reasoning_parser": "gemma4",
        "chat_template": GEMMA4_CHAT_TEMPLATE,
        "max_model_len": int(os.environ.get("GEMMA_E4B_MAX_MODEL_LEN", "4096")),
        "dtype": os.environ.get("GEMMA_E4B_DTYPE", "auto"),
        "quantization": os.environ.get("GEMMA_E4B_QUANTIZATION") or None,
        "language_model_only": os.environ.get("GEMMA_E4B_LANGUAGE_MODEL_ONLY", "1") == "1",
        # BF16 E4B uses ~14.2 GiB plus ~5.2 GiB peak activations. Extensible KV cache needs a higher cap.
        "gpu_memory_utilization": os.environ.get("GEMMA_E4B_GPU_MEMORY_UTILIZATION", "0.99"),
        "display_name": "Gemma 4 E4B",
        "license": "Apache-2.0",
        "publisher": "Google DeepMind",
        "origin": "US",
        "weights_signed": False,
    },
}

COMPARE_ORDER = ["granite-4.1-8b", "gemma-4-26b-moe", "gemma-4-e4b"]


def get_model(name: str | None = None) -> dict:
    key = name or ACTIVE_MODEL
    if key not in MODELS:
        known = ", ".join(MODELS)
        raise KeyError(f"Unknown model {key!r}. Known models: {known}")
    entry = dict(MODELS[key])
    entry["name"] = key
    return entry
