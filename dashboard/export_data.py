"""Export the numbers the dashboard shows into dashboard/data.json.

Reads ONLY mart_* and fct_* tables (read-only), so every number on the page is one the
test suite has already checked. Called automatically at the end of run_pipeline.py.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bgpipe.config import DASHBOARD_DIR  # noqa: E402
from bgpipe.db import connect  # noqa: E402

BUCKET_REASONS = {
    "Print heavy": "Together these make the first 75% of revenue.",
    "Print light": "Next band up to 95% of revenue, with at least 5 units sold.",
    "Investigate": "Traffic (1,000+ pageviews) but weak sales, or zero/negative revenue.",
    "Don't print": "Long tail: small revenue and little demand signal.",
}


def rows(conn, sql):
    cur = conn.execute(sql)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def build(conn):
    kpis = rows(conn, "SELECT * FROM mart_kpis")[0]
    products = rows(conn, """
        SELECT revenue_rank, product_title, product_type, revenue, units_sold, avg_revenue_per_unit,
               pct_of_revenue, cumulative_pct, reprint_bucket, has_page_match, pageviews,
               meta_pageviews, abandoned_carts
        FROM mart_holiday_dashboard ORDER BY revenue_rank""")
    channels = rows(conn, """
        SELECT channel, pageviews, sessions, checkout_sessions, conversion_rate,
               checkouts_per_pageview, spend_usd, cost_per_checkout_session
        FROM fct_channel_performance ORDER BY conversion_rate DESC""")
    campaigns = rows(conn, """
        SELECT campaign_name, objective, spend_usd, impressions, link_clicks, results,
               ctr, cpc_usd, cost_per_result_usd
        FROM fct_campaign_performance WHERE had_spend ORDER BY objective, cost_per_result_usd""")
    match = rows(conn, """
        SELECT SUM(has_page_match) AS matched, COUNT(*) AS products,
               SUM(CASE WHEN has_page_match THEN revenue ELSE 0 END) / SUM(revenue) AS revenue_covered
        FROM mart_holiday_dashboard""")[0]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kpis": kpis,
        "products": products,
        "bucket_reasons": BUCKET_REASONS,
        "channels": channels,
        "campaigns": campaigns,
        "page_match": match,
    }


def main():
    conn = connect(read_only=True)
    try:
        data = build(conn)
    finally:
        conn.close()
    out = DASHBOARD_DIR / "data.json"
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"  wrote {out.relative_to(DASHBOARD_DIR.parent)} ({len(data['products'])} products)")


if __name__ == "__main__":
    main()
