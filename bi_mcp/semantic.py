"""The semantic layer: every measure defined once, with its formula, unit, grain and caveats. The tools only ever
compute these, so an assistant can't invent a metric or a join."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Measure:
    name: str
    label: str
    unit: str                 # "%" or "count"
    summary: str
    numerator: str            # SQL over store_week
    denominator: str | None   # SQL over store_week; None for a plain total
    formula: str              # the same formula in words
    caveats: str


MEASURES = {m.name: m for m in [
    Measure("distribution_pct", "Distribution", "%",
            "Share of the core range on the shelf at the week's audit.",
            "SUM(lines_in_stock)", "SUM(core_lines)",
            "100 x core-range lines in stock / core-range lines checked",
            "Only weeks with an audit count; a week with no audit has no distribution figure, not 0%."),
    Measure("call_completion_pct", "Call completion", "%",
            "Share of planned visits that were completed.",
            "SUM(visits_completed)", "SUM(visits_planned)",
            "100 x visits completed / visits planned",
            "Planned visits include ones that were later cancelled; a week with nothing planned has no figure."),
    Measure("share_of_shelf_pct", "Share of shelf", "%",
            "Our facings as a share of all facings in the category at the audit.",
            "SUM(facings_own)", "SUM(facings_total)",
            "100 x our facings / all facings in the category",
            "Counted at audit only, like distribution."),
    Measure("cases_ordered", "Cases ordered", "count",
            "Cases ordered for the store in the week.",
            "SUM(cases_ordered)", None,
            "Total cases ordered",
            "Orders are counted in the week they were placed, not delivered."),
]}
