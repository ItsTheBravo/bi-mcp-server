# Tool-call correctness

Written by `python eval/run_eval.py`: every case in [cases.csv](cases.csv) called through the MCP client and scored against pandas over the base tables.

**42 of 42 passed.** The database was unchanged after every call.

| Expected outcome | Cases | Passed |
|---|---|---|
| The measure list | 1 | 1 |
| A definition | 6 | 6 |
| Refused, saying what would work | 6 | 6 |
| A figure, equal to pandas | 25 | 25 |
| Asks which store (no figure) | 3 | 3 |
| No figure for a week with no audit | 1 | 1 |
