"""The MCP surface: exactly three read-only tools, errors that say what would work, and the server answering over stdio
the way Claude Desktop launches it."""
import asyncio
import json
import os
import sys

from mcp import Client, StdioServerParameters

from bi_mcp import build_db
from bi_mcp.server import server


def call(coroutine):
    return asyncio.run(coroutine)


async def tools_and_calls(target, calls):
    async with Client(target) as client:
        listed = await client.list_tools()
        results = [await client.call_tool(name, arguments) for name, arguments in calls]
    return listed.tools, results


def test_three_read_only_tools_and_nothing_that_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_MCP_DB", str(build_db.build(tmp_path / "kpis.sqlite")))
    tools, _ = call(tools_and_calls(server, []))
    assert sorted(t.name for t in tools) == ["explain_definition", "get_kpi", "list_measures"]
    assert all(t.annotations.read_only_hint and not t.annotations.destructive_hint for t in tools)


def test_a_figure_an_ambiguous_store_and_a_refusal(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_MCP_DB", str(build_db.build(tmp_path / "kpis.sqlite")))
    monkeypatch.setenv("BI_MCP_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    _, (figure, ambiguous, refused, bad) = call(tools_and_calls(server, [
        ("get_kpi", {"measure": "distribution_pct", "store": "S001", "week": "2026-W46"}),
        ("get_kpi", {"measure": "distribution_pct", "store": "Dunmere", "week": "latest"}),
        ("get_kpi", {"measure": "profit", "store": "S001", "week": "latest"}),
        ("get_kpi", {"measure": "distribution_pct", "store": "S001"}),
    ]))
    assert not figure.is_error and json.loads(figure.content[0].text)["store_id"] == "S001"
    assert json.loads(ambiguous.content[0].text)["status"] == "ambiguous"
    assert refused.is_error and "Measures: distribution_pct" in refused.content[0].text
    assert bad.is_error and "week" in bad.content[0].text
    logged = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["outcome"].split(":")[0] for row in logged] == ["ok", "ambiguous", "refused"]


def test_the_server_answers_over_stdio(tmp_path):
    db = build_db.build(tmp_path / "kpis.sqlite")
    params = StdioServerParameters(command=sys.executable, args=["-m", "bi_mcp.server"],
                                   env={**os.environ, "BI_MCP_DB": str(db)})
    _, (measures,) = call(tools_and_calls(params, [("list_measures", {})]))
    assert len(measures.content) == 1
    assert [m["measure"] for m in json.loads(measures.content[0].text)["measures"]][0] == "distribution_pct"
