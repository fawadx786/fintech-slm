# Tools and metrics

The model sees tool schemas. The router runs the matching Python function. Real services can replace the mocks later without changing the router loop.

## Tool list

### `query_data`

Reads historical seats or revenue from `data/usage.sqlite`.

The model chooses:

- `question_type`: `seats`, `revenue`, or `usage_rows`
- optional filters: `tier`, `region`, `month`, `start_month`, `end_month`

This is a database query. It is not a forecasting model.

### `list_metrics`

Returns the governed metric catalog: name, definition, and allowed dimensions.

The catalog is loaded from the dbt YAML so the list shown to the model stays aligned with the semantic layer.

### `get_metric`

Runs one governed metric.

The model chooses:

- metric name
- time range
- optional `group_by`
- optional filters: customer, agent, plan, event type

The tool:

- rejects unknown metric names and lists the valid ones
- rejects dimensions that the metric does not allow
- resolves relative dates such as `last_month` in code
- injects `tenant_id` from the session
- ignores any tenant value the model tries to supply
- runs MetricFlow, or the fallback SQL registry if MetricFlow is unavailable

The result includes the metric definition and the resolved dates. The model is instructed to copy the returned value and quote the definition.

### `forecast_revenue`

Mock forecast. There is no trained forecasting model in this prototype.

The model must supply the pricing tier. The tool returns a fixed low/base/high series.

### `simulate_price_change`

Mock what-if. The tool applies a mock forecast and an assumed volume change. The model must supply the tier and the price-change percent.

### `transaction_agent`

Hands the conversation to the mock quote agent. The router injects `session_id` and session context. The mock agent collects quote fields, asks for confirmation, and returns `Q-10042` when the quote is created.

## dbt metrics

Defined in `analytics/models/marts/fct_usage.yml`:

| Metric | Meaning |
|---|---|
| `billable_units` | Sum of usage event units in the period |
| `billable_amount` | Units times the rate-card price effective at event time |
| `active_agents` | Distinct agents with at least one event in the period |
| `avg_amount_per_agent` | Billable amount divided by active agents |
| `usage_growth_mom` | Month-over-month change in billable units |

`analytics/VERIFY.md` compares each MetricFlow result with hand-written SQL.

## Tenant isolation

Tenants in the synthetic billing data:

- `tenant_a`: customers include Acme, ZeroCo, UpgradeCo
- `tenant_b`: includes BetaOnly
- `tenant_c`: outlier tenant

Customer names are not tenants. A tenant A user asking about Acme is a same-tenant request.

If a tenant A user asks for BetaOnly, `get_metric` still filters to tenant A. The reply must not contain tenant B values.

## What the model is not allowed to do

- Write SQL
- Invent a metric that is not in the catalog
- Guess a missing forecast tier, horizon, or price change
- Compute a new number that the tool did not return
- Choose the tenant

If a required field is missing, the model should ask.
