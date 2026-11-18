-- =====================================================================================
-- 04 FACTS: record what happened, one table per business question.
-- fct_product_performance  : per product  - sales + traffic to its page + abandoned carts
-- fct_channel_performance  : per channel  - traffic, checkouts, conversion, Meta spend
-- fct_campaign_performance : per campaign - spend, CTR, CPC, cost per result
-- fct_checkout_summary     : per month    - carts, bots, orders, abandonment
-- Sessions = pageviews / pageviews_per_session (exact: Shopify's own definition, verified).
-- =====================================================================================

-- Traffic per referral row, with sessions rebuilt and the channel attached.
DROP TABLE IF EXISTS int_referral_traffic;
CREATE TABLE int_referral_traffic AS
SELECT
    r.referrer,
    d.channel,
    r.landing_page,
    r.product_handle,
    r.pageviews,
    CASE WHEN r.pageviews_per_session > 0
         THEN ROUND(r.pageviews / r.pageviews_per_session) ELSE 0 END AS sessions,
    r.checkout_sessions
FROM stg_referrals r
JOIN dim_referrer d ON d.referrer = r.referrer;

-- ---------------------------------------------------------------- product
DROP TABLE IF EXISTS fct_product_performance;
CREATE TABLE fct_product_performance AS
WITH traffic AS (
    SELECT product_handle,
           SUM(pageviews)                                          AS pageviews,
           SUM(sessions)                                           AS sessions,
           SUM(checkout_sessions)                                  AS checkout_sessions,
           SUM(CASE WHEN channel = 'Meta' THEN pageviews ELSE 0 END) AS meta_pageviews
    FROM int_referral_traffic
    WHERE product_handle IS NOT NULL
    GROUP BY product_handle
),
abandoned AS (
    -- line names are titles at the time of checkout, sometimes with a ' - variant' suffix
    SELECT p.product_id, COUNT(DISTINCT c.cart_id) AS abandoned_carts
    FROM dim_product p
    JOIN stg_shopify_checkouts l
      ON l.line_product_name = p.product_title
      OR l.line_product_name LIKE p.product_title || ' - %'
    JOIN int_clean_carts c ON c.cart_id = l.cart_id
    GROUP BY p.product_id
)
SELECT
    p.product_id,
    s.net_items_sold                                      AS units_sold,
    s.gross_sales,
    s.discounts,
    s.returns,
    s.net_sales,
    s.taxes,
    s.total_sales                                         AS revenue,
    p.shopify_handle IS NOT NULL                          AS has_page_match,
    COALESCE(t.pageviews, 0)                              AS pageviews,          -- estimate: depends on page match
    COALESCE(t.sessions, 0)                               AS sessions,
    COALESCE(t.checkout_sessions, 0)                      AS checkout_sessions,
    COALESCE(t.meta_pageviews, 0)                         AS meta_pageviews,
    COALESCE(a.abandoned_carts, 0)                        AS abandoned_carts
FROM dim_product p
JOIN stg_shopify_sales s ON s.product_title = p.product_title
LEFT JOIN traffic   t ON t.product_handle = p.shopify_handle
LEFT JOIN abandoned a ON a.product_id = p.product_id;

-- ---------------------------------------------------------------- channel
DROP TABLE IF EXISTS fct_channel_performance;
CREATE TABLE fct_channel_performance AS
WITH meta AS (SELECT SUM(spend_usd) AS spend FROM stg_meta_campaigns)
SELECT
    t.channel,
    COUNT(DISTINCT t.referrer)                            AS referrers,
    SUM(t.pageviews)                                      AS pageviews,
    SUM(t.sessions)                                       AS sessions,
    SUM(t.checkout_sessions)                              AS checkout_sessions,
    -- two denominators, both exact: per session is Shopify's definition, per pageview is the older one
    ROUND(1.0 * SUM(t.checkout_sessions) / NULLIF(SUM(t.sessions), 0), 6)  AS conversion_rate,
    ROUND(1.0 * SUM(t.checkout_sessions) / NULLIF(SUM(t.pageviews), 0), 6) AS checkouts_per_pageview,
    CASE WHEN t.channel = 'Meta' THEN (SELECT spend FROM meta) END        AS spend_usd,
    CASE WHEN t.channel = 'Meta'
         THEN ROUND((SELECT spend FROM meta) / NULLIF(SUM(t.checkout_sessions), 0), 2) END
                                                          AS cost_per_checkout_session
FROM int_referral_traffic t
GROUP BY t.channel;

-- ---------------------------------------------------------------- campaign
-- "results" means a different thing per campaign, so objective comes from result_indicator
-- and cost per result is only comparable WITHIN one objective.
DROP TABLE IF EXISTS fct_campaign_performance;
CREATE TABLE fct_campaign_performance AS
SELECT
    ROW_NUMBER() OVER (ORDER BY campaign_name)            AS campaign_id,
    campaign_name,
    CASE result_indicator
        WHEN 'actions:landing_page_view'                    THEN 'Traffic (landing page views)'
        WHEN 'actions:offsite_conversion.fb_pixel_purchase' THEN 'Sales (purchases)'
        WHEN 'actions:offsite_conversion.fb_pixel_add_to_cart' THEN 'Sales (add to cart)'
        WHEN 'reach'                                        THEN 'Awareness (reach)'
        ELSE 'No result recorded'
    END                                                   AS objective,
    spend_usd,
    impressions,
    reach,
    link_clicks,
    results,
    ROUND(1.0 * link_clicks / NULLIF(impressions, 0), 6)  AS ctr,
    ROUND(spend_usd / NULLIF(link_clicks, 0), 4)          AS cpc_usd,
    ROUND(spend_usd / NULLIF(results, 0), 4)              AS cost_per_result_usd,
    spend_usd > 0                                         AS had_spend
FROM stg_meta_campaigns;

-- ---------------------------------------------------------------- checkout
-- The checkout file holds ABANDONED checkouts only (2016-2025); orders exist for July 2025 only.
-- So abandonment can only be measured honestly for a month that has both.
DROP TABLE IF EXISTS fct_checkout_summary;
CREATE TABLE fct_checkout_summary AS
WITH carts AS (
    SELECT cart_month, COUNT(*) AS carts, SUM(is_bot) AS bot_carts, SUM(1 - is_bot) AS clean_carts
    FROM int_carts GROUP BY cart_month
),
orders AS (
    SELECT STRFTIME('%Y-%m', order_date) AS order_month, COUNT(DISTINCT order_name) AS orders
    FROM stg_shopify_orders GROUP BY 1
)
SELECT
    c.cart_month                                          AS month,
    c.carts                                               AS abandoned_carts,
    c.bot_carts,
    c.clean_carts                                         AS clean_abandoned_carts,
    o.orders                                              AS completed_orders,   -- NULL = no order data
    ROUND(1.0 * c.carts       / (c.carts + o.orders), 4)       AS abandonment_rate_raw,
    ROUND(1.0 * c.clean_carts / (c.clean_carts + o.orders), 4) AS abandonment_rate_adjusted
FROM carts c
LEFT JOIN orders o ON o.order_month = c.cart_month;
