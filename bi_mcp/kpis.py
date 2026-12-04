"""The tools' logic, separate from the MCP plumbing so it can be tested directly. Everything here is read-only: the
database is opened in SQLite's read-only mode, every query is parameterised, and only the measures in semantic.py can be
computed."""
from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from . import build_db
from .semantic import MEASURES

MAX_CANDIDATES = 5
WEEK_RE = re.compile(r"^(\d{4})-?W(\d{1,2})$", re.I)


class NotFound(ValueError):
    """An input that names nothing in the model: the message says what would have worked."""


def db_path() -> Path:
    return Path(os.environ.get("BI_MCP_DB") or build_db.DEFAULT_DB)


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    if not path.exists():
        build_db.build(path)
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def list_measures() -> list[dict]:
    return [{"measure": m.name, "label": m.label, "unit": m.unit, "summary": m.summary} for m in MEASURES.values()]


def explain(measure: str) -> dict:
    m = measure_named(measure)
    return {"measure": m.name, "label": m.label, "unit": m.unit, "definition": m.summary, "formula": m.formula,
            "grain": "store and ISO week", "caveats": m.caveats}


def measure_named(name: str) -> object:
    key = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    for m in MEASURES.values():
        if key in (m.name, m.label.lower().replace(" ", "_"), m.name.removesuffix("_pct")):
            return m
    raise NotFound(f"No measure called '{name}'. Measures: {', '.join(MEASURES)}.")


def find_store(connection: sqlite3.Connection, text: str) -> dict:
    """A store by its ID or name. Several matches are returned as candidates, never guessed between."""
    wanted = str(text).strip()
    rows = connection.execute("SELECT store_id, store_name, region, format FROM stores WHERE store_id = ? COLLATE NOCASE "
                              "OR store_name = ? COLLATE NOCASE", (wanted, wanted)).fetchall()
    if not rows and wanted:
        rows = connection.execute("SELECT store_id, store_name, region, format FROM stores WHERE store_name LIKE ? "
                                  "ORDER BY store_id", (f"%{wanted}%",)).fetchall()
    if not rows:
        raise NotFound(f"No store matches '{text}'. Use a store ID like S001 or a full store name.")
    if len(rows) > 1:
        return {"status": "ambiguous", "candidates": [dict(r) for r in rows[:MAX_CANDIDATES]],
                "more": max(0, len(rows) - MAX_CANDIDATES)}
    return {"status": "found", **dict(rows[0])}


def find_week(connection: sqlite3.Connection, text: str) -> str:
    """An ISO week (2026-W46), any date in it (2026-11-12) or "latest"."""
    weeks = [r["week"] for r in connection.execute("SELECT week FROM weeks ORDER BY week")]
    wanted = str(text).strip()
    if wanted.lower() in ("latest", "last week", "this week"):
        return weeks[-1]
    match = WEEK_RE.match(wanted)
    if match:
        week = f"{match.group(1)}-W{int(match.group(2)):02d}"
    else:
        try:
            year, number, _ = dt.date.fromisoformat(wanted).isocalendar()
        except ValueError:
            raise NotFound(f"'{text}' isn't a week. Use an ISO week like {weeks[-1]}, a date, or 'latest'.") from None
        week = f"{year}-W{number:02d}"
    if week not in weeks:
        raise NotFound(f"No data for {week}. Weeks available: {weeks[0]} to {weeks[-1]}.")
    return week


def get_kpi(measure: str, store: str, week: str, path: Path | None = None) -> dict:
    m = measure_named(measure)
    with closing(connect(path)) as connection:
        found = find_store(connection, store)
        if found["status"] == "ambiguous":
            return {"status": "ambiguous", "measure": m.name, "message": f"'{store}' matches more than one store; "
                    "ask which one, then call again with its store ID.", "candidates": found["candidates"],
                    "more": found["more"]}
        week_id = find_week(connection, week)
        denominator = m.denominator or "1"
        row = connection.execute(f"SELECT {m.numerator} AS num, {denominator} AS den FROM store_week "
                                 "WHERE store_id = ? AND week = ?", (found["store_id"], week_id)).fetchone()
        start = connection.execute("SELECT week_start FROM weeks WHERE week = ?", (week_id,)).fetchone()["week_start"]
        built = connection.execute("SELECT built_on, note FROM build_info").fetchone()
    result = {"status": "ok", "measure": m.name, "label": m.label, "unit": m.unit, "store_id": found["store_id"],
              "store_name": found["store_name"], "week": week_id, "week_start": start,
              "definition": m.formula, "data_built_on": built["built_on"], "data_note": built["note"]}
    if m.denominator is None:
        result.update(value=int(row["num"]))
    elif not row["den"]:
        result.update(value=None, status="no_data", message=f"No {m.label.lower()} figure: {m.caveats}")
    else:
        result.update(value=round(100 * row["num"] / row["den"], 1), numerator=int(row["num"]),
                      denominator=int(row["den"]))
    return result
