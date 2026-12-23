# Deploy

This page is the operator guide for a fresh checkout. The short path is `./deploy.sh`. The sections below say what each step does and how to run the pieces separately.

## Machine checks

```bash
nvidia-smi
python3 --version
df -h .
curl --version
```

You need:

- An NVIDIA GPU and driver
- Python 3.10+
- Enough disk for the models you plan to download
- Network access to PyPI and Hugging Face

Approximate download sizes from the prototype machine:

| Registry name | Local directory | Size on disk |
|---|---|---|
| `granite-4.1-8b` | `models/granite-4.1-8b` | about 17 GB |
| `gemma-4-26b-moe` | `models/gemma-4-26b-moe` | about 49 GB |
| `gemma-4-e4b` | `models/gemma-4-e4b` | about 15 GB |

## One-command deploy

```bash
cp .env.example .env
./deploy.sh
```

`deploy.sh` calls `setup.sh`, then `start.sh`.

Default serve model: `gemma-4-26b-moe`.

Override it:

```bash
./deploy.sh --model granite-4.1-8b
ACTIVE_MODEL=gemma-4-e4b ./deploy.sh
```

Install without starting servers:

```bash
./deploy.sh --setup-only
```

## What setup installs

`./setup.sh` is safe to rerun. It skips work that is already done unless you pass a rebuild flag.

### 1. Application environment

Creates `.venv` and installs `requirements.txt`.

This environment runs:

- vLLM
- the router
- the CLI
- the tester UI
- unit and live tests

If `python3 -m venv` is unavailable, setup falls back to `virtualenv`.

### 2. dbt environment

Creates `.venv-dbt` and installs `requirements-dbt.txt`.

dbt and vLLM stay in separate environments because their dependency sets conflict.

### 3. Python headers

vLLM/Triton compiles a small CUDA helper at startup and needs `Python.h`.

If the system headers are missing, setup downloads the matching `pythonX.Y-dev` packages and extracts them into `.python-dev`. `serve_model.sh` adds that directory to the compiler include path.

### 4. Local databases

- `data/generate_query_data.py` writes `data/usage.sqlite` for historical seats and revenue.
- `data/generate_usage.py` writes `data/billing.duckdb` with about 200,000 usage events, a rate card, and planted tenant cases.

These generated database files are not committed. Setup recreates them.

### 5. dbt semantic layer

From `analytics/`:

```bash
dbt build
mf validate-configs
python3 analytics/verify_metrics.py
```

This creates the priced fact table, the MetricFlow manifest, and `analytics/VERIFY.md`.

### 6. Model download

`download_models.sh` reads the registry in `config.py` and downloads each Hugging Face repo into `models/<registry-name>`.

A directory that already contains `config.json` is skipped. Force a fresh download with:

```bash
FORCE_DOWNLOAD=1 ./download_models.sh gemma-4-26b-moe
```

## Start, status, stop

```bash
./start.sh
./status.sh
./stop.sh
```

`start.sh` starts:

- vLLM on `0.0.0.0:8000`
- the UI on `0.0.0.0:8501`

The UI binds on all interfaces so another machine can open `http://<host>:8501`.

If a server is already healthy, `start.sh` leaves it running. Use `./start.sh --restart` to bounce both processes.

Logs and pid files:

| Process | Log | Pid file |
|---|---|---|
| Model server | `vllm_<model>.log` | `vllm_<model>.pid` |
| Tester UI | `ui.log` | `ui.pid` |

## Serve one model by hand

```bash
ACTIVE_MODEL=granite-4.1-8b ./serve_model.sh
./serve_ui.sh
```

`serve_ui.sh` stays in the foreground. `./serve_ui.sh --daemon` is what `start.sh` uses.

Stop only the model:

```bash
ACTIVE_MODEL=granite-4.1-8b ./stop_model.sh
```

Stop only the UI:

```bash
./stop_ui.sh
```

## Environment settings

Copy `.env.example` to `.env` for machine-local values. Shell variables override `.env`. `config.py` also reads the process environment.

Common settings:

| Variable | Default | Meaning |
|---|---|---|
| `ACTIVE_MODEL` | `granite-4.1-8b` in `config.py`; `gemma-4-26b-moe` in `deploy.sh` / `start.sh` | Registry model to serve |
| `VLLM_PORT` | `8000` | Model API port |
| `UI_PORT` | `8501` | Tester UI port |
| `UI_PUBLIC_HOST` | empty | Optional public host printed in URLs |
| `HF_TOKEN` | empty | Optional Hugging Face token |
| `METRIC_ENGINE` | `auto` | `auto`, `metricflow`, or `fallback` |
| `DEFAULT_TENANT_ID` | `tenant_a` | Session tenant for CLI and UI defaults |

## Firewall

Open TCP 8501 if other people will use the tester UI. Port 8000 is the local model API. Keep it private unless you intend to expose the OpenAI-compatible endpoint.

## Troubleshooting

**`python3 -m venv` fails**  
Install `python3-venv`, or let setup use `virtualenv`.

**vLLM exits with a Triton / `Python.h` error**  
Rerun `./setup.sh` so `.python-dev` is populated, or install `python3-dev`.

**Model directory is missing**  
Run `./download_models.sh <registry-name>`.

**Gemma 26B runs out of memory**  
This project serves the official checkpoint with `--quantization mxfp4`. BF16 needs far more than 24 GB.

**UI starts but chat fails**  
Run `./status.sh`. The model server must answer `http://127.0.0.1:8000/v1/models` with served name `router-slm`.

**Metric queries fail**  
Confirm `data/billing.duckdb` and `analytics/target/semantic_manifest.json` exist. Rebuild with `./setup.sh --rebuild-analytics`.

**Port already in use**  
Run `./stop.sh`, then `./start.sh`.
