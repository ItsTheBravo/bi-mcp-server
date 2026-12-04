"""The synthetic store-KPI database: 24 invented stores, 13 weeks of facts, seeded so every build is identical.

    python -m bi_mcp.build_db            # writes data/kpis.sqlite (the server also builds it on first start)

No real store, rep, chain or figure is used.
"""
from __future__ import annotations

import datetime as dt
import random
import sqlite3
import sys
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "kpis.sqlite"
WEEKS = [f"2026-W{n:02d}" for n in range(36, 49)]
TOWNS = ["Alderford", "Brookvale", "Carrowdale", "Dunmere", "Eastholm", "Fenwick", "Greyhaven", "Hollowbridge"]
FORMATS = ["Express", "Market", "Forecourt"]
REGIONS = {"Alderford": "North", "Brookvale": "North", "Carrowdale": "East", "Dunmere": "East", "Eastholm": "South",
           "Fenwick": "South", "Greyhaven": "West", "Hollowbridge": "West"}
CORE_LINES = 14

SCHEMA = """
CREATE TABLE stores (
    store_id    TEXT PRIMARY KEY,
    store_name  TEXT NOT NULL UNIQUE,
    region      TEXT NOT NULL,
    format      TEXT NOT NULL
);
CREATE TABLE weeks (
    week        TEXT PRIMARY KEY,          -- ISO week, e.g. 2026-W46
    week_start  TEXT NOT NULL              -- the Monday, ISO date
);
CREATE TABLE store_week (
    store_id          TEXT NOT NULL REFERENCES stores (store_id),
    week              TEXT NOT NULL REFERENCES weeks (week),
    visits_planned    INTEGER NOT NULL,
    visits_completed  INTEGER NOT NULL,
    core_lines        INTEGER NOT NULL,    -- lines in the core range checked at audit (0: no audit that week)
    lines_in_stock    INTEGER NOT NULL,
    facings_own       INTEGER NOT NULL,
    facings_total     INTEGER NOT NULL,
    cases_ordered     INTEGER NOT NULL,
    PRIMARY KEY (store_id, week)
);
CREATE TABLE build_info (built_on TEXT NOT NULL, seed INTEGER NOT NULL, note TEXT NOT NULL);
"""


def week_start(week: str) -> dt.date:
    year, number = week.split("-W")
    return dt.date.fromisocalendar(int(year), int(number), 1)


def rows(seed: int = 7) -> dict[str, list[tuple]]:
    rng = random.Random(seed)
    stores = [(f"S{n:03d}", f"{town} {fmt}", REGIONS[town], fmt)
              for n, (town, fmt) in enumerate(((t, f) for t in TOWNS for f in FORMATS), start=1)]
    facts = []
    for store_id, *_ in stores:
        stocked = rng.uniform(0.55, 0.9)
        share = rng.uniform(0.15, 0.35)
        for week in WEEKS:
            planned = rng.choice([1, 1, 1, 2])
            completed = sum(rng.random() < 0.85 for _ in range(planned))
            audited = completed > 0 and rng.random() < 0.8
            stocked = min(0.98, stocked + rng.uniform(-0.03, 0.05))
            lines = sum(rng.random() < stocked for _ in range(CORE_LINES)) if audited else 0
            total = rng.randint(30, 60) if audited else 0
            own = round(total * min(0.6, max(0.05, share + rng.uniform(-0.05, 0.05)))) if audited else 0
            facts.append((store_id, week, planned, completed, CORE_LINES if audited else 0, lines, own, total,
                          rng.randint(0, 40)))
    weeks = [(week, week_start(week).isoformat()) for week in WEEKS]
    return {"stores": stores, "weeks": weeks, "store_week": facts,
            "build_info": [("2026-12-04", seed, "Synthetic data for the bi-mcp-server demo; no real stores or figures")]}


def build(path: Path = DEFAULT_DB, seed: int = 7) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    try:
        with connection:
            connection.executescript(SCHEMA)
            for table, values in rows(seed).items():
                marks = ", ".join("?" * len(values[0]))
                connection.executemany(f"INSERT INTO {table} VALUES ({marks})", values)
    finally:
        connection.close()
    return path


if __name__ == "__main__":
    print("built", build(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DB))
