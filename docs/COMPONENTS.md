# Components

This page says what each committed file or directory does. Generated files such as model weights, databases, logs, and virtual environments are created by `./setup.sh` or `./deploy.sh`.

## Top-level scripts

| File | What it does |
|---|---|
| `deploy.sh` | Full checkout deploy: setup, model download, start model, start UI |
| `setup.sh` | Create environments, generate data, build dbt, download models |
| `start.sh` | Start the selected model server and the tester UI |
| `stop.sh` | Stop the UI and any model server started by this project |
| `status.sh` | Report setup artifacts, GPU, model API, and UI health |
| `serve_model.sh` | Start vLLM for `ACTIVE_MODEL` as `router-slm` on port 8000 |
| `stop_model.sh` | Stop the vLLM process and free the model port |
| `serve_ui.sh` | Start the FastAPI UI on port 8501; `--daemon` backgrounds it |
| `stop_ui.sh` | Stop the background UI |
| `download_models.sh` | Download registry weights from Hugging Face into `models/` |
| `run_compare.sh` | Serve each model, run the live suite, write `COMPARISON.md` |
| `scripts/common.sh` | Shared helpers: `.env` loading, venv activation, health checks, Python headers |

## Configuration and dependency files

| File | What it does |
|---|---|
| `config.py` | Model registry, ports, database paths, and other runtime settings |
| `.env.example` | Documented environment variables to copy into `.env` |
| `requirements.txt` | Packages for `.venv`: vLLM, router, UI, tests |
| `requirements-dbt.txt` | Packages for `.venv-dbt`: dbt, DuckDB adapter, MetricFlow |
| `pytest.ini` | Test path and Python path for pytest |
| `.gitignore` | Keeps weights, databases, venvs, logs, and `.env` out of git |

## Router logic

| File | What it does |
|---|---|
| `router/__init__.py` | Marks `router` as a package |
| `router/router.py` | System prompt, tool loop, session state, tenant handling, quote handoff |
| `router/tools.py` | Tool schemas and implementations for data, forecast, what-if, and quote handoff |
| `router/semantic_tool.py` | `list_metrics` and `get_metric`, MetricFlow execution, tenant injection |
| `router/mock_agent.py` | Fake platform agent that collects quote fields and confirms the write |
| `router/cli.py` | Interactive terminal chat against the live router |

## Data and analytics

| File | What it does |
|---|---|
| `data/generate_query_data.py` | Builds `data/usage.sqlite` with 24 months of seats and revenue |
| `data/generate_usage.py` | Builds `data/billing.duckdb` with usage events, rate card, and planted cases |
| `analytics/dbt_project.yml` | dbt project definition for `usage_billing` |
| `analytics/profiles.yml` | dbt DuckDB profile pointing at `BILLING_DB` |
| `analytics/models/staging/sources.yml` | Declares raw DuckDB source tables |
| `analytics/models/staging/stg_usage_events.sql` | Cleans raw usage events |
| `analytics/models/staging/stg_rate_card.sql` | Cleans the rate card |
| `analytics/models/marts/fct_usage.sql` | Prices each event with the rate in effect at event time |
| `analytics/models/marts/fct_usage.yml` | Semantic model, dimensions, and metric definitions |
| `analytics/models/time_spine_daily.sql` | Daily time spine required by MetricFlow |
| `analytics/models/time_spine_daily.yml` | Time-spine metadata |
| `analytics/metrics.yml` | Fallback metric SQL registry if MetricFlow cannot run |
| `analytics/verify_metrics.py` | Compares metric tool results with hand-written SQL |
| `analytics/VERIFY.md` | Saved verification output from the prototype run |

## UI

| File | What it does |
|---|---|
| `ui/app.py` | FastAPI app: chat, cancel, reset, catalog, status, datastore APIs |
| `ui/datastore.py` | Read-only table browser for SQLite and DuckDB |
| `ui/static/index.html` | Tester, Architecture, and Datastore pages |
| `ui/__init__.py` | Marks `ui` as a package |

## Tests and demo

| File | What it does |
|---|---|
| `tests/scenarios.py` | Live routing cases as data |
| `tests/test_routing.py` | Runs those cases against the served model |
| `tests/test_unit.py` | Unit tests for tools, cancel, tenant helpers, and time ranges |
| `tests/compare.py` | Reads `results/*.json` and writes `COMPARISON.md` |
| `demo.py` | Scripted governed-metric questions for a live walkthrough |

## Templates and notes

| File | What it does |
|---|---|
| `templates/tool_chat_template_gemma4.jinja` | Gemma 4 chat template used by vLLM for tool calling |
| `NOTES.md` | Machine notes, serving settings, comparison summary, licensing |
| `COMPARISON.md` | Side-by-side live routing report |
| `SLM_ROUTER_BUILD.md` | Original build instructions for this prototype |
| `README.md` | Checkout, deploy, and map of the repository |
| `docs/` | Deploy, architecture, models, tools, and component notes |

## Generated at setup or runtime

These paths are created locally and are gitignored:

| Path | What it is |
|---|---|
| `.venv/` | Application and vLLM environment |
| `.venv-dbt/` | dbt and MetricFlow environment |
| `.python-dev/` | Extracted Python headers when the system package is missing |
| `models/` | Downloaded Hugging Face checkpoints |
| `data/usage.sqlite` | Historical seats and revenue |
| `data/billing.duckdb` | Usage events, rate card, and dbt tables |
| `analytics/target/` | dbt build output and MetricFlow manifest |
| `results/*.json` | Live suite output per model |
| `vllm_*.log`, `vllm_*.pid` | Model server log and pid |
| `ui.log`, `ui.pid` | UI log and pid |
| `.env` | Machine-local settings and optional `HF_TOKEN` |
