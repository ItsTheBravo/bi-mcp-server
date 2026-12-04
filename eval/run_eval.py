"""Tool-call correctness: every case in eval/cases.csv is called through the MCP client and scored against an
independent pandas calculation over the base tables (never the server's own SQL).

    python eval/run_eval.py      # prints the result, writes eval/RESULTS.md, exits 1 on any failure
"""
from __future__ import annotations

import asyncio
import csv
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

import pandas as pd
from mcp import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bi_mcp import build_db  # noqa: E402
from bi_mcp.semantic import MEASURES  # noqa: E402

PAIRS = {"distribution_pct": ("lines_in_stock", "core_lines"), "call_completion_pct": ("visits_completed",
         "visits_planned"), "share_of_shelf_pct": ("facings_own", "facings_total")}


def expected_value(facts: pd.DataFrame, measure: str, store_id: str, week: str):
    row = facts[(facts.store_id == store_id) & (facts.week == week)].iloc[0]
    if measure == "cases_ordered":
        return int(row.cases_ordered)
    num, den = PAIRS[measure]
    return None if row[den] == 0 else round(100 * row[num] / row[den], 1)


def check(case: dict, result, facts: pd.DataFrame, stores: pd.DataFrame) -> list[str]:
    text = result.content[0].text if result.content else ""
    if case["Expect"] == "refused":
        return [] if result.is_error and text else ["expected a refusal"]
    if result.is_error:
        return [f"refused: {text[:80]}"]
    got = json.loads(text)
    if case["Expect"] == "list":
        return [] if sorted(m["measure"] for m in got["measures"]) == sorted(MEASURES) else ["wrong measure list"]
    if case["Expect"] == "explained":
        problems = [] if got["measure"] == case["Expect measure"] else [f"explained {got['measure']}"]
        return problems + ([] if got.get("formula") and got.get("caveats") else ["no formula or caveats"])
    if case["Expect"] == "ambiguous":
        problems = [] if got.get("status") == "ambiguous" and "value" not in got else ["answered instead of asking"]
        wanted = json.loads(case["Arguments"])["store"].strip("%").lower()
        stray = [c["store_id"] for c in got.get("candidates", []) if wanted not in c["store_name"].lower()]
        return problems + ([f"candidates that don't match: {stray}"] if stray else [])
    if case["Expect"] == "no_data":
        return [] if got.get("status") == "no_data" and got.get("value") is None else ["a figure for a week with no audit"]
    problems = []
    if got["store_id"] != case["Expect store"] or got["week"] != case["Expect week"]:
        problems.append(f"answered {got['store_id']} {got['week']}")
    want = expected_value(facts, got["measure"], case["Expect store"], case["Expect week"])
    if got["value"] != want:
        problems.append(f"value {got['value']}, pandas says {want}")
    return problems


async def run_cases(cases: list[dict], facts: pd.DataFrame, stores: pd.DataFrame) -> list[tuple[dict, list[str]]]:
    from bi_mcp.server import server
    outcomes = []
    async with Client(server) as client:
        for case in cases:
            result = await client.call_tool(case["Tool"], json.loads(case["Arguments"]))
            outcomes.append((case, check(case, result, facts, stores)))
    return outcomes


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        db = build_db.build(Path(folder) / "kpis.sqlite")
        os.environ["BI_MCP_DB"] = str(db)
        with closing(sqlite3.connect(db)) as connection:
            facts = pd.read_sql("SELECT * FROM store_week", connection)
            stores = pd.read_sql("SELECT * FROM stores", connection)
        with (ROOT / "eval" / "cases.csv").open(encoding="utf-8", newline="") as handle:
            cases = list(csv.DictReader(handle))
        gap = facts[facts.core_lines == 0].iloc[0]
        for case in cases:
            if "NO_AUDIT" in case["Arguments"]:
                case["Arguments"] = case["Arguments"].replace('"store": "NO_AUDIT"', f'"store": "{gap.store_id}"') \
                    .replace('"week": "NO_AUDIT"', f'"week": "{gap.week}"')
        outcomes = asyncio.run(run_cases(cases, facts, stores))
        with closing(sqlite3.connect(db)) as connection:
            intact = connection.execute("SELECT COUNT(*) FROM stores").fetchone()[0] == len(stores)
    if not intact:
        outcomes.append(({"ID": "DB", "Tool": "-", "Expect": "intact", "Note": "the stores table after every call"},
                         ["the database changed"]))
    passed = sum(not problems for _, problems in outcomes)
    by_kind = Counter(case["Expect"] for case, _ in outcomes)
    ok_kind = Counter(case["Expect"] for case, problems in outcomes if not problems)
    lines = ["# Tool-call correctness", "", "Written by `python eval/run_eval.py`: every case in [cases.csv](cases.csv) "
             "called through the MCP client and scored against pandas over the base tables.", "",
             f"**{passed} of {len(outcomes)} passed.** The database was {'unchanged' if intact else 'CHANGED'} "
             "after every call.", "", "| Expected outcome | Cases | Passed |", "|---|---|---|"]
    names = {"value": "A figure, equal to pandas", "explained": "A definition", "list": "The measure list",
             "ambiguous": "Asks which store (no figure)", "refused": "Refused, saying what would work",
             "no_data": "No figure for a week with no audit", "intact": "Database unchanged"}
    lines += [f"| {names.get(kind, kind)} | {count} | {ok_kind[kind]} |" for kind, count in by_kind.items()]
    failures = [(case, problems) for case, problems in outcomes if problems]
    if failures:
        lines += ["", "Failures:", ""] + [f"- {case['ID']}: {'; '.join(problems)}" for case, problems in failures]
    (ROOT / "eval" / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"tool-call correctness: {passed} of {len(outcomes)} passed")
    for case, problems in failures:
        print(f"  {case['ID']}: {'; '.join(problems)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
