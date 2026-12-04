# BI MCP server: governed KPI figures for AI assistants

[![ci](https://github.com/ItsTheBravo/bi-mcp-server/actions/workflows/ci.yml/badge.svg)](https://github.com/ItsTheBravo/bi-mcp-server/actions/workflows/ci.yml) [![Runs from a clean clone](https://github.com/ItsTheBravo/bi-mcp-server/actions/workflows/run-from-clone.yml/badge.svg)](https://github.com/ItsTheBravo/bi-mcp-server/actions/workflows/run-from-clone.yml)

AI assistants are being asked for business figures. If one writes its own SQL against a BI model, it can pick the wrong
join or invent a definition, and nobody can trace where the figure came from. This small
[Model Context Protocol](https://modelcontextprotocol.io) (MCP) server gives an assistant three read-only tools instead,
over a semantic layer where every measure is defined once. All data is synthetic: 24 invented stores over 13 weeks.

```mermaid
flowchart LR
  A["AI assistant<br/>Claude Desktop or any MCP client"] -- "MCP tool calls over stdio" --> S["bi-mcp-server<br/>list_measures · get_kpi · explain_definition"]
  S --> L["Semantic layer<br/>each measure defined once"]
  L --> D[("SQLite, opened read-only<br/>synthetic store KPIs")]
  S -. "optional" .-> G["Audit log<br/>one JSON line per call"]
```

## The tools

| Tool | What it returns |
|---|---|
| `list_measures()` | The four measures: distribution, call completion, share of shelf and cases ordered, with units and a one-line summary |
| `get_kpi(measure, store, week)` | One figure for one store and ISO week, with its numerator, denominator and formula. A store name that fits several stores returns the candidates to ask about, never a guess. Unknown inputs are refused, and the refusal says what would work |
| `explain_definition(measure)` | The formula, unit, grain and caveats, such as "a week with no audit has no distribution figure, not 0%" |

## Governed access

- **Read-only by construction.** The database is opened in SQLite's read-only mode and every query is parameterised.
  The tools are annotated read-only. No tool runs SQL, writes anything or returns raw rows.
- **One definition per measure** ([bi_mcp/semantic.py](bi_mcp/semantic.py)). An assistant can only ask for these.
- **No guessing.** Ambiguous stores come back as candidates, unknown inputs are refused, and a week with no audit has no
  figure.
- **Traceable.** Every figure comes with its numerator, denominator, formula and the data's build date. Set
  `BI_MCP_AUDIT_LOG` to a file to log each call: time, tool, arguments and outcome.
- **Nothing personal.** The model holds stores and weekly totals only.

## How it was tested

- **22 tests** ([tests/](tests/)) cover:
  - each measure against pandas for sample store-weeks;
  - store and week lookup, and the refusals;
  - read-only enforcement;
  - the MCP surface: exactly three read-only tools, and refusals that reach the client;
  - a real launch over stdio, the way Claude Desktop starts the server.
- **Tool-call correctness** ([eval/](eval/)): 42 calls through the MCP client, scored against pandas over the base tables,
  never the server's own SQL. **42 of 42 passed** (4 Dec 2026, [eval/RESULTS.md](eval/RESULTS.md)). The set includes SQL
  in an argument (refused, database unchanged) and a wildcard store name (asks which store, returns no figure).
- **Not yet done:** scoring a model's own choice of tool calls. [eval/questions.csv](eval/questions.csv) holds 12
  questions with the expected calls and behaviour for that run.

## How to run it

You need Git and Python 3.12.

**Windows (PowerShell)**
```powershell
git clone https://github.com/ItsTheBravo/bi-mcp-server.git
cd bi-mcp-server
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
python eval/run_eval.py
```
If PowerShell blocks `Activate.ps1`, skip it and type `.venv\Scripts\python` in place of `python`.

**macOS**
```bash
git clone https://github.com/ItsTheBravo/bi-mcp-server.git
cd bi-mcp-server
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
python eval/run_eval.py
```

The server builds its synthetic database (`data/kpis.sqlite`) the first time it starts. The `run-from-clone` workflow
runs these steps on Windows and macOS whenever this section or the project file changes.

## Connect it to Claude Desktop

In Claude Desktop, open Settings > Developer > Edit Config, and add the server to `claude_desktop_config.json`, using the
full path of your clone:

```json
{
  "mcpServers": {
    "bi-kpis": { "command": "C:\\path\\to\\bi-mcp-server\\.venv\\Scripts\\bi-mcp-server.exe" }
  }
}
```

On macOS the command is `/path/to/bi-mcp-server/.venv/bin/bi-mcp-server`. Restart Claude Desktop, then ask "What was
distribution at S013 in week 46?" or "How is distribution defined?". The server is tested over stdio with the MCP
Python SDK's own client. A recording of it in Claude Desktop isn't in this repository yet.

## What this proves

- Current AI-agent plumbing: a working MCP server (Python SDK v2) that any MCP client can launch, tested over the real
  stdio transport.
- Governed access to data: read-only, one definition per measure, no free-form SQL, refusals that say what would work,
  and an audit trail.
- Evaluation discipline: every tool answer is checked against an independent calculation, and the set includes attacks
  (SQL in an argument, a wildcard store name).

Built with GitHub Copilot.
