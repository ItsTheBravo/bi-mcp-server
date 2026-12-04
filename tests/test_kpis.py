"""The tools' logic against the synthetic database: every measure matches an independent pandas calculation, stores and
weeks are found or refused (never guessed), and nothing can write."""
import sqlite3
from contextlib import closing

import pandas as pd
import pytest

from bi_mcp import build_db, kpis


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return build_db.build(tmp_path_factory.mktemp("db") / "kpis.sqlite")


@pytest.fixture(scope="module")
def facts(db):
    with closing(sqlite3.connect(db)) as connection:
        return pd.read_sql("SELECT * FROM store_week", connection)


def expected(facts, measure, store_id, week):
    row = facts[(facts.store_id == store_id) & (facts.week == week)].iloc[0]
    pairs = {"distribution_pct": ("lines_in_stock", "core_lines"), "call_completion_pct": ("visits_completed",
             "visits_planned"), "share_of_shelf_pct": ("facings_own", "facings_total")}
    if measure == "cases_ordered":
        return int(row.cases_ordered)
    num, den = pairs[measure]
    return None if row[den] == 0 else round(100 * row[num] / row[den], 1)


@pytest.mark.parametrize("measure", ["distribution_pct", "call_completion_pct", "share_of_shelf_pct", "cases_ordered"])
@pytest.mark.parametrize("store_id, week", [("S001", "2026-W36"), ("S013", "2026-W46"), ("S024", "2026-W48")])
def test_every_measure_matches_pandas(db, facts, measure, store_id, week):
    assert kpis.get_kpi(measure, store_id, week, db)["value"] == expected(facts, measure, store_id, week)


def test_a_store_is_found_by_id_or_full_name_in_any_case(db):
    assert kpis.get_kpi("distribution", "s005", "latest", db)["store_id"] == "S005"
    assert kpis.get_kpi("Distribution", "brookvale market", "latest", db)["store_name"] == "Brookvale Market"


def test_a_partial_name_that_fits_several_stores_is_never_guessed(db):
    got = kpis.get_kpi("distribution_pct", "Alderford", "latest", db)
    assert got["status"] == "ambiguous" and "value" not in got
    assert [c["store_id"] for c in got["candidates"]] == ["S001", "S002", "S003"]


def test_unknown_stores_measures_and_weeks_are_refused_with_what_would_work(db):
    with pytest.raises(kpis.NotFound, match="store ID like S001"):
        kpis.get_kpi("distribution_pct", "Atlantis", "latest", db)
    with pytest.raises(kpis.NotFound, match="Measures: distribution_pct"):
        kpis.get_kpi("profit", "S001", "latest", db)
    with pytest.raises(kpis.NotFound, match="2026-W36 to 2026-W48"):
        kpis.get_kpi("distribution_pct", "S001", "2025-W10", db)
    with pytest.raises(kpis.NotFound, match="isn't a week"):
        kpis.get_kpi("distribution_pct", "S001", "next Tuesday", db)


def test_a_week_is_found_from_an_iso_week_a_date_in_it_or_latest(db):
    assert kpis.get_kpi("cases_ordered", "S001", "2026-11-12", db)["week"] == "2026-W46"
    assert kpis.get_kpi("cases_ordered", "S001", "2026W46", db)["week"] == "2026-W46"
    assert kpis.get_kpi("cases_ordered", "S001", "latest", db)["week"] == "2026-W48"


def test_a_week_with_no_audit_has_no_figure_rather_than_zero(db, facts):
    row = facts[facts.core_lines == 0].iloc[0]
    got = kpis.get_kpi("distribution_pct", row.store_id, row.week, db)
    assert got["status"] == "no_data" and got["value"] is None


def test_the_connection_is_read_only(db):
    with closing(kpis.connect(db)) as connection, pytest.raises(sqlite3.OperationalError, match="readonly"):
        connection.execute("DELETE FROM stores")


def test_every_measure_explains_its_formula_and_caveats():
    for item in kpis.list_measures():
        explained = kpis.explain(item["measure"])
        assert explained["formula"] and explained["caveats"] and explained["grain"] == "store and ISO week"
