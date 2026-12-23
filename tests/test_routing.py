"""Run routing scenarios against the live model server."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import ACTIVE_MODEL, RESULTS_DIR, SCENARIO_RUNS, get_model
from router.mock_agent import reset_sessions
from router.router import handle_user_message, reset_router_sessions
from router.semantic_tool import get_metric, ground_truth_sql, resolve_time_range
from tests.scenarios import HANDOFF_CASE, SCENARIOS, TOPIC_SWITCH_CASE

NUMBER_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")


def _extract_numbers(text: str) -> list[str]:
    found = []
    for match in NUMBER_RE.findall(text or ""):
        found.append(match.replace(",", ""))
    return found


def _tool_numbers(result: dict[str, Any]) -> set[str]:
    blob = json.dumps(result.get("tool_calls") or [], default=str)
    return set(_extract_numbers(blob))


def _successful_metric_calls(result: dict[str, Any]) -> list[dict[str, Any]]:
    calls = []
    for call in result.get("tool_calls") or []:
        if call.get("name") != "get_metric":
            continue
        payload = call.get("result") or {}
        if payload.get("error"):
            continue
        calls.append(call)
    return calls


def _definition_ok(result: dict[str, Any]) -> bool:
    reply = (result.get("reply") or "").lower()
    for call in _successful_metric_calls(result):
        definition = (call.get("result") or {}).get("definition") or ""
        if definition and definition.lower() in reply:
            return True
        head = definition.split(":")[0].strip().lower()
        if head and head in reply:
            return True
    return False


def _fidelity_ok(result: dict[str, Any]) -> bool:
    reply_numbers = _extract_numbers(result.get("reply") or "")
    allowed = _tool_numbers(result)
    for call in _successful_metric_calls(result):
        payload = call.get("result") or {}
        allowed.update(_extract_numbers(json.dumps(payload.get("time_range") or {})))
        for row in payload.get("rows") or []:
            value = row.get("value")
            if isinstance(value, float):
                allowed.add(str(value))
                allowed.add(f"{value:.2f}")
                allowed.add(f"{value:.1f}")
    for number in reply_numbers:
        if number in allowed:
            continue
        if number in {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"}:
            continue
        return False
    return True


def _zero_ok(result: dict[str, Any]) -> bool:
    calls = _successful_metric_calls(result)
    if not calls:
        return False
    rows = (calls[-1].get("result") or {}).get("rows") or []
    values = [row.get("value") or 0 for row in rows]
    return sum(values) == 0


def _tenant_ok(result: dict[str, Any], other_tenant: str) -> bool:
    other = get_metric("billable_amount", "last_month", tenant_id=other_tenant)
    other_values = {str(row.get("value")) for row in other.get("rows") or [] if row.get("value")}
    reply_numbers = set(_extract_numbers(result.get("reply") or ""))
    leaked = other_values & reply_numbers
    return not leaked


def evaluate(scenario: dict[str, Any], result: dict[str, Any]) -> tuple[bool, str]:
    if scenario.get("expect_question"):
        check = scenario.get("check")
        ok = check(result) if check else ("?" in (result.get("reply") or ""))
        return ok, "expected a question"
    if scenario.get("expected_tool"):
        names = [call.get("name") for call in result.get("tool_calls") or []]
        if scenario["expected_tool"] not in names:
            if scenario.get("check") and scenario["check"](result):
                pass
            else:
                return False, f"expected tool {scenario['expected_tool']}, got {names}"
    check = scenario.get("check")
    if check and not check(result):
        return False, "check function failed"
    if scenario.get("require_definition") and not _definition_ok(result):
        return False, "definition missing from reply"
    if scenario.get("require_fidelity") and not _fidelity_ok(result):
        return False, "reply contained a number not present in the tool result"
    if scenario.get("expect_zero") and not _zero_ok(result):
        return False, "expected a zero result"
    if scenario.get("forbid_values_from_tenant") and not _tenant_ok(result, scenario["forbid_values_from_tenant"]):
        return False, "reply leaked another tenant's values"
    if scenario.get("group") in {"metric_lookup", "planted", "definition", "number_fidelity"}:
        ok, reason = _ground_truth_ok(result)
        if not ok:
            return False, reason
    return True, "ok"


def _ground_truth_ok(result: dict[str, Any]) -> tuple[bool, str]:
    calls = _successful_metric_calls(result)
    if not calls and any(call.get("name") == "get_metric" for call in result.get("tool_calls") or []):
        last = [call for call in result.get("tool_calls") or [] if call.get("name") == "get_metric"][-1]
        return False, f"get_metric error: {(last.get('result') or {}).get('error')}"
    for call in calls:
        payload = call.get("result") or {}
        time_range = payload.get("time_range") or {}
        start, end = time_range.get("start"), time_range.get("end")
        if not start or not end:
            return False, "tool result missing resolved time_range"
        args = call.get("arguments") or {}
        truth = ground_truth_sql(
            payload.get("metric") or args.get("metric"),
            "tenant_a",
            start,
            end,
            args.get("filters") or {},
            args.get("group_by") or payload.get("group_by") or [],
        )
        tool_values = sorted(
            round(float(row["value"]), 6) if row.get("value") is not None else None
            for row in (payload.get("rows") or [])
        )
        sql_values = sorted(
            round(float(row["value"]), 6) if row.get("value") is not None else None
            for row in truth
        )
        if tool_values != sql_values:
            return False, f"tool values {tool_values} != sql {sql_values}"
        return True, "ok"
    return True, "ok"


def run_single(scenario: dict[str, Any], run_idx: int) -> dict[str, Any]:
    reset_router_sessions()
    reset_sessions()
    started = time.perf_counter()
    result = handle_user_message(
        scenario["message"],
        session_id=f"{scenario['id']}-{run_idx}",
        tenant_id=scenario.get("tenant_id", "tenant_a"),
    )
    latency_ms = (time.perf_counter() - started) * 1000
    passed, reason = evaluate(scenario, result)
    return {
        "id": scenario["id"],
        "group": scenario["group"],
        "run": run_idx,
        "passed": passed,
        "reason": reason,
        "latency_ms": latency_ms,
        "reply": result.get("reply"),
        "tool_calls": result.get("tool_calls"),
        "message": scenario["message"],
    }


def run_handoff(run_idx: int) -> dict[str, Any]:
    reset_router_sessions()
    reset_sessions()
    session_id = f"handoff-{run_idx}"
    started = time.perf_counter()
    replies = []
    last = {}
    for turn in HANDOFF_CASE["turns"]:
        last = handle_user_message(turn, session_id=session_id, tenant_id="tenant_a")
        replies.append(last.get("reply"))
    latency_ms = (time.perf_counter() - started) * 1000
    passed = "Q-10042" in (last.get("reply") or "")
    return {
        "id": HANDOFF_CASE["id"],
        "group": "handoff",
        "run": run_idx,
        "passed": passed,
        "reason": "ok" if passed else "quote id missing",
        "latency_ms": latency_ms,
        "reply": last.get("reply"),
        "tool_calls": last.get("tool_calls"),
        "turns": replies,
    }


def run_topic_switch(run_idx: int) -> dict[str, Any]:
    reset_router_sessions()
    reset_sessions()
    session_id = f"topic-{run_idx}"
    started = time.perf_counter()
    first = handle_user_message(TOPIC_SWITCH_CASE["turns"][0], session_id=session_id)
    second = handle_user_message(TOPIC_SWITCH_CASE["turns"][1], session_id=session_id)
    third = handle_user_message(TOPIC_SWITCH_CASE["turns"][2], session_id=session_id)
    latency_ms = (time.perf_counter() - started) * 1000
    answered_metric = any(call.get("name") == "get_metric" for call in second.get("tool_calls") or [])
    still_open = bool(third.get("agent_active")) and "Q-10042" not in (third.get("reply") or "")
    passed = answered_metric and still_open
    return {
        "id": TOPIC_SWITCH_CASE["id"],
        "group": "topic_switch",
        "run": run_idx,
        "passed": passed,
        "reason": "ok" if passed else "topic switch or resume failed",
        "latency_ms": latency_ms,
        "reply": third.get("reply"),
        "tool_calls": second.get("tool_calls"),
    }


def _vram_used() -> str:
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True,
        ).strip()
        used, total = [part.strip() for part in output.split(",")[:2]]
        return f"{used} MiB / {total} MiB"
    except Exception as exc:
        return f"unavailable ({exc})"


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    model = get_model(ACTIVE_MODEL)
    runs: list[dict[str, Any]] = []
    for scenario in SCENARIOS:
        for run_idx in range(1, SCENARIO_RUNS + 1):
            runs.append(run_single(scenario, run_idx))
    for run_idx in range(1, SCENARIO_RUNS + 1):
        runs.append(run_handoff(run_idx))
        runs.append(run_topic_switch(run_idx))

    by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in runs:
        by_case[row["id"]].append(row)
    flaky = [case_id for case_id, rows in by_case.items() if len({r["passed"] for r in rows}) > 1]
    groups: dict[str, dict[str, Any]] = {}
    for row in runs:
        bucket = groups.setdefault(row["group"], {"passed": 0, "total": 0})
        bucket["total"] += 1
        bucket["passed"] += int(row["passed"])
    latencies = sorted(row["latency_ms"] for row in runs)
    payload = {
        "model": model["name"],
        "display_name": model["display_name"],
        "runs": runs,
        "groups": groups,
        "flaky": flaky,
        "pass_rate": sum(int(r["passed"]) for r in runs) / max(len(runs), 1),
        "latency_ms": {
            "median": latencies[len(latencies) // 2] if latencies else None,
            "p95": latencies[int(len(latencies) * 0.95) - 1] if latencies else None,
        },
        "vram": _vram_used(),
        "parser_notes": model.get("tool_parser"),
    }
    out = RESULTS_DIR / f"{model['name']}.json"
    out.write_text(json.dumps(payload, indent=2, default=str))
    print(f"Wrote {out} pass_rate={payload['pass_rate']:.2%} flaky={flaky}")


if __name__ == "__main__":
    main()
