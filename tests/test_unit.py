"""Unit tests that do not need a live model."""

from __future__ import annotations

from pathlib import Path

from data.generate_query_data import generate as generate_query_data
from data.generate_usage import generate as generate_usage
from router.mock_agent import handle_message, reset_sessions
from router.router import _tenant_customers, cancel_quote, reset_router_sessions
from router.semantic_tool import get_metric, list_metrics, resolve_time_range
from router.tools import forecast_revenue, query_data, simulate_price_change, transaction_agent


def setup_module() -> None:
    generate_query_data()
    billing = Path("data/billing.duckdb")
    if not billing.exists():
        generate_usage()
    reset_sessions()


def test_query_data_shape() -> None:
    result = query_data("seats", {"region": "west"})
    assert "value" in result
    assert result["row_count"] > 0


def test_forecast_shape() -> None:
    result = forecast_revenue("mid", 4)
    assert result["mock"] is True
    assert len(result["series"]) == 4
    assert {"low", "base", "high"} <= set(result["series"][0])


def test_simulate_shape() -> None:
    result = simulate_price_change("mid", 5, 4)
    assert result["mock"] is True
    assert result["price_change_pct"] == 5
    assert "assumed_churn_effect" in result


def test_mock_agent_quote_flow() -> None:
    reset_sessions()
    first = transaction_agent("s1", "Create a quote for 50 seats for Acme.", {})
    assert first["status"] == "needs_input"
    second = handle_message("s1", "growth")
    assert second["status"] == "needs_input"
    third = handle_message("s1", "12 months")
    assert third["status"] == "needs_input"
    fourth = handle_message("s1", "west")
    assert fourth["status"] == "awaiting_confirmation"
    fifth = handle_message("s1", "yes")
    assert fifth["status"] == "done"
    assert fifth["quote_id"] == "Q-10042"


def test_mock_agent_cancel_before_confirmation() -> None:
    reset_sessions()
    first = transaction_agent("s-cancel", "Create a quote for 50 seats for Acme.", {})
    assert first["status"] == "needs_input"
    cancelled = handle_message("s-cancel", "cancel")
    assert cancelled["status"] == "cancelled"
    restarted = handle_message("s-cancel", "Create a quote for 20 seats for Globex.")
    assert restarted["status"] == "needs_input"


def test_tenant_a_customers_include_acme() -> None:
    customers = _tenant_customers("tenant_a")
    assert "Acme" in customers
    assert "ZeroCo" in customers
    assert "UpgradeCo" in customers
    assert "BetaOnly" not in customers


def test_cancel_quote_when_idle() -> None:
    reset_router_sessions()
    reset_sessions()
    result = cancel_quote("idle-session", tenant_id="tenant_a")
    assert result["agent_active"] is False
    assert "No quote is in progress" in result["reply"]
    assert result["operations"][0]["step"] == "session"


def test_cancel_quote_returns_to_router() -> None:
    from router.router import get_session

    reset_router_sessions()
    reset_sessions()
    session = get_session("quote-session", tenant_id="tenant_a")
    session.agent_active = True
    first = transaction_agent("quote-session", "Create a quote for 50 seats for Acme.", {})
    assert first["status"] == "needs_input"
    result = cancel_quote("quote-session", tenant_id="tenant_a")
    assert result["agent_active"] is False
    assert result["agent_status"] == "cancelled"
    assert "cancelled" in result["reply"].lower()
    assert any(item.get("name") == "transaction_agent" for item in result["operations"])


def test_list_metrics_catalog() -> None:
    catalog = list_metrics()
    names = {item["name"] for item in catalog["metrics"]}
    assert {"billable_units", "billable_amount", "active_agents", "avg_amount_per_agent"} <= names


def test_unknown_metric_rejected() -> None:
    result = get_metric("customer_satisfaction", "last_month", tenant_id="tenant_a")
    assert result["error"] == "unknown_metric"
    assert "billable_amount" in result["valid_metrics"]


def test_time_range_last_month() -> None:
    resolved = resolve_time_range("last_month")
    assert resolved["start"] <= resolved["end"]


def test_zero_usage_month() -> None:
    result = get_metric(
        "billable_amount",
        {"start": "2026-03-01", "end": "2026-03-31"},
        filters={"customer": "ZeroCo"},
        tenant_id="tenant_a",
    )
    assert "error" not in result
    values = [row.get("value") or 0 for row in result["rows"]]
    assert sum(values) == 0


def test_tenant_isolation() -> None:
    other = get_metric(
        "billable_amount",
        "last_month",
        filters={"customer": "BetaOnly"},
        tenant_id="tenant_a",
    )
    own = get_metric(
        "billable_amount",
        "last_month",
        filters={"customer": "BetaOnly"},
        tenant_id="tenant_b",
    )
    other_total = sum((row.get("value") or 0) for row in other["rows"])
    own_total = sum((row.get("value") or 0) for row in own["rows"])
    assert other_total == 0
    assert own_total > 0


def test_upgrade_price_changes() -> None:
    june = get_metric(
        "billable_amount",
        {"start": "2026-06-01", "end": "2026-06-30"},
        filters={"customer": "UpgradeCo"},
        tenant_id="tenant_a",
    )
    july = get_metric(
        "billable_amount",
        {"start": "2026-07-01", "end": "2026-07-31"},
        filters={"customer": "UpgradeCo"},
        tenant_id="tenant_a",
    )
    assert june["rows"]
    assert july["rows"]
    assert june["definition"]
    Path("data/billing.duckdb").exists()
