"""The Copilot's safety checks, tested without calling the API."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "copilot"))
import engine  # noqa: E402

from bgpipe.config import SYNTHETIC  # noqa: E402


@pytest.mark.parametrize("sql", [
    "DROP TABLE dim_product",
    "SELECT 1; DROP TABLE dim_product",
    "ATTACH DATABASE 'x.db' AS x",
    "PRAGMA table_info(dim_product)",
    "WITH x AS (SELECT 1) DELETE FROM dim_product",
    "UPDATE dim_product SET product_title = 'x'",
    "",
])
def test_unsafe_sql_is_rejected(sql):
    with pytest.raises(ValueError):
        engine.check_sql(sql)


def test_trailing_semicolon_is_allowed():
    assert engine.check_sql("SELECT total_revenue FROM mart_kpis;") == "SELECT total_revenue FROM mart_kpis"


def test_select_runs_read_only_with_row_limit():
    df = engine.run_sql("SELECT * FROM int_carts")
    assert len(df) == engine.ROW_LIMIT


@pytest.mark.skipif(SYNTHETIC, reason="golden number applies to the real data only")
def test_total_revenue_query_is_exact():
    sql = engine.check_sql("SELECT total_revenue FROM mart_kpis")
    assert engine.run_sql(sql).iloc[0, 0] == pytest.approx(61085.33, abs=0.005)
    assert engine.label(sql)[0] == "exact"


def test_product_pageviews_are_an_estimate():
    assert engine.label("SELECT product_title, pageviews FROM mart_holiday_dashboard")[0] == "estimate"


def test_monthly_abandoned_carts_are_not_called_product_matching():
    kind, reasons = engine.label("SELECT abandoned_carts, clean_abandoned_carts FROM fct_checkout_summary")
    assert kind == "estimate" and not any("products by name" in r for r in reasons)


def test_channel_pageviews_are_exact():
    assert engine.label("SELECT channel, pageviews FROM fct_channel_performance")[0] == "exact"
