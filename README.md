# SLM router

This repository is a local proof of concept for a US-origin open LLM router. A person asks a business question. The model chooses a tool. A backend returns the numbers. The model explains the result. The model does not write SQL, compute metric values, or invent missing fields.

The same router code runs against three registry models:

- IBM Granite 4.1 8B
- Google Gemma 4 26B MoE
- Google Gemma 4 E4B

Every served model is exposed as `router-slm` on port 8000. The tester UI listens on port 8501.

## What you need

- Linux machine with an NVIDIA GPU
- NVIDIA driver that provides `nvidia-smi`
- Python 3.10 or newer
- About 90 GB free disk if you download all three models
- `curl`

VRAM guide:

| Model | What this project does on a 24 GB L4 |
|---|---|
| Granite 4.1 8B | Serves in BF16 |
| Gemma 4 26B MoE | Serves with online MXFP4 quantization |
| Gemma 4 E4B | Serves in BF16 with high GPU memory utilization |

Gemma 4 26B BF16 does not fit on a 24 GB card. See [docs/MODELS.md](docs/MODELS.md).

## Checkout and deploy

After the repository is on the machine:

```bash
cd slm
cp .env.example .env
./deploy.sh
```

`./deploy.sh` does the full path:

1. Checks Python, disk, and the GPU.
2. Creates `.venv` for the router, UI, and vLLM.
3. Creates `.venv-dbt` for dbt and MetricFlow.
4. Generates the local SQLite and DuckDB databases.
5. Builds the dbt semantic layer and verifies the metrics.
6. Downloads the three registry models into `models/`.
7. Starts the selected model as `router-slm` on port 8000.
8. Starts the tester UI on port 8501.

The default model started by `./deploy.sh` and `./start.sh` is `gemma-4-26b-moe`.

Useful variants:

```bash
./deploy.sh --model granite-4.1-8b
./deploy.sh --models gemma-4-26b-moe
./deploy.sh --setup-only
./deploy.sh --skip-models
./start.sh
./status.sh
./stop.sh
```

If Hugging Face asks for a token, export `HF_TOKEN` before deploy. Do not put a real token in a committed file.

## After deploy

Open the tester UI:

- Local: `http://127.0.0.1:8501`
- Other machines: `http://<this-host>:8501`

The UI has three tabs:

- **Tester**: send requests and inspect each tool call
- **Architecture**: diagrams, tools, flows, and metrics
- **Datastore**: browse the SQLite and DuckDB tables

Command-line chat:

```bash
source .venv/bin/activate
python3 router/cli.py --tenant-id tenant_a
```

Scripted metric demo, with the model server already running:

```bash
source .venv/bin/activate
python3 demo.py
```

## What each major piece does

| Path | Role |
|---|---|
| `deploy.sh` | One command to install, download models, and start servers |
| `setup.sh` | Install environments, data, dbt, and models without starting servers |
| `start.sh` | Start the model server and UI |
| `stop.sh` | Stop the UI and model server |
| `status.sh` | Show whether setup artifacts and servers are ready |
| `serve_model.sh` | Start vLLM for `ACTIVE_MODEL` as `router-slm` |
| `serve_ui.sh` | Start the FastAPI tester UI |
| `download_models.sh` | Download registry weights from Hugging Face |
| `config.py` | Model registry and runtime settings |
| `router/` | Routing loop, tools, mock quote agent, metric tools, CLI |
| `analytics/` | dbt project and MetricFlow semantic layer |
| `data/` | Synthetic database generators |
| `ui/` | Tester, architecture, and datastore portal |
| `tests/` | Unit tests, live routing suite, comparison report |
| `demo.py` | Scripted governed-metric showcase |

Full file-by-file notes are in [docs/COMPONENTS.md](docs/COMPONENTS.md).

## How a request is handled

1. The UI or CLI sends the user message, session id, and tenant id to the router.
2. The router sends the conversation and tool schemas to `router-slm`.
3. The model chooses a tool and fills arguments.
4. The router runs the tool. For metrics, it injects the session tenant and calls MetricFlow.
5. The model writes a reply from the tool result.

Usage and billing questions go through dbt metrics. Historical seats and revenue go through SQLite. Forecast, what-if, and quote creation are mocks with the final tool signatures.

Details:

- [docs/DEPLOY.md](docs/DEPLOY.md) — install, start, stop, and troubleshooting
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — request flow, context, and backends
- [docs/MODELS.md](docs/MODELS.md) — registry, downloads, and serving settings
- [docs/TOOLS.md](docs/TOOLS.md) — tools, dbt metrics, and tenant isolation
- [docs/COMPONENTS.md](docs/COMPONENTS.md) — what every file does

## Tests

Unit tests do not need a live model:

```bash
source .venv/bin/activate
pytest tests/test_unit.py
```

Live routing tests need the model server:

```bash
ACTIVE_MODEL=gemma-4-26b-moe ./serve_model.sh
python3 tests/test_routing.py
```

Compare all three models:

```bash
./run_compare.sh
```

## Rules this prototype keeps

- The model never writes SQL.
- The model never invents a metric value.
- Tenant id comes from the session, not from the model.
- Quote writes stay inside the mock agent and require confirmation.
- Settings live in `config.py`, `.env`, or the process environment.
- Router code stays the same across models. Only the registry entry changes.

## Current comparison notes

`NOTES.md` and `COMPARISON.md` record the live results from the L4 machine used to build this prototype. Gemma 4 26B MoE had the best routing score and latency. Quote handoff still needs another prompt or schema pass before writes are treated as finished.
