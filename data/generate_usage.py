"""Build the synthetic billing DuckDB database with a fixed seed."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "billing.duckdb"
SEED = 42
START = date(2026, 1, 1)
END = date(2026, 12, 31)
TENANTS = ("tenant_a", "tenant_b", "tenant_c")
PLANS = ("starter", "growth", "enterprise")
EVENT_TYPES = ("agent_run", "tool_call", "llm_tokens")
TARGET_EVENTS = 200_000

# Planted identities used by tests.
ZERO_CUSTOMER = "ZeroCo"
SPIKE_MONTH = date(2026, 6, 1)
UPGRADE_CUSTOMER = "UpgradeCo"
UPGRADE_DATE = date(2026, 7, 1)
OUTLIER_TENANT = "tenant_c"
ACME = "Acme"
TENANT_B_CUSTOMER = "BetaOnly"


def _daterange(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def generate(path: Path = DB_PATH) -> Path:
    rng = random.Random(SEED)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    customers: list[tuple[str, str, str]] = []
    agents: list[tuple[str, str, str]] = []
    customer_plan: dict[str, str] = {}

    named = {
        "tenant_a": [ACME, ZERO_CUSTOMER, UPGRADE_CUSTOMER, "Globex", "Initech", "Umbrella", "Stark", "Wayne", "Hooli", "Soylent"],
        "tenant_b": [TENANT_B_CUSTOMER, "BetaTwo", "BetaThree", "BetaFour", "BetaFive", "BetaSix", "BetaSeven", "BetaEight", "BetaNine", "BetaTen"],
        "tenant_c": [f"Cee{i:02d}" for i in range(1, 11)],
    }

    for tenant in TENANTS:
        for idx, customer in enumerate(named[tenant]):
            if customer == UPGRADE_CUSTOMER:
                plan = "starter"
            elif tenant == "tenant_c":
                plan = "enterprise"
            else:
                plan = PLANS[idx % 3]
            customers.append((tenant, customer, plan))
            customer_plan[customer] = plan
            n_agents = rng.randint(5, 15)
            for agent_n in range(1, n_agents + 1):
                agents.append((tenant, customer, f"{customer}-agent-{agent_n:02d}"))

    agents_by_customer: dict[str, list[str]] = {}
    for tenant, customer, agent in agents:
        agents_by_customer.setdefault(customer, []).append(agent)

    events: list[tuple] = []
    event_id = 1
    days = list(_daterange(START, END))
    np_rng = np.random.default_rng(SEED)

    # Baseline traffic. Numpy draws keep generation fast while remaining seed-stable.
    while len(events) < TARGET_EVENTS:
        batch = min(8192, TARGET_EVENTS - len(events) + 256)
        day_idx = np_rng.integers(0, len(days), size=batch)
        cust_idx = np_rng.integers(0, len(customers), size=batch)
        type_idx = np_rng.integers(0, len(EVENT_TYPES), size=batch)
        hours = np_rng.integers(0, 24, size=batch)
        minutes = np_rng.integers(0, 60, size=batch)
        seconds = np_rng.integers(0, 60, size=batch)
        agent_runs = np_rng.integers(1, 5, size=batch)
        tool_calls = np_rng.integers(1, 9, size=batch)
        tokens = np_rng.integers(200, 4001, size=batch)
        agent_draws = np_rng.random(batch)
        for i in range(batch):
            if len(events) >= TARGET_EVENTS:
                break
            day = days[int(day_idx[i])]
            tenant, customer, plan = customers[int(cust_idx[i])]
            if customer == ZERO_CUSTOMER and day.month == 3:
                continue
            if customer == UPGRADE_CUSTOMER:
                plan = "growth" if day >= UPGRADE_DATE else "starter"
            customer_agents = agents_by_customer[customer]
            agent = customer_agents[int(agent_draws[i] * len(customer_agents)) % len(customer_agents)]
            event_type = EVENT_TYPES[int(type_idx[i])]
            units = {
                "agent_run": int(agent_runs[i]),
                "tool_call": int(tool_calls[i]),
                "llm_tokens": int(tokens[i]),
            }[event_type]
            if tenant == OUTLIER_TENANT:
                units *= 4
            if day.replace(day=1) == SPIKE_MONTH and tenant == "tenant_a":
                units *= 5
            ts = datetime(day.year, day.month, day.day, int(hours[i]), int(minutes[i]), int(seconds[i]))
            events.append((event_id, tenant, customer, agent, ts, event_type, units, plan))
            event_id += 1

    # Guarantee UpgradeCo has events on both sides of the upgrade date.
    for day, plan in ((date(2026, 6, 15), "starter"), (date(2026, 7, 15), "growth")):
        agent = agents_by_customer[UPGRADE_CUSTOMER][0]
        ts = datetime(day.year, day.month, day.day, 12, 0, 0)
        events.append((event_id, "tenant_a", UPGRADE_CUSTOMER, agent, ts, "agent_run", 10, plan))
        event_id += 1

    rate_card = []
    prices = {
        ("starter", "agent_run"): 0.05,
        ("starter", "tool_call"): 0.01,
        ("starter", "llm_tokens"): 0.000002,
        ("growth", "agent_run"): 0.04,
        ("growth", "tool_call"): 0.008,
        ("growth", "llm_tokens"): 0.0000015,
        ("enterprise", "agent_run"): 0.03,
        ("enterprise", "tool_call"): 0.006,
        ("enterprise", "llm_tokens"): 0.000001,
    }
    for (plan, event_type), price in prices.items():
        rate_card.append((plan, event_type, price, datetime(2025, 1, 1)))
    # Mid-year list-price change for growth tool calls, independent of the plan upgrade.
    rate_card.append(("growth", "tool_call", 0.007, datetime(2026, 7, 1)))

    conn = duckdb.connect(str(path))
    conn.execute(
        """
        CREATE TABLE raw_usage_events (
            event_id INTEGER,
            tenant_id VARCHAR,
            customer_id VARCHAR,
            agent_id VARCHAR,
            event_ts TIMESTAMP,
            event_type VARCHAR,
            units DOUBLE,
            plan VARCHAR
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE rate_card (
            plan VARCHAR,
            event_type VARCHAR,
            unit_price DOUBLE,
            effective_from TIMESTAMP
        )
        """
    )
    conn.executemany("INSERT INTO raw_usage_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)", events)
    conn.executemany("INSERT INTO rate_card VALUES (?, ?, ?, ?)", rate_card)
    conn.close()

    conn = duckdb.connect(str(path), read_only=True)
    n_events = conn.execute("SELECT COUNT(*) FROM raw_usage_events").fetchone()[0]
    n_rates = conn.execute("SELECT COUNT(*) FROM rate_card").fetchone()[0]
    units = conn.execute("SELECT SUM(units) FROM raw_usage_events").fetchone()[0]
    zero_march = conn.execute(
        """
        SELECT COUNT(*) FROM raw_usage_events
        WHERE customer_id = ? AND event_ts >= TIMESTAMP '2026-03-01' AND event_ts < TIMESTAMP '2026-04-01'
        """,
        [ZERO_CUSTOMER],
    ).fetchone()[0]
    june_units = conn.execute(
        """
        SELECT SUM(units) FROM raw_usage_events
        WHERE tenant_id = 'tenant_a' AND event_ts >= TIMESTAMP '2026-06-01' AND event_ts < TIMESTAMP '2026-07-01'
        """
    ).fetchone()[0]
    may_units = conn.execute(
        """
        SELECT SUM(units) FROM raw_usage_events
        WHERE tenant_id = 'tenant_a' AND event_ts >= TIMESTAMP '2026-05-01' AND event_ts < TIMESTAMP '2026-06-01'
        """
    ).fetchone()[0]
    tenant_sums = conn.execute(
        "SELECT tenant_id, SUM(units) FROM raw_usage_events GROUP BY 1 ORDER BY 1"
    ).fetchall()
    upgrade_plans = conn.execute(
        """
        SELECT plan, COUNT(*) FROM raw_usage_events
        WHERE customer_id = ?
        GROUP BY 1 ORDER BY 1
        """,
        [UPGRADE_CUSTOMER],
    ).fetchall()
    conn.close()

    print(f"Wrote {path}")
    print(f"raw_usage_events rows: {n_events}")
    print(f"rate_card rows: {n_rates}")
    print(f"total units: {units}")
    print(f"{ZERO_CUSTOMER} March events: {zero_march}")
    print(f"tenant_a May units: {may_units}")
    print(f"tenant_a June units (spike): {june_units}")
    print(f"tenant unit sums: {tenant_sums}")
    print(f"{UPGRADE_CUSTOMER} plans: {upgrade_plans}")
    return path


if __name__ == "__main__":
    generate()
