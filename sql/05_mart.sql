-- =====================================================================================
-- 05 MART: pre-joined, dashboard-ready tables. The dashboard reads these and never joins.
-- mart_holiday_dashboard : one wide row per product
-- mart_kpis              : one row of headline numbers
--
-- Reprint bucket rule (evaluated top to bottom, first match wins). Thresholds live in `rules`.
--   Print heavy  : the products that together make the first 75% of revenue (Pareto head)
--   Print light  : the next band, up to 95% of revenue, with at least 5 units sold
--   Investigate  : real demand signal but weak sales (>= 1,000 pageviews), or zero/negative revenue
--   Don't print  : everything else (the long tail)
-- =====================================================================================

DROP TABLE IF EXISTS mart_holiday_dashboard;
CREATE TABLE mart_holiday_dashboard AS
WITH rules AS (
    SELECT 0.75 AS heavy_until, 0.95 AS light_until, 5 AS light_min_units, 1000 AS investigate_pageviews
),
ranked AS (
    SELECT
        f.*,
        RANK() OVER (ORDER BY f.revenue DESC, f.product_id)  AS revenue_rank,
        f.revenue / SUM(f.revenue) OVER ()                  AS pct_of_revenue,
        SUM(f.revenue) OVER (ORDER BY f.revenue DESC, f.product_id
                             ROWS UNBOUNDED PRECEDING) / SUM(f.revenue) OVER () AS cumulative_pct
    FROM fct_product_performance f
)
SELECT
    p.product_id,
    p.product_title,
    p.product_type,
    p.shopify_handle,
    r.revenue_rank,
    ROUND(r.revenue, 2)                                   AS revenue,
    r.units_sold,
    ROUND(r.revenue / NULLIF(r.units_sold, 0), 2)         AS avg_revenue_per_unit,
    ROUND(r.pct_of_revenue, 6)                            AS pct_of_revenue,
    ROUND(r.cumulative_pct, 6)                            AS cumulative_pct,
    CASE
        WHEN r.cumulative_pct - r.pct_of_revenue < x.heavy_until           THEN 'Print heavy'
        WHEN r.cumulative_pct - r.pct_of_revenue < x.light_until
             AND r.units_sold >= x.light_min_units                         THEN 'Print light'
        WHEN r.pageviews >= x.investigate_pageviews OR r.revenue <= 0      THEN 'Investigate'
        ELSE 'Don''t print'
    END                                                   AS reprint_bucket,
    r.has_page_match,
    r.pageviews,                                          -- estimate (depends on product-page match)
    r.sessions,
    r.checkout_sessions,
    r.meta_pageviews,
    r.abandoned_carts
FROM ranked r
JOIN dim_product p ON p.product_id = r.product_id
CROSS JOIN rules x
ORDER BY r.revenue_rank;

DROP TABLE IF EXISTS mart_kpis;
CREATE TABLE mart_kpis AS
WITH july AS (SELECT * FROM fct_checkout_summary WHERE month = '2025-07'),
all_carts AS (SELECT COUNT(*) AS carts, SUM(is_bot) AS bots FROM int_carts),
meta AS (SELECT * FROM fct_channel_performance WHERE channel = 'Meta')
SELECT
    (SELECT COUNT(*)               FROM mart_holiday_dashboard)                         AS products,
    (SELECT ROUND(SUM(revenue), 2) FROM mart_holiday_dashboard)                         AS total_revenue,
    (SELECT ROUND(SUM(pct_of_revenue), 4) FROM mart_holiday_dashboard WHERE revenue_rank <= 3)  AS top3_revenue_share,
    (SELECT ROUND(SUM(pct_of_revenue), 4) FROM mart_holiday_dashboard WHERE revenue_rank <= 10) AS top10_revenue_share,
    a.carts                                                                             AS abandoned_carts_all_time,
    a.bots                                                                              AS bot_carts_all_time,
    j.completed_orders                                                                  AS july_orders,
    j.clean_abandoned_carts                                                             AS july_clean_carts,
    -- naive: what the raw files suggest (all-time carts vs one month of orders)
    ROUND(1 - 1.0 * j.completed_orders / a.carts, 4)                                    AS abandonment_naive,
    -- adjusted: same month on both sides, bots removed
    j.abandonment_rate_adjusted                                                         AS abandonment_adjusted,
    ROUND(m.spend_usd, 2)                                                               AS meta_spend,
    m.checkout_sessions                                                                 AS meta_checkout_sessions,
    m.cost_per_checkout_session                                                         AS meta_cost_per_checkout_session
FROM all_carts a
CROSS JOIN july j
CROSS JOIN meta m;
