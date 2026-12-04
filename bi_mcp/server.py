"""The MCP server: three read-only tools over the store-KPI model.

    python -m bi_mcp.server          # stdio, as Claude Desktop and other MCP clients launch it

Set BI_MCP_DB to use another database file, and BI_MCP_AUDIT_LOG to a file path to append one JSON line per tool call
(time, tool, arguments, outcome). There is no tool that runs SQL, writes anything or returns a row of raw data.
"""
from __future__ import annotations

import datetime as dt
import json
import os

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import kpis

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
server = MCPServer(
    "bi-kpis",
    instructions=("Store KPI figures from a governed semantic layer (synthetic data). Use list_measures to see what can "
                  "be asked, get_kpi for a figure and explain_definition before interpreting one. Quote figures exactly "
                  "as returned; if a store is ambiguous, ask the user which one rather than choosing."),
)


def audit(tool: str, arguments: dict, outcome: str) -> None:
    path = os.environ.get("BI_MCP_AUDIT_LOG")
    if not path:
        return
    row = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "tool": tool, "arguments": arguments,
           "outcome": outcome}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def _call(tool: str, arguments: dict, fn):
    try:
        result = fn()
    except kpis.NotFound as error:
        audit(tool, arguments, "refused: " + str(error))
        raise ToolError(str(error)) from None
    audit(tool, arguments, result.get("status", "ok") if isinstance(result, dict) else "ok")
    return result


@server.tool(annotations=READ_ONLY)
def list_measures() -> dict:
    """The measures you can ask for, with their units and a one-line summary."""
    return _call("list_measures", {}, lambda: {"measures": kpis.list_measures()})


@server.tool(annotations=READ_ONLY)
def get_kpi(measure: str, store: str, week: str) -> dict:
    """One measure for one store and ISO week. measure: a name from list_measures (e.g. distribution_pct). store: a
    store ID (S001) or full store name. week: an ISO week (2026-W46), any date in it, or "latest". Returns the value with
    its numerator and denominator, or status "ambiguous" with candidate stores to ask the user about."""
    arguments = {"measure": measure, "store": store, "week": week}
    return _call("get_kpi", arguments, lambda: kpis.get_kpi(measure, store, week))


@server.tool(annotations=READ_ONLY)
def explain_definition(measure: str) -> dict:
    """How a measure is defined: its formula, unit, grain and caveats. Use it before interpreting a figure."""
    return _call("explain_definition", {"measure": measure}, lambda: kpis.explain(measure))


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
