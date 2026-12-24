from router.explain_tool import explain_change
from router.semantic_tool import get_metric


def _run(**extra):
    return explain_change("billable_units", "2026-06", "customer", tenant_id="tenant_a", **extra)


def test_totals_match_governed_metric():
    out = _run()
    june = get_metric("billable_units", "2026-06", tenant_id="tenant_a")["rows"][0]["value"]
    assert out["total_current"] == june
    assert out["previous_period"] == {"start": "2026-05-01", "end": "2026-05-31"}
    assert out["total_change"] == out["total_current"] - out["total_previous"]


def test_tenant_isolation():
    out = _run(filters={"customer": "BetaOnly"})
    assert out["total_current"] == 0 and out["drivers"] == []


def test_rejects_non_additive_metric():
    assert "error" in explain_change("active_agents", "2026-06", "customer", tenant_id="tenant_a")
