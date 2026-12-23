"""Read results/*.json and write COMPARISON.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import COMPARE_ORDER, MODELS, RESULTS_DIR, ROOT

GROUPS = [
    "data",
    "forecast",
    "whatif",
    "missing_field",
    "transaction",
    "handoff",
    "topic_switch",
    "ambiguous",
    "wrong_tool",
    "metric_lookup",
    "ambiguous_metric",
    "unknown_metric",
    "definition",
    "number_fidelity",
    "tenant_isolation",
    "planted",
]


def _load() -> dict[str, dict]:
    loaded = {}
    if not RESULTS_DIR.exists():
        return loaded
    for path in RESULTS_DIR.glob("*.json"):
        loaded[path.stem] = json.loads(path.read_text())
    return loaded


def _group_rate(payload: dict, group: str) -> str:
    info = (payload.get("groups") or {}).get(group)
    if not info or not info.get("total"):
        return "—"
    return f"{info['passed']}/{info['total']}"


def _ask_rate(payload: dict) -> str:
    groups = payload.get("groups") or {}
    passed = total = 0
    for name in ("missing_field", "ambiguous", "ambiguous_metric"):
        info = groups.get(name) or {}
        passed += info.get("passed", 0)
        total += info.get("total", 0)
    if not total:
        return "—"
    return f"{passed}/{total}"


def main() -> None:
    loaded = _load()
    headers = [MODELS[name]["display_name"] for name in COMPARE_ORDER]
    lines = [
        "# Model comparison",
        "",
        "Weighting: correct routing and not inventing values first, then flakiness, then latency and VRAM.",
        "",
        "| | " + " | ".join(headers) + " |",
        "|---|---|---|---|",
    ]
    for group in GROUPS:
        row = [group.replace("_", " ")]
        for name in COMPARE_ORDER:
            payload = loaded.get(name)
            row.append(_group_rate(payload, group) if payload else "not run")
        lines.append("| " + " | ".join(row) + " |")

    extra_rows = [
        ("Asks instead of guessing (missing field + ambiguous groups)", lambda p: _ask_rate(p)),
        ("Flaky cases", lambda p: ", ".join(p.get("flaky") or []) or "none"),
        ("Median latency per request", lambda p: f"{p.get('latency_ms', {}).get('median'):.0f} ms" if p.get("latency_ms", {}).get("median") is not None else "—"),
        ("p95 latency per request", lambda p: f"{p.get('latency_ms', {}).get('p95'):.0f} ms" if p.get("latency_ms", {}).get("p95") is not None else "—"),
        ("VRAM used", lambda p: p.get("vram", "not recorded")),
        ("Parser or template problems needing a workaround", lambda p: p.get("parser_notes", "none recorded")),
    ]
    for label, getter in extra_rows:
        row = [label]
        for name in COMPARE_ORDER:
            payload = loaded.get(name)
            row.append(getter(payload) if payload else "not run")
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")

    lines.extend(["", "## Failures", ""])
    any_failure = False
    for name in COMPARE_ORDER:
        payload = loaded.get(name)
        lines.append(f"### {MODELS[name]['display_name']}")
        if not payload:
            lines.append("No results file. The live suite was not run for this model.")
            lines.append("")
            continue
        failures = [row for row in payload.get("runs") or [] if not row.get("passed")]
        if not failures:
            lines.append("No failures.")
            lines.append("")
            continue
        any_failure = True
        for row in failures:
            calls = row.get("tool_calls") or []
            actual = [
                {"name": call.get("name"), "arguments": call.get("arguments")}
                for call in calls
            ]
            lines.append(
                f"- `{row['id']}` run {row['run']}: {row.get('reason')}. "
                f"Message: {row.get('message')!r}. Actual tool calls: `{json.dumps(actual, default=str)}`. "
                f"Reply: {row.get('reply')!r}"
            )
        lines.append("")
    if not loaded:
        lines.append("No model results were available, so this comparison has no pass rates.")
    (ROOT / "COMPARISON.md").write_text("\n".join(lines) + "\n")
    print(f"Wrote {ROOT / 'COMPARISON.md'}")


if __name__ == "__main__":
    main()
