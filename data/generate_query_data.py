"""Generate 24 months of synthetic usage and revenue rows for query_data."""

from __future__ import annotations

import random
import sqlite3
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "usage.sqlite"
SEED = 42
TIERS = ("low", "mid", "high")
REGIONS = ("west", "east", "north", "south")


def month_starts(end: date, months: int) -> list[date]:
    year, month = end.year, end.month
    out: list[date] = []
    for _ in range(months):
        out.append(date(year, month, 1))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return list(reversed(out))


def generate(path: Path = DB_PATH) -> Path:
    rng = random.Random(SEED)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE usage_monthly (
            month TEXT NOT NULL,
            tier TEXT NOT NULL,
            region TEXT NOT NULL,
            seats INTEGER NOT NULL,
            revenue REAL NOT NULL
        )
        """
    )
    rows = []
    for month in month_starts(date(2026, 12, 1), 24):
        for tier in TIERS:
            for region in REGIONS:
                base_seats = {"low": 80, "mid": 140, "high": 60}[tier]
                seats = base_seats + rng.randint(-15, 25)
                price = {"low": 20.0, "mid": 45.0, "high": 90.0}[tier]
                revenue = round(seats * price, 2)
                rows.append((month.isoformat(), tier, region, seats, revenue))
    conn.executemany(
        "INSERT INTO usage_monthly (month, tier, region, seats, revenue) VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    print(f"Wrote {len(rows)} rows to {path}")
    return path


if __name__ == "__main__":
    generate()
