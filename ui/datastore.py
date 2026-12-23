"""Read-only datastore explorer for the manual test UI."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

from config import BILLING_DB, QUERY_DB

QUERY_TABLES = {
    "usage_monthly": {
        "columns": ["month", "tier", "region", "seats", "revenue"],
        "filters": ["month", "tier", "region", "start_month", "end_month"],
        "order_by": "month, tier, region",
    }
}

BILLING_TABLES = {
    "fct_usage": {
        "columns": [
            "event_id",
            "tenant_id",
            "customer_id",
            "agent_id",
            "event_ts",
            "event_date",
            "event_type",
            "units",
            "plan",
            "unit_price",
            "billable_amount",
        ],
        "filters": ["tenant_id", "customer_id", "plan", "event_type", "start_date", "end_date"],
        "order_by": "event_ts, event_id",
    },
    "raw_usage_events": {
        "columns": [
            "event_id",
            "tenant_id",
            "customer_id",
            "agent_id",
            "event_ts",
            "event_type",
            "units",
            "plan",
        ],
        "filters": ["tenant_id", "customer_id", "plan", "event_type", "start_date", "end_date"],
        "order_by": "event_ts, event_id",
    },
    "rate_card": {
        "columns": ["plan", "event_type", "unit_price", "effective_from"],
        "filters": ["plan", "event_type"],
        "order_by": "plan, event_type, effective_from",
    },
    "stg_usage_events": {
        "columns": [
            "event_id",
            "tenant_id",
            "customer_id",
            "agent_id",
            "event_ts",
            "event_date",
            "event_type",
            "units",
            "plan",
        ],
        "filters": ["tenant_id", "customer_id", "plan", "event_type", "start_date", "end_date"],
        "order_by": "event_ts, event_id",
    },
    "stg_rate_card": {
        "columns": ["plan", "event_type", "unit_price", "effective_from"],
        "filters": ["plan", "event_type"],
        "order_by": "plan, event_type, effective_from",
    },
    "time_spine_daily": {
        "columns": ["date_day"],
        "filters": ["start_date", "end_date"],
        "order_by": "date_day",
    },
}

STORES = {
    "query": {
        "id": "query",
        "name": "Query store",
        "engine": "SQLite",
        "path": QUERY_DB,
        "used_by": "query_data",
        "summary": "Monthly seats and revenue by tier and region. Historical data questions read this table.",
        "tables": QUERY_TABLES,
    },
    "billing": {
        "id": "billing",
        "name": "Billing store",
        "engine": "DuckDB",
        "path": BILLING_DB,
        "used_by": "list_metrics, get_metric",
        "summary": "Usage events, rate card, and the priced fact table behind governed billing metrics.",
        "tables": BILLING_TABLES,
    },
}

PRESETS = [
    {
        "id": "mid_all",
        "label": "All mid-tier revenue",
        "store": "query",
        "table": "usage_monthly",
        "filters": {"tier": "mid"},
        "note": "query_data sums every matching month unless the tool call also sets a date range.",
    },
    {
        "id": "mid_last_quarter",
        "label": "Mid-tier revenue last quarter",
        "store": "query",
        "table": "usage_monthly",
        "filters": {"tier": "mid", "relative": "last_quarter"},
        "note": "Last quarter is resolved from the latest month in usage_monthly.",
    },
    {
        "id": "west_seats",
        "label": "West seats last quarter",
        "store": "query",
        "table": "usage_monthly",
        "filters": {"region": "west", "relative": "last_quarter"},
        "note": "Matches the historical seats suggestion if the tool applies the quarter.",
    },
    {
        "id": "acme_last_month",
        "label": "Acme last month",
        "store": "billing",
        "table": "fct_usage",
        "filters": {"tenant_id": "tenant_a", "customer_id": "Acme", "relative": "last_month"},
        "note": "Governed billable amount and units for Acme in the previous calendar month.",
    },
    {
        "id": "zeroco_march",
        "label": "ZeroCo March 2026",
        "store": "billing",
        "table": "fct_usage",
        "filters": {
            "tenant_id": "tenant_a",
            "customer_id": "ZeroCo",
            "start_date": "2026-03-01",
            "end_date": "2026-03-31",
        },
        "note": "Planted zero-usage month. Expect zero events and zero billable amount.",
    },
    {
        "id": "upgrade_june",
        "label": "UpgradeCo June 2026",
        "store": "billing",
        "table": "fct_usage",
        "filters": {
            "tenant_id": "tenant_a",
            "customer_id": "UpgradeCo",
            "start_date": "2026-06-01",
            "end_date": "2026-06-30",
        },
        "note": "UpgradeCo is still on starter in June.",
    },
    {
        "id": "upgrade_july",
        "label": "UpgradeCo July 2026",
        "store": "billing",
        "table": "fct_usage",
        "filters": {
            "tenant_id": "tenant_a",
            "customer_id": "UpgradeCo",
            "start_date": "2026-07-01",
            "end_date": "2026-07-31",
        },
        "note": "UpgradeCo moves to growth on 2026-07-01.",
    },
    {
        "id": "betaonly",
        "label": "BetaOnly last month",
        "store": "billing",
        "table": "fct_usage",
        "filters": {"tenant_id": "tenant_b", "customer_id": "BetaOnly", "relative": "last_month"},
        "note": "tenant_b customer. A tenant_a session must not return these values.",
    },
    {
        "id": "rate_card",
        "label": "Rate card",
        "store": "billing",
        "table": "rate_card",
        "filters": {},
        "note": "Growth tool_call price changes on 2026-07-01.",
    },
]


def _month_end(value: date) -> date:
    if value.month == 12:
        return date(value.year, 12, 31)
    return date(value.year, value.month + 1, 1) - timedelta(days=1)


def _serialize(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _row_dict(columns: list[str], row: Any) -> dict[str, Any]:
    return {column: _serialize(row[idx]) for idx, column in enumerate(columns)}


def _query_latest_month() -> date:
    conn = sqlite3.connect(QUERY_DB)
    try:
        latest = conn.execute("SELECT MAX(month) FROM usage_monthly").fetchone()[0]
    finally:
        conn.close()
    return date.fromisoformat(str(latest)[:10])


def _billing_latest_date() -> date:
    conn = duckdb.connect(str(BILLING_DB), read_only=True)
    try:
        latest = conn.execute("SELECT MAX(event_date) FROM fct_usage").fetchone()[0]
    finally:
        conn.close()
    if hasattr(latest, "isoformat"):
        return date.fromisoformat(latest.isoformat()[:10])
    return date.fromisoformat(str(latest)[:10])


def resolve_relative(relative: str, latest: date) -> dict[str, str]:
    key = relative.strip().lower()
    if key == "last_month":
        first_this = date(latest.year, latest.month, 1)
        end = first_this - timedelta(days=1)
        start = date(end.year, end.month, 1)
    elif key == "last_quarter":
        quarter = (latest.month - 1) // 3
        if quarter == 0:
            start = date(latest.year - 1, 10, 1)
            end = date(latest.year - 1, 12, 31)
        else:
            start_month = (quarter - 1) * 3 + 1
            start = date(latest.year, start_month, 1)
            end = _month_end(date(latest.year, start_month + 2, 1))
    else:
        raise ValueError(f"Unknown relative range {relative!r}")
    return {"start": start.isoformat(), "end": end.isoformat(), "relative": key}


def _apply_relative(store_id: str, filters: dict[str, Any]) -> dict[str, Any]:
    resolved = dict(filters)
    relative = resolved.pop("relative", None)
    if not relative:
        return resolved
    latest = _query_latest_month() if store_id == "query" else _billing_latest_date()
    window = resolve_relative(str(relative), latest)
    if store_id == "query":
        if not resolved.get("start_month"):
            resolved["start_month"] = window["start"]
        if not resolved.get("end_month"):
            resolved["end_month"] = window["end"][:8] + "01"
    else:
        if not resolved.get("start_date"):
            resolved["start_date"] = window["start"]
        if not resolved.get("end_date"):
            resolved["end_date"] = window["end"]
    resolved["_relative"] = window
    return resolved


def _query_where(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if filters.get("month"):
        clauses.append("month = ?")
        params.append(str(filters["month"])[:10])
    if filters.get("tier"):
        clauses.append("tier = ?")
        params.append(str(filters["tier"]).lower())
    if filters.get("region"):
        clauses.append("region = ?")
        params.append(str(filters["region"]).lower())
    if filters.get("start_month"):
        clauses.append("month >= ?")
        params.append(str(filters["start_month"])[:10])
    if filters.get("end_month"):
        clauses.append("month <= ?")
        params.append(str(filters["end_month"])[:10])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def _billing_where(table: str, filters: dict[str, Any]) -> tuple[str, list[Any]]:
    spec = BILLING_TABLES[table]
    clauses: list[str] = []
    params: list[Any] = []
    for key in ("tenant_id", "customer_id", "plan", "event_type"):
        if key in spec["filters"] and filters.get(key):
            clauses.append(f"{key} = ?")
            params.append(filters[key])
    date_column = "event_date" if "event_date" in spec["columns"] else "date_day" if "date_day" in spec["columns"] else None
    if date_column and filters.get("start_date"):
        clauses.append(f"{date_column} >= ?")
        params.append(str(filters["start_date"])[:10])
    if date_column and filters.get("end_date"):
        clauses.append(f"{date_column} <= ?")
        params.append(str(filters["end_date"])[:10])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def overview() -> dict[str, Any]:
    stores = []
    for store in STORES.values():
        path: Path = store["path"]
        tables = []
        if store["id"] == "query":
            conn = sqlite3.connect(path)
            try:
                for name, spec in store["tables"].items():
                    count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                    tables.append({"name": name, "row_count": count, "columns": spec["columns"], "filters": spec["filters"]})
                dims = {
                    "months": [row[0] for row in conn.execute("SELECT DISTINCT month FROM usage_monthly ORDER BY 1")],
                    "tiers": [row[0] for row in conn.execute("SELECT DISTINCT tier FROM usage_monthly ORDER BY 1")],
                    "regions": [row[0] for row in conn.execute("SELECT DISTINCT region FROM usage_monthly ORDER BY 1")],
                }
            finally:
                conn.close()
            latest = _query_latest_month()
        else:
            conn = duckdb.connect(str(path), read_only=True)
            try:
                existing = {row[0] for row in conn.execute("SHOW TABLES").fetchall()}
                for name, spec in store["tables"].items():
                    if name not in existing:
                        continue
                    count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                    tables.append({"name": name, "row_count": count, "columns": spec["columns"], "filters": spec["filters"]})
                dims = {
                    "tenants": [row[0] for row in conn.execute("SELECT DISTINCT tenant_id FROM fct_usage ORDER BY 1").fetchall()],
                    "customers": [
                        {"tenant_id": row[0], "customer_id": row[1]}
                        for row in conn.execute(
                            "SELECT DISTINCT tenant_id, customer_id FROM fct_usage ORDER BY 1, 2"
                        ).fetchall()
                    ],
                    "plans": [row[0] for row in conn.execute("SELECT DISTINCT plan FROM fct_usage ORDER BY 1").fetchall()],
                    "event_types": [row[0] for row in conn.execute("SELECT DISTINCT event_type FROM fct_usage ORDER BY 1").fetchall()],
                }
            finally:
                conn.close()
            latest = _billing_latest_date()
        stores.append(
            {
                "id": store["id"],
                "name": store["name"],
                "engine": store["engine"],
                "path": str(path),
                "used_by": store["used_by"],
                "summary": store["summary"],
                "latest": latest.isoformat(),
                "last_month": resolve_relative("last_month", latest),
                "last_quarter": resolve_relative("last_quarter", latest),
                "tables": tables,
                "dimensions": dims,
            }
        )
    return {"stores": stores, "presets": PRESETS}


def query_rows(
    store_id: str,
    table: str,
    filters: dict[str, Any] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    if store_id not in STORES:
        raise ValueError(f"Unknown store {store_id!r}")
    store = STORES[store_id]
    if table not in store["tables"]:
        raise ValueError(f"Unknown table {table!r} for store {store_id!r}")
    spec = store["tables"][table]
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    applied = _apply_relative(store_id, filters or {})
    relative = applied.pop("_relative", None)
    public_filters = {key: value for key, value in applied.items() if value not in (None, "")}

    if store_id == "query":
        where, params = _query_where(applied)
        conn = sqlite3.connect(QUERY_DB)
        try:
            total = conn.execute(f"SELECT COUNT(*) FROM {table} {where}", params).fetchone()[0]
            summary_row = conn.execute(
                f"SELECT COALESCE(SUM(seats), 0), COALESCE(SUM(revenue), 0) FROM {table} {where}",
                params,
            ).fetchone()
            rows = conn.execute(
                f"SELECT {', '.join(spec['columns'])} FROM {table} {where} ORDER BY {spec['order_by']} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        finally:
            conn.close()
        summary = {
            "row_count": total,
            "seats": summary_row[0],
            "revenue": round(float(summary_row[1]), 2),
        }
    else:
        where, params = _billing_where(table, applied)
        conn = duckdb.connect(str(BILLING_DB), read_only=True)
        try:
            total = conn.execute(f"SELECT COUNT(*) FROM {table} {where}", params).fetchone()[0]
            summary: dict[str, Any] = {"row_count": total}
            if table in {"fct_usage", "raw_usage_events", "stg_usage_events"}:
                extra = conn.execute(
                    f"""
                    SELECT
                        COALESCE(SUM(units), 0),
                        COUNT(DISTINCT agent_id),
                        COUNT(DISTINCT customer_id)
                    FROM {table} {where}
                    """,
                    params,
                ).fetchone()
                summary["units"] = float(extra[0])
                summary["active_agents"] = int(extra[1])
                summary["customers"] = int(extra[2])
            if table == "fct_usage":
                amount = conn.execute(
                    f"SELECT COALESCE(SUM(billable_amount), 0) FROM {table} {where}",
                    params,
                ).fetchone()[0]
                summary["billable_amount"] = float(amount)
            rows = conn.execute(
                f"SELECT {', '.join(spec['columns'])} FROM {table} {where} ORDER BY {spec['order_by']} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        finally:
            conn.close()

    return {
        "store": store_id,
        "table": table,
        "columns": spec["columns"],
        "filters": public_filters,
        "relative": relative,
        "summary": summary,
        "limit": limit,
        "offset": offset,
        "total": total,
        "rows": [_row_dict(spec["columns"], row) for row in rows],
    }
