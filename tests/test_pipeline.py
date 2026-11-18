"""Quality gate. Two kinds of test:

* Golden numbers (meaning): totals verified in earlier projects must still come out exactly.
* Structure: keys are unique and not NULL, every fact row links to a dimension row,
  channels are only the allowed 8, the mart has one row per product.

Run on its own with `pytest`, or automatically at the end of `python run_pipeline.py`.
"""
import pytest

from bgpipe.config import CHANNELS, SYNTHETIC
from bgpipe.db import connect

# Golden numbers describe the REAL data; the synthetic demo build skips them (structure tests still run).
golden = pytest.mark.skipif(SYNTHETIC, reason="golden numbers apply to the real data only")


@pytest.fixture(scope="module")
def db():
    conn = connect(read_only=True)
    yield conn
    conn.close()


def one(db, sql):
    return db.execute(sql).fetchone()[0]


def kpi(db, column):
    return one(db, f"SELECT {column} FROM mart_kpis")


# ----------------------------------------------------------------- golden numbers
@golden
def test_99_products(db):
    assert one(db, "SELECT COUNT(*) FROM dim_product") == 99


@golden
def test_total_revenue(db):
    assert kpi(db, "total_revenue") == pytest.approx(61085.33, abs=0.005)


@golden
def test_1062_carts(db):
    assert one(db, "SELECT COUNT(*) FROM int_carts") == 1062


@golden
def test_28_bot_carts(db):
    assert one(db, "SELECT SUM(is_bot) FROM int_carts") == 28


@golden
def test_july_adjusted_abandonment(db):
    july = db.execute(
        "SELECT clean_abandoned_carts, completed_orders, abandonment_rate_adjusted "
        "FROM fct_checkout_summary WHERE month = '2025-07'"
    ).fetchone()
    assert july[0] == 96 and july[1] == 93
    assert july[2] == pytest.approx(0.508, abs=0.0005)


@golden
def test_naive_abandonment(db):
    assert kpi(db, "abandonment_naive") == pytest.approx(0.912, abs=0.0005)


@golden
def test_meta_spend(db):
    assert one(db, "SELECT SUM(spend_usd) FROM stg_meta_campaigns") == pytest.approx(37200.94, abs=0.005)


@golden
def test_meta_cost_per_checkout_session(db):
    assert kpi(db, "meta_checkout_sessions") == 113
    assert kpi(db, "meta_cost_per_checkout_session") == pytest.approx(329.21, abs=0.01)


@golden
def test_top3_are_eldervale_and_revenue_shares(db):
    top3 = [r[0] for r in db.execute(
        "SELECT product_title FROM mart_holiday_dashboard WHERE revenue_rank <= 3")]
    assert len(top3) == 3 and all("Eldervale" in t for t in top3)
    assert kpi(db, "top3_revenue_share") == pytest.approx(0.505, abs=0.001)
    assert kpi(db, "top10_revenue_share") == pytest.approx(0.745, abs=0.001)


@golden
def test_organic_search_beats_meta_per_pageview(db):
    ratio = one(db, """
        SELECT o.checkouts_per_pageview / m.checkouts_per_pageview
        FROM fct_channel_performance o, fct_channel_performance m
        WHERE o.channel = 'Organic Search' AND m.channel = 'Meta'""")
    assert ratio == pytest.approx(3.9, abs=0.1)


# ----------------------------------------------------------------- structure
@pytest.mark.parametrize("name", ["shopify_sales", "shopify_orders", "shopify_checkouts",
                                  "referrals", "meta_campaigns", "meta_ad_sets"])
def test_staging_keeps_every_raw_row(db, name):
    assert one(db, f"SELECT COUNT(*) FROM stg_{name}") == one(db, f"SELECT COUNT(*) FROM raw_{name}")


@pytest.mark.parametrize("table,key", [
    ("dim_product", "product_id"),
    ("dim_product", "product_title"),
    ("dim_referrer", "referrer"),
    ("int_carts", "cart_id"),
    ("fct_product_performance", "product_id"),
    ("fct_channel_performance", "channel"),
    ("fct_campaign_performance", "campaign_id"),
    ("fct_checkout_summary", "month"),
    ("mart_holiday_dashboard", "product_id"),
])
def test_key_is_unique_and_not_null(db, table, key):
    nulls = one(db, f"SELECT COUNT(*) FROM {table} WHERE {key} IS NULL")
    dupes = one(db, f"SELECT COUNT(*) - COUNT(DISTINCT {key}) FROM {table}")
    assert nulls == 0, f"{table}.{key} has {nulls} NULLs"
    assert dupes == 0, f"{table}.{key} has {dupes} duplicates"


@pytest.mark.parametrize("child", ["fct_product_performance", "mart_holiday_dashboard"])
def test_product_facts_link_to_dim_product(db, child):
    orphans = one(db, f"""
        SELECT COUNT(*) FROM {child} c
        LEFT JOIN dim_product p ON p.product_id = c.product_id
        WHERE p.product_id IS NULL""")
    assert orphans == 0


def test_every_referrer_has_a_channel(db):
    missing = [r[0] for r in db.execute("SELECT referrer FROM dim_referrer WHERE channel IS NULL")]
    assert not missing, f"new referrers missing from seeds/referrer_channel.csv: {missing[:10]}"


@pytest.mark.parametrize("table", ["dim_referrer", "fct_channel_performance", "seed_referrer_channel"])
def test_channels_are_only_the_allowed_8(db, table):
    found = {r[0] for r in db.execute(f"SELECT DISTINCT channel FROM {table}")}
    assert found <= set(CHANNELS), f"unexpected channels: {found - set(CHANNELS)}"


def test_eight_channels_in_use(db):
    assert one(db, "SELECT COUNT(*) FROM fct_channel_performance") == 8


def test_traffic_is_not_lost_in_channel_join(db):
    assert one(db, "SELECT SUM(pageviews) FROM fct_channel_performance") == \
           one(db, "SELECT SUM(pageviews) FROM stg_referrals")


def test_mart_one_row_per_product_and_revenue_reconciles(db):
    assert one(db, "SELECT COUNT(*) FROM mart_holiday_dashboard") == one(db, "SELECT COUNT(*) FROM dim_product")
    assert one(db, "SELECT SUM(revenue) FROM mart_holiday_dashboard") == \
           pytest.approx(one(db, "SELECT SUM(total_sales) FROM stg_shopify_sales"), abs=0.01)
    assert one(db, "SELECT MAX(cumulative_pct) FROM mart_holiday_dashboard") == pytest.approx(1.0, abs=1e-6)


def test_seed_handles_point_at_real_products(db):
    orphans = one(db, """
        SELECT COUNT(*) FROM seed_map_product_handle m
        LEFT JOIN dim_product p ON p.product_title = m.product_title
        WHERE p.product_id IS NULL""")
    dupes = one(db, "SELECT COUNT(*) - COUNT(DISTINCT product_title) FROM seed_map_product_handle")
    assert orphans == 0 and dupes == 0
