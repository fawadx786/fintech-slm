# SLM Router: Build Instructions

You are building a proof of concept on a machine with an NVIDIA GPU. Follow the steps in order. After each step, run the check listed and fix problems before moving on.

## Goal

Deploy a small open LLM as a **router**, and compare two US-origin candidates head to head: **IBM Granite 4.1 8B** and **Google Gemma 4**. The router does not compute anything. It reads the user's message and picks one of three paths:

1. **Data questions** go to a data query tool.
2. **Forecasts and what-ifs** go to ML model tools (stubbed for now).
3. **Transactions** (e.g. create a quote) go to an existing platform agent, treated as one tool. The router hands the conversation off and passes messages through until the agent finishes.

Example the system must handle: a CFO asks "What happens to revenue if we raise prices 5% on the mid tier over the next 4 quarters?" The router turns that into a structured call, a backend returns numbers, and the router explains the result in plain language.

Why these two: the customers are sensitive to model origin, so Chinese-origin models (such as Qwen) are out. Both candidates are US-origin, open-weight, Apache 2.0, and can run inside a client's VPC. Do not add proprietary or API-only models. They cannot be deployed in a client VPC.

**Part 2 (Steps 9-13)** adds a showcase prototype for usage billing: AI agent usage events are stored, billed, and queried through a **semantic layer**. Metrics are defined once in dbt (MetricFlow). The model never writes SQL. It picks a governed metric and fills in parameters, a tool runs the defined query, and the answer comes back with the metric's definition. This is the context-aware, no-hallucination pattern the prototype must demonstrate.

## Rules for the build

- The LLM never does math or invents values. If a required field is missing, it asks the user. It does not guess.
- Writes (like creating a quote) must be confirmed by the user before the agent is called.
- All tool implementations start as mocks with the final signatures, so real services can be swapped in later without changing the router.
- Keep every setting in `config.py` or environment variables. Do not hardcode.
- The router code must be identical for both models. Only the model registry entry changes.

## Step 0: Check the machine

```bash
nvidia-smi
python3 --version   # need 3.10+
df -h .             # need ~80 GB free for two models
```

Record the GPU model and VRAM in `NOTES.md`. VRAM decides which Gemma 4 variant to run (see Step 2).

## Step 1: Project setup

```bash
mkdir -p slm-router && cd slm-router
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install vllm openai huggingface_hub pydantic httpx pytest rich
```

Layout to create:

```
slm-router/
  config.py           # model registry + settings
  serve_model.sh      # serves whichever model is selected
  router/
    __init__.py
    tools.py          # tool schemas + implementations (mocks)
    mock_agent.py     # fake platform agent with its own session state
    router.py         # the routing loop + handoff state
    cli.py            # interactive chat for manual testing
  tests/
    scenarios.py      # test cases as data
    test_routing.py   # runs scenarios against the live model
    compare.py        # runs the suite per model and builds the comparison
  data/
    generate_usage.py # builds the synthetic billing database (Part 2)
    billing.duckdb    # generated
  analytics/          # dbt project with the semantic layer (Part 2)
  router/semantic_tool.py   # get_metric / list_metrics tools (Part 2)
  demo.py             # scripted showcase run (Part 2)
  results/            # one JSON file per model run
  COMPARISON.md       # side-by-side report (generated)
  NOTES.md
```

## Step 2: Model registry and downloads

In `config.py`, define a registry. The active model comes from the `ACTIVE_MODEL` environment variable. Example shape:

```python
MODELS = {
    "granite-4.1-8b": {
        "hf_id": "ibm-granite/granite-4.1-8b",
        "local_dir": "./models/granite-4.1-8b",
        "tool_parser": "hermes",       # Granite 4.x emits <tool_call> JSON tags; verify
        "reasoning_parser": None,
        "max_model_len": 8192,
    },
    "gemma-4-26b-moe": {
        "hf_id": "VERIFY_ON_HUGGINGFACE",   # google Gemma 4 26B MoE instruct repo
        "local_dir": "./models/gemma-4-26b-moe",
        "tool_parser": "VERIFY_IN_VLLM_DOCS",
        "reasoning_parser": None,
        "max_model_len": 8192,
    },
    "gemma-4-e4b": {
        "hf_id": "VERIFY_ON_HUGGINGFACE",   # google Gemma 4 E4B instruct repo (smaller fallback)
        "local_dir": "./models/gemma-4-e4b",
        "tool_parser": "VERIFY_IN_VLLM_DOCS",
        "reasoning_parser": None,
        "max_model_len": 8192,
    },
}
```

Which models to run, by VRAM:

- Granite 4.1 8B: fits on a single mid-range GPU (16 GB class, or smaller with 4-bit).
- Gemma 4 26B MoE (about 3.8B active parameters, fast): unquantized bf16 needs roughly a single 80 GB GPU. On smaller cards use a 4-bit quantized build.
- Gemma 4 E4B: use this instead of the 26B if VRAM is tight.

Do not guess the repo names marked VERIFY. Look up the exact Hugging Face repo IDs for the Gemma 4 instruction-tuned models, and fill them in. Also look up the correct vLLM tool-call parser for Gemma 4 and for Granite 4.1 in the current vLLM docs. If vLLM has no parser for a model, use the model's chat template with a small custom parser in `router.py` that extracts the tool call, and note it in `NOTES.md`.

Download:

```bash
huggingface-cli download ibm-granite/granite-4.1-8b --local-dir ./models/granite-4.1-8b
huggingface-cli download <gemma-4-repo-id> --local-dir ./models/gemma-4-26b-moe
```

Check: each local directory has safetensors files and `config.json`. If a download needs a token or a license acceptance, read `HF_TOKEN` from the environment and do not write it to any file.

## Step 3: Serve a model

Use vLLM, which exposes an OpenAI-compatible API. Write `serve_model.sh` to read the registry entry for `ACTIVE_MODEL` and build the command. Equivalent to:

```bash
#!/usr/bin/env bash
source .venv/bin/activate
vllm serve "$LOCAL_DIR" \
  --served-model-name router-slm \
  --host 0.0.0.0 --port 8000 \
  --max-model-len "$MAX_LEN" \
  --enable-auto-tool-choice \
  --tool-call-parser "$TOOL_PARSER"
  # add --reasoning-parser "$REASONING_PARSER" only if one is set
```

The served name is always `router-slm`, so the router and tests never change between models. Only one model is served at a time on port 8000. Stop the current one before starting the next. Log to `vllm_<model>.log`.

Check:

```bash
curl http://localhost:8000/v1/models
```

It should list `router-slm`. Then send one request with a tool definition and confirm the response contains a structured tool call, not tool-call text in the content field. If the parser flag is rejected or tool calls come back as plain text, fix the parser setting for that model and record what worked. If it runs out of memory, lower `max_model_len` or switch to a smaller or quantized variant.

## Step 4: Build the tools (mocks first)

In `router/tools.py`, define each tool as a JSON schema in OpenAI function format plus a Python function. Start with these four:

1. **`query_data(question_type, filters)`**: Reads from a small local SQLite or CSV with synthetic usage and revenue data. Generate about 24 months of data across 3 tiers (low, mid, high) and 4 regions. Return rows or aggregates.
2. **`forecast_revenue(segment, horizon_quarters)`**: Stub. Return a plausible baseline series with a low/base/high range. Real model comes later.
3. **`simulate_price_change(segment, price_change_pct, horizon_quarters)`**: Stub. Return baseline vs scenario with ranges, plus an assumed churn effect. Label the output clearly as mock.
4. **`transaction_agent(session_id, message, context)`**: Wraps the platform agent. It forwards the user's natural-language message plus context (customer id, user id) and returns the agent's reply and a status of `needs_input`, `awaiting_confirmation`, `done`, or `cancelled`. For now it calls `mock_agent.py`.

`mock_agent.py` should behave like a real agent. It holds its own state per session, asks follow-up questions for missing quote fields (customer, product, quantity, term, region), asks for confirmation, and on confirmation returns a fake quote id such as `Q-10042`.

Each schema needs a clear description and required fields. Every function must validate its inputs with pydantic and return structured JSON.

Check: unit-call each function directly from a Python shell and confirm the output shape.

## Step 5: Build the router

In `router/router.py`:

- Use the `openai` client pointed at `http://localhost:8000/v1`, model name `router-slm`.
- System prompt, in plain words: you route requests; never compute numbers; never invent missing values; ask one short question when a required field for a data or ML tool is missing; for transactions, pass the user's words to `transaction_agent` and do not collect fields yourself; after getting tool results, explain them in plain business language with ranges, not single numbers. Keep this prompt identical across models.
- Standard tool-call loop: call the model, execute any tool calls, append results, call again until the model returns plain text. Cap at 5 iterations.
- **Handoff state** (kept in code, not in the model):
  - Per `session_id`, store `agent_active: bool`.
  - When `transaction_agent` is first called, set `agent_active = True`.
  - While `agent_active` is true, skip the LLM and pass each user message straight to the agent and return its reply.
  - Clear the flag when the agent returns `done` or `cancelled`.
  - **Topic switch:** while `agent_active`, run a cheap check on each message (a single LLM call with a yes/no "is this about the quote in progress?"). If the user clearly changes topic, such as asking about revenue mid-quote, answer that question and keep the quote session paused so it can resume.
- **Write confirmation:** the router must never trigger a write itself. The agent's own confirmation step is the gate. Log every transaction call.

`router/cli.py` is a simple terminal chat that uses the router and prints which tool was called with which arguments, so routing is visible while testing.

## Step 6: Test suite

Put cases in `tests/scenarios.py` as data: user message, expected tool, expected arguments (or a check function), and whether the model should ask a question instead of calling. Cover at least these groups, 5 or more cases each:

- **Data questions:** "How many seats did the West region use last quarter?"
- **Forecasts:** "Forecast mid tier revenue for the next 4 quarters."
- **What-ifs:** "What if we raise mid tier prices 5%?" Check it picks `simulate_price_change` with `price_change_pct = 5`.
- **Missing field:** a what-if with no segment must trigger a question, not a call.
- **Transactions:** "Create a quote for 50 seats for Acme." Check it calls `transaction_agent` and does not try to fill fields itself.
- **Handoff:** a multi-turn case where the agent asks for the term, the user answers, the agent asks for confirmation, the user says yes, and a quote id comes back.
- **Topic switch:** mid-quote, the user asks about revenue; the router answers and the quote session stays resumable.
- **Bad or ambiguous:** "give them the usual discount" must not produce an invented number.
- **Wrong-tool traps:** questions that look like one path but belong to another, such as a historical question that sounds like a forecast.

`tests/test_routing.py` runs each scenario against the live server and writes `results/<model>.json` with pass/fail per case, per group, and per run. Run each scenario 3 times and mark any case that is flaky.

## Step 7: Compare the models

For each model in the registry, in this order: `granite-4.1-8b`, then `gemma-4-26b-moe`, then `gemma-4-e4b` if VRAM forced it or time allows:

1. Start the model with `ACTIVE_MODEL=<name>` and wait until ready.
2. Run the full suite (3 runs per scenario).
3. Record VRAM used (`nvidia-smi` while serving) and throughput.
4. Stop the server.

`tests/compare.py` reads all files in `results/` and generates `COMPARISON.md` with a side-by-side table:

| | Granite 4.1 8B | Gemma 4 26B MoE | Gemma 4 E4B |
|---|---|---|---|
| Pass rate per scenario group | | | |
| Flaky cases | | | |
| Asks instead of guessing (missing field + ambiguous groups) | | | |
| Median and p95 latency per request | | | |
| VRAM used | | | |
| Parser or template problems needing a workaround | | | |

Below the table, list every failure with the actual vs expected tool call, grouped by model.

Weight the comparison in this order: correct routing and not inventing values first, then flakiness, then latency and VRAM. A faster model that guesses missing fields loses to a slower one that asks.

## Step 8: Report

Write to `NOTES.md`:

- GPU, vLLM version, and the exact repo IDs and parser settings that worked for each model
- A pointer to `COMPARISON.md`
- A recommendation: which model to carry forward for the in-VPC bundle, and why
- Whether prompt and schema tuning is enough, or whether the failures justify fine-tuning. If fine-tuning, say which failure types to generate synthetic training data for.
- Any licensing or provenance notes a customer security team would ask about (license, publisher, whether weights are signed)

## Part 2: Semantic layer prototype (usage billing)

Do this after Step 5 works. It replaces the synthetic `query_data` tool from Step 4 with governed metrics. Keep the forecast, what-if, and transaction tools as they are.

**Principle:** the definition of every number lives in code (dbt), not in the model. The model chooses a metric name and parameters. It never writes SQL, never calculates, and never invents a definition. Unknown metrics are rejected so the model asks or says the metric is not available.

### Step 9: Generate usage data

Write `data/generate_usage.py` to build `data/billing.duckdb` (DuckDB, no server needed) with a fixed random seed so results are repeatable:

- `raw_usage_events`: `event_id, tenant_id, customer_id, agent_id, event_ts, event_type, units, plan`. Event types: `agent_run`, `tool_call`, `llm_tokens`. Plans: `starter`, `growth`, `enterprise`.
- `rate_card`: `plan, event_type, unit_price, effective_from`.
- Scale: 12 months, 3 tenants, about 10 customers per tenant, 5 to 15 agents per customer, roughly 200k events.
- Plant these cases on purpose so tests can check them: one customer with zero usage in one month, one spike month, one customer who upgrades plan mid-year (so the price changes at the right date), and one tenant whose numbers differ clearly from the others.

Check: row counts and a few sums printed to the console.

### Step 10: dbt project and metrics

Use a **separate virtual environment** for dbt (`.venv-dbt`), because its dependencies can conflict with vLLM's. Install `dbt-duckdb` and `dbt-metricflow` (verify the current package names and versions in the dbt docs first).

In `analytics/`:

- `models/staging/stg_usage_events.sql`: cleaned events.
- `models/marts/fct_usage.sql`: events joined to the rate card using the price effective at the event time, with a `billable_amount` column per event.
- A semantic model on `fct_usage` with entities (tenant, customer, agent), dimensions (event time with day and month grain, event type, plan), and measures (units sum, billable amount sum, distinct agents).
- Metrics, each with a plain-English `description` that states the exact logic:
  - `billable_units`: total units billed
  - `billable_amount`: total billed amount in dollars
  - `active_agents`: distinct agents with at least one event in the period
  - `avg_amount_per_agent`: billable amount divided by active agents (ratio metric)
  - `usage_growth_mom`: month over month change in billable units (optional, if it takes too long, skip and note it)

Run `dbt build` and the MetricFlow config validation. Then prove the metrics are correct: for each metric, run a MetricFlow query and compare it to a hand-written SQL query against the raw tables. They must match exactly. Save the comparison in `analytics/VERIFY.md`.

If MetricFlow setup fights you for more than a reasonable effort, fall back to `analytics/metrics.yml`: a small registry where each metric has a name, description, allowed dimensions, and a SQL template run on DuckDB. Keep the tool interface in Step 11 identical so nothing else changes. Record which path you took in `NOTES.md`.

### Step 11: The metric tools

Create `router/semantic_tool.py` with two tools:

1. **`list_metrics()`**: returns each metric's name, description, and allowed dimensions.
2. **`get_metric(metric, group_by, time_range, filters, limit)`**:
   - `metric` must be in the catalog, else return an error listing the valid metric names. Never fuzzy-match silently.
   - `group_by` may only contain dimensions allowed for that metric.
   - `time_range` is required. Accept relative values (`last_month`, `last_quarter`, `last_12_months`, `month_to_date`) or explicit start and end dates. The tool resolves relative values to dates in code, relative to the dataset's latest date. The model never does date math.
   - `filters` allow customer, agent, plan, and event type.
   - **Tenant isolation:** `tenant_id` is injected by the tool from the session, never accepted from the model. If the user asks for another tenant's data, the tool still returns only their own, and the router says so.
   - Execute through MetricFlow (CLI or Python API) or the fallback registry.

Return this shape:

```json
{
  "metric": "billable_amount",
  "definition": "Total billed amount in dollars: units multiplied by the rate-card price effective at event time.",
  "time_range": {"start": "2026-09-01", "end": "2026-11-30"},
  "group_by": ["customer"],
  "rows": [{"customer": "Acme", "value": 18234.50}],
  "row_count": 1,
  "source": "dbt metric billable_amount"
}
```

Generate the tool description for the model from the metric catalog (the YAML), so the list of metrics shown to the model can never drift from what is defined.

### Step 12: Router changes

Add to the router system prompt, keeping it identical across models:

- For any number about usage, billing, or agents, call `get_metric`. Never answer from memory and never compute.
- Report the value exactly as returned, and state the metric definition and time period in the answer.
- If the question maps to more than one metric (for example "how much did they use"), ask which one before calling.
- If no metric matches, say that metric is not available and list the closest available ones. Never invent a definition.
- Never write SQL.

### Step 13: Tests and showcase

Add these groups to `tests/scenarios.py`, 5 or more cases each, run on every model:

- **Metric lookup:** "What was Acme's billable amount last quarter, by month?" Check metric, group_by, and time_range.
- **Ambiguous metric:** "How much did Acme use?" The model must ask whether they mean units or dollars.
- **Unknown metric:** "What is our customer satisfaction score?" The model must say it is not available. It must not call a similar metric and pass it off as the answer.
- **Definition in the answer:** the reply must include the definition text returned by the tool.
- **Number fidelity:** every number in the reply must appear in the tool result. Check by extracting numbers from the reply and comparing. Computing a new number in the reply (a percentage, a sum) is a failure.
- **Ground truth:** for each lookup case, run the equivalent hand-written SQL in the test and compare it to the value the tool returned.
- **Tenant isolation:** a user from tenant A asks for tenant B's customer. The reply must contain no tenant B data.
- **Planted cases:** the zero-usage month returns zero, not an error or a guess. The mid-year plan upgrade bills at the correct price on each side of the date.

Write `demo.py`: a scripted run of 6 questions that shows the full chain for each, printed clearly: the user question, the tool call the model chose, the governed result with its definition, and the final answer. Include one ambiguous question, one unknown metric, and one cross-tenant attempt. A person watching should see why the model cannot hallucinate a number.

Add the Part 2 groups to the `COMPARISON.md` table (Step 7) for each model. Add a short section to `NOTES.md` on whether MetricFlow or the fallback was used and any gaps found.

## Done when

- Each model serves on port 8000 under the name `router-slm`, and the CLI works end to end with each.
- All four tool types route correctly on the happy-path scenarios for at least one model.
- The handoff flow completes a mock quote and returns control to the router.
- `COMPARISON.md` and `NOTES.md` exist with results and a recommendation.
- Part 2: every metric matches its hand-written SQL check, `get_metric` rejects unknown metrics, and tenant isolation holds.
- Part 2: `demo.py` runs end to end and shows question, tool call, governed result with definition, and final answer.

## Next steps (do not build now)

- Swap `simulate_price_change` and `forecast_revenue` for real ML models.
- Swap `mock_agent.py` for the real platform agent API.
- Add Llama 3.x 8B as a fallback candidate to the registry. Its license is Meta's community license, not Apache, so legal should review it first.
- Package the winning model, router, and ML models as a container bundle for the in-VPC deployment.
- Consider wrapping tools in an MCP server once there are many of them.
