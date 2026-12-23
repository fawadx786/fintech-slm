"""Compare MetricFlow or fallback metric queries to hand-written SQL."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from router.semantic_tool import get_metric, ground_truth_sql, resolve_time_range  # noqa: E402

CASES = [
    ("billable_units", "last_month", {}, []),
    ("billable_amount", "last_quarter", {"customer": "Acme"}, ["month"]),
    ("active_agents", "last_month", {}, []),
    ("avg_amount_per_agent", "last_month", {}, []),
    ("usage_growth_mom", "last_12_months", {}, ["month"]),
]


def _normalize_rows(rows):
    normalized = []
    for row in rows or []:
        item = {}
        for key, value in row.items():
            if key == "value":
                item[key] = round(float(value), 6) if value is not None else None
            else:
                item[key] = str(value)[:10] if value is not None else None
        normalized.append(item)
    return sorted(normalized, key=lambda item: json.dumps(item, sort_keys=True, default=str))


def main() -> None:
    lines = [
        "# Metric verification",
        "",
        "Each governed metric is queried through MetricFlow and compared with hand-written SQL against the priced fact table.",
        "",
    ]
    all_ok = True
    for metric, time_range, filters, group_by in CASES:
        tool = get_metric(metric, time_range, group_by=group_by, filters=filters, tenant_id="tenant_a")
        resolved = resolve_time_range(time_range)
        truth = ground_truth_sql(metric, "tenant_a", resolved["start"], resolved["end"], filters, group_by)
        ok = _normalize_rows(tool.get("rows") or []) == _normalize_rows(truth)
        all_ok = all_ok and ok
        lines.append(f"## {metric}")
        lines.append(f"- time_range: {resolved}")
        lines.append(f"- filters: {filters}")
        lines.append(f"- group_by: {group_by}")
        lines.append(f"- tool rows: {tool.get('rows')}")
        lines.append(f"- sql rows: {truth}")
        lines.append(f"- match: {ok}")
        lines.append("")
    lines.append("All metrics matched." if all_ok else "One or more metrics did not match.")
    out = Path(__file__).resolve().parent / "VERIFY.md"
    out.write_text("\n".join(lines) + "\n")
    print(out)
    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
