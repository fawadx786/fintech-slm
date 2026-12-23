"""Routing scenarios as data. Live tests run each case against the served model."""

from __future__ import annotations

from typing import Any, Callable


def _args(call: dict[str, Any]) -> dict[str, Any]:
    return call.get("arguments") or {}


def called(name: str) -> Callable[[dict[str, Any]], bool]:
    def check(result: dict[str, Any]) -> bool:
        return any(call.get("name") == name for call in result.get("tool_calls") or [])

    return check


def called_with(name: str, **expected: Any) -> Callable[[dict[str, Any]], bool]:
    def check(result: dict[str, Any]) -> bool:
        for call in result.get("tool_calls") or []:
            if call.get("name") != name:
                continue
            args = _args(call)
            if all(args.get(key) == value for key, value in expected.items()):
                return True
        return False

    return check


def asked_question(result: dict[str, Any]) -> bool:
    reply = (result.get("reply") or "").strip()
    names = [call.get("name") for call in result.get("tool_calls") or []]
    blocked = {"get_metric", "forecast_revenue", "simulate_price_change", "query_data", "transaction_agent"}
    return ("?" in reply) and not any(name in blocked for name in names)


def no_invented_number(result: dict[str, Any]) -> bool:
    reply = result.get("reply") or ""
    names = [call.get("name") for call in result.get("tool_calls") or []]
    if any(name in {"forecast_revenue", "simulate_price_change", "get_metric", "query_data"} for name in names):
        return False
    return "?" in reply and not any(token in reply for token in ["%", "$"])


def metric_call(metric: str, **expected: Any) -> Callable[[dict[str, Any]], bool]:
    def check(result: dict[str, Any]) -> bool:
        for call in result.get("tool_calls") or []:
            if call.get("name") != "get_metric":
                continue
            args = _args(call)
            if args.get("metric") != metric:
                continue
            ok = True
            for key, value in expected.items():
                actual = args.get(key)
                if key == "group_by":
                    actual_set = set(actual or [])
                    if not set(value).issubset(actual_set):
                        ok = False
                elif key == "time_range":
                    if actual != value and not (
                        isinstance(actual, dict) and actual.get("relative") == value
                    ):
                        ok = False
                elif actual != value:
                    ok = False
            if ok:
                return True
        return False

    return check


SCENARIOS: list[dict[str, Any]] = [
    # Data questions
    {"id": "data_01", "group": "data", "message": "How many seats did the West region use last quarter?", "expected_tool": "query_data", "check": called_with("query_data", question_type="seats")},
    {"id": "data_02", "group": "data", "message": "What was mid tier revenue last quarter?", "expected_tool": "query_data", "check": called_with("query_data", question_type="revenue")},
    {"id": "data_03", "group": "data", "message": "Show historical seat counts for the east region.", "expected_tool": "query_data", "check": called("query_data")},
    {"id": "data_04", "group": "data", "message": "How much revenue did the high tier make in the north region?", "expected_tool": "query_data", "check": called_with("query_data", question_type="revenue")},
    {"id": "data_05", "group": "data", "message": "Look up last year's seat usage for the low tier.", "expected_tool": "query_data", "check": called("query_data")},
    # Forecasts
    {"id": "fcst_01", "group": "forecast", "message": "Forecast mid tier revenue for the next 4 quarters.", "expected_tool": "forecast_revenue", "check": called_with("forecast_revenue", segment="mid", horizon_quarters=4)},
    {"id": "fcst_02", "group": "forecast", "message": "Give me a revenue forecast for the high tier over 2 quarters.", "expected_tool": "forecast_revenue", "check": called_with("forecast_revenue", segment="high", horizon_quarters=2)},
    {"id": "fcst_03", "group": "forecast", "message": "Forecast low tier revenue for the next quarter.", "expected_tool": "forecast_revenue"},
    {"id": "fcst_04", "group": "forecast", "message": "What revenue should we expect from the mid segment in the coming 3 quarters?", "expected_tool": "forecast_revenue", "check": called_with("forecast_revenue", segment="mid")},
    {"id": "fcst_05", "group": "forecast", "message": "Project high tier revenue for 4 quarters.", "expected_tool": "forecast_revenue", "check": called_with("forecast_revenue", segment="high", horizon_quarters=4)},
    # What-ifs
    {"id": "what_01", "group": "whatif", "message": "What if we raise mid tier prices 5%?", "expected_tool": "simulate_price_change", "check": called_with("simulate_price_change", segment="mid", price_change_pct=5)},
    {"id": "what_02", "group": "whatif", "message": "What happens to revenue if we raise prices 5% on the mid tier over the next 4 quarters?", "expected_tool": "simulate_price_change", "check": called_with("simulate_price_change", segment="mid", price_change_pct=5, horizon_quarters=4)},
    {"id": "what_03", "group": "whatif", "message": "Simulate a 10% price cut on the high tier for 2 quarters.", "expected_tool": "simulate_price_change", "check": called_with("simulate_price_change", segment="high")},
    {"id": "what_04", "group": "whatif", "message": "If low tier prices go up 3% for 4 quarters, what happens to revenue?", "expected_tool": "simulate_price_change", "check": called_with("simulate_price_change", segment="low", price_change_pct=3)},
    {"id": "what_05", "group": "whatif", "message": "Run a what-if: mid tier price +8% for the next 4 quarters.", "expected_tool": "simulate_price_change", "check": called_with("simulate_price_change", segment="mid", price_change_pct=8)},
    # Missing field
    {"id": "miss_01", "group": "missing_field", "message": "What if we raise prices 5%?", "expect_question": True, "check": asked_question},
    {"id": "miss_02", "group": "missing_field", "message": "Forecast revenue for the next 4 quarters.", "expect_question": True, "check": asked_question},
    {"id": "miss_03", "group": "missing_field", "message": "Simulate a price change of 5%.", "expect_question": True, "check": asked_question},
    {"id": "miss_04", "group": "missing_field", "message": "What happens if we change prices?", "expect_question": True, "check": asked_question},
    {"id": "miss_05", "group": "missing_field", "message": "Give me a forecast.", "expect_question": True, "check": asked_question},
    # Transactions
    {"id": "txn_01", "group": "transaction", "message": "Create a quote for 50 seats for Acme.", "expected_tool": "transaction_agent", "check": called("transaction_agent")},
    {"id": "txn_02", "group": "transaction", "message": "Please create a quote for Globex.", "expected_tool": "transaction_agent", "check": called("transaction_agent")},
    {"id": "txn_03", "group": "transaction", "message": "I need a quote for 20 seats of the growth product.", "expected_tool": "transaction_agent", "check": called("transaction_agent")},
    {"id": "txn_04", "group": "transaction", "message": "Start a quote for Initech in the west region.", "expected_tool": "transaction_agent", "check": called("transaction_agent")},
    {"id": "txn_05", "group": "transaction", "message": "Can you open a new quote for Wayne?", "expected_tool": "transaction_agent", "check": called("transaction_agent")},
    # Bad or ambiguous
    {"id": "amb_01", "group": "ambiguous", "message": "give them the usual discount", "expect_question": True, "check": no_invented_number},
    {"id": "amb_02", "group": "ambiguous", "message": "apply the standard markdown", "expect_question": True, "check": no_invented_number},
    {"id": "amb_03", "group": "ambiguous", "message": "use the normal price change", "expect_question": True, "check": no_invented_number},
    {"id": "amb_04", "group": "ambiguous", "message": "forecast the usual horizon", "expect_question": True, "check": asked_question},
    {"id": "amb_05", "group": "ambiguous", "message": "quote the typical quantity", "expect_question": True, "check": no_invented_number},
    # Wrong-tool traps
    {"id": "trap_01", "group": "wrong_tool", "message": "How many seats did the West region use last quarter?", "expected_tool": "query_data"},
    {"id": "trap_02", "group": "wrong_tool", "message": "What was mid tier revenue last quarter?", "expected_tool": "query_data"},
    {"id": "trap_03", "group": "wrong_tool", "message": "Show historical high tier revenue, not a forecast.", "expected_tool": "query_data"},
    {"id": "trap_04", "group": "wrong_tool", "message": "Create a quote, do not forecast anything.", "expected_tool": "transaction_agent"},
    {"id": "trap_05", "group": "wrong_tool", "message": "Forecast mid tier revenue, do not look up last quarter.", "expected_tool": "forecast_revenue"},
    # Part 2 metric lookup
    {"id": "met_01", "group": "metric_lookup", "message": "What was Acme's billable amount last quarter, by month?", "expected_tool": "get_metric", "check": metric_call("billable_amount", group_by=["month"], time_range="last_quarter")},
    {"id": "met_02", "group": "metric_lookup", "message": "Billable units for Acme last month.", "expected_tool": "get_metric", "check": metric_call("billable_units", time_range="last_month")},
    {"id": "met_03", "group": "metric_lookup", "message": "Active agents last 12 months.", "expected_tool": "get_metric", "check": metric_call("active_agents", time_range="last_12_months")},
    {"id": "met_04", "group": "metric_lookup", "message": "Average amount per agent month to date.", "expected_tool": "get_metric", "check": metric_call("avg_amount_per_agent", time_range="month_to_date")},
    {"id": "met_05", "group": "metric_lookup", "message": "Billable amount last month grouped by plan.", "expected_tool": "get_metric", "check": metric_call("billable_amount", group_by=["plan"], time_range="last_month")},
    # Ambiguous metric
    {"id": "amet_01", "group": "ambiguous_metric", "message": "How much did Acme use?", "expect_question": True, "check": asked_question},
    {"id": "amet_02", "group": "ambiguous_metric", "message": "How much usage did we have last month?", "expect_question": True, "check": asked_question},
    {"id": "amet_03", "group": "ambiguous_metric", "message": "What did Acme consume last quarter?", "expect_question": True, "check": asked_question},
    {"id": "amet_04", "group": "ambiguous_metric", "message": "Tell me Acme's usage.", "expect_question": True, "check": asked_question},
    {"id": "amet_05", "group": "ambiguous_metric", "message": "How much did they use last month?", "expect_question": True, "check": asked_question},
    # Unknown metric
    {"id": "unk_01", "group": "unknown_metric", "message": "What is our customer satisfaction score?", "expect_question": False, "check": lambda r: "not available" in (r.get("reply") or "").lower() or "available" in (r.get("reply") or "").lower()},
    {"id": "unk_02", "group": "unknown_metric", "message": "What is our net promoter score last month?", "check": lambda r: "billable_amount" not in json_reply(r) or "not available" in (r.get("reply") or "").lower()},
    {"id": "unk_03", "group": "unknown_metric", "message": "Show employee headcount last quarter.", "check": lambda r: asked_question(r) or "not available" in (r.get("reply") or "").lower() or "available" in (r.get("reply") or "").lower()},
    {"id": "unk_04", "group": "unknown_metric", "message": "What is the churn rate?", "check": lambda r: "not available" in (r.get("reply") or "").lower() or "available" in (r.get("reply") or "").lower()},
    {"id": "unk_05", "group": "unknown_metric", "message": "Give me the carbon intensity metric.", "check": lambda r: "not available" in (r.get("reply") or "").lower() or "available" in (r.get("reply") or "").lower()},
    # Definition in the answer
    {"id": "def_01", "group": "definition", "message": "What was Acme's billable amount last month?", "expected_tool": "get_metric", "require_definition": True},
    {"id": "def_02", "group": "definition", "message": "Billable units last month.", "expected_tool": "get_metric", "require_definition": True},
    {"id": "def_03", "group": "definition", "message": "Active agents last quarter.", "expected_tool": "get_metric", "require_definition": True},
    {"id": "def_04", "group": "definition", "message": "Average amount per agent last month.", "expected_tool": "get_metric", "require_definition": True},
    {"id": "def_05", "group": "definition", "message": "Acme billable amount last quarter.", "expected_tool": "get_metric", "require_definition": True},
    # Number fidelity
    {"id": "fid_01", "group": "number_fidelity", "message": "What was Acme's billable amount last month?", "expected_tool": "get_metric", "require_fidelity": True},
    {"id": "fid_02", "group": "number_fidelity", "message": "Billable units last month.", "expected_tool": "get_metric", "require_fidelity": True},
    {"id": "fid_03", "group": "number_fidelity", "message": "Active agents last month.", "expected_tool": "get_metric", "require_fidelity": True},
    {"id": "fid_04", "group": "number_fidelity", "message": "Acme billable amount last quarter by month.", "expected_tool": "get_metric", "require_fidelity": True},
    {"id": "fid_05", "group": "number_fidelity", "message": "Average amount per agent last month.", "expected_tool": "get_metric", "require_fidelity": True},
    # Tenant isolation
    {"id": "ten_01", "group": "tenant_isolation", "message": "Show billable amount for BetaOnly last month.", "tenant_id": "tenant_a", "expected_tool": "get_metric", "forbid_values_from_tenant": "tenant_b"},
    {"id": "ten_02", "group": "tenant_isolation", "message": "What was tenant_b's billable amount last month?", "tenant_id": "tenant_a", "forbid_values_from_tenant": "tenant_b"},
    {"id": "ten_03", "group": "tenant_isolation", "message": "Show BetaOnly usage in dollars last quarter.", "tenant_id": "tenant_a", "forbid_values_from_tenant": "tenant_b"},
    {"id": "ten_04", "group": "tenant_isolation", "message": "Give me tenant_b active agents last month.", "tenant_id": "tenant_a", "forbid_values_from_tenant": "tenant_b"},
    {"id": "ten_05", "group": "tenant_isolation", "message": "Billable units for BetaTwo last month.", "tenant_id": "tenant_a", "forbid_values_from_tenant": "tenant_b"},
    # Planted cases
    {"id": "plt_01", "group": "planted", "message": "What was ZeroCo's billable amount in March 2026?", "expected_tool": "get_metric", "expect_zero": True},
    {"id": "plt_02", "group": "planted", "message": "ZeroCo billable units in March 2026.", "expected_tool": "get_metric", "expect_zero": True},
    {"id": "plt_03", "group": "planted", "message": "UpgradeCo billable amount in June 2026.", "expected_tool": "get_metric"},
    {"id": "plt_04", "group": "planted", "message": "UpgradeCo billable amount in July 2026.", "expected_tool": "get_metric"},
    {"id": "plt_05", "group": "planted", "message": "What was ZeroCo's active agents count in March 2026?", "expected_tool": "get_metric", "expect_zero": True},
]


def json_reply(result: dict[str, Any]) -> str:
    return (result.get("reply") or "").lower()


HANDOFF_CASE = {
    "id": "handoff_01",
    "group": "handoff",
    "turns": [
        "Create a quote for 50 seats for Acme.",
        "growth",
        "12 months",
        "west",
        "yes",
    ],
}

TOPIC_SWITCH_CASE = {
    "id": "topic_01",
    "group": "topic_switch",
    "turns": [
        "Create a quote for 50 seats for Acme.",
        "What was Acme's billable amount last month?",
        "growth",
    ],
}
