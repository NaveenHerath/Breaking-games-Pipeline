-- =====================================================================================
-- 01 STAGING: one clean table per raw file.
-- Only renames, type casts, trimming and blank -> NULL. No joins, no filters, no logic,
-- so every later number can be traced back to a raw row.
-- (Raw tables are loaded as TEXT; NULLIF(TRIM(x), '') turns blanks into NULL.)
-- =====================================================================================

DROP TABLE IF EXISTS stg_shopify_sales;
CREATE TABLE stg_shopify_sales AS
SELECT
    TRIM(product_title)                                   AS product_title,
    NULLIF(TRIM(product_vendor), '')                      AS product_vendor,
    LOWER(NULLIF(TRIM(product_type), ''))                 AS product_type,   -- 'Game' and 'game' become one
    CAST(net_items_sold AS INTEGER)                       AS net_items_sold,
    CAST(gross_sales    AS REAL)                          AS gross_sales,
    CAST(discounts      AS REAL)                          AS discounts,      -- stored negative
    CAST(returns        AS REAL)                          AS returns,        -- stored negative
    CAST(net_sales      AS REAL)                          AS net_sales,
    CAST(taxes          AS REAL)                          AS taxes,
    CAST(total_sales    AS REAL)                          AS total_sales     -- the reported revenue
FROM raw_shopify_sales;

DROP TABLE IF EXISTS stg_shopify_orders;
CREATE TABLE stg_shopify_orders AS
SELECT
    DATE(day)                                             AS order_date,
    TRIM(sale_id)                                         AS sale_id,
    TRIM(order_name)                                      AS order_name,
    NULLIF(TRIM(product_title), '')                       AS product_title,  -- NULL = shipping/tax line
    CAST(gross_sales      AS REAL)                        AS gross_sales,
    CAST(discounts        AS REAL)                        AS discounts,
    CAST(returns          AS REAL)                        AS returns,
    CAST(net_sales        AS REAL)                        AS net_sales,
    CAST(shipping_charges AS REAL)                        AS shipping_charges,
    CAST(return_fees      AS REAL)                        AS return_fees,
    CAST(taxes            AS REAL)                        AS taxes,
    CAST(total_sales      AS REAL)                        AS total_sales
FROM raw_shopify_orders;

-- Checkouts stay at LINE grain here (one row per product line). Collapsing to carts is int_carts.
DROP TABLE IF EXISTS stg_shopify_checkouts;
CREATE TABLE stg_shopify_checkouts AS
SELECT
    TRIM(name)                                            AS cart_id,
    NULLIF(TRIM(customer_id), '')                         AS customer_id,
    NULLIF(TRIM(fulfillment_status), '')                  AS fulfillment_status,
    NULLIF(TRIM(accepts_marketing), '')                   AS accepts_marketing,
    NULLIF(TRIM(currency), '')                            AS currency,
    CAST(NULLIF(TRIM(subtotal), '') AS REAL)              AS subtotal,       -- cart-level: first line only
    CAST(NULLIF(TRIM(shipping), '') AS REAL)              AS shipping,
    CAST(NULLIF(TRIM(taxes),    '') AS REAL)              AS taxes,
    CAST(NULLIF(TRIM(total),    '') AS REAL)              AS total,
    NULLIF(TRIM(discount_code), '')                       AS discount_code,
    CAST(NULLIF(TRIM(discount_amount), '') AS REAL)       AS discount_amount,
    NULLIF(TRIM(shipping_method), '')                     AS shipping_method,
    -- raw looks like '2025-06-08 02:55:35 -0400': keep store-local time, and UTC via the offset
    DATETIME(SUBSTR(NULLIF(TRIM(created_at), ''), 1, 19)) AS created_at_local,
    DATETIME(SUBSTR(TRIM(created_at), 1, 19) || SUBSTR(TRIM(created_at), 21, 3)
             || ':' || SUBSTR(TRIM(created_at), 24, 2))   AS created_at_utc,
    CAST(NULLIF(TRIM(lineitem_quantity), '') AS INTEGER)  AS line_quantity,
    NULLIF(TRIM(lineitem_name), '')                       AS line_product_name,
    CAST(NULLIF(TRIM(lineitem_price), '') AS REAL)        AS line_price,
    NULLIF(TRIM(lineitem_sku), '')                        AS line_sku,
    NULLIF(TRIM(shipping_city), '')                       AS shipping_city,
    NULLIF(TRIM(shipping_province), '')                   AS shipping_province,
    NULLIF(TRIM(shipping_country), '')                    AS shipping_country,
    NULLIF(TRIM(billing_country), '')                     AS billing_country,
    NULLIF(TRIM(risk_level), '')                          AS risk_level,
    NULLIF(TRIM(source), '')                              AS source
FROM raw_shopify_checkouts;

-- Referrals: one row per (referrer, landing page). The same page repeats once per referrer.
DROP TABLE IF EXISTS stg_referrals;
CREATE TABLE stg_referrals AS
SELECT
    COALESCE(LOWER(NULLIF(TRIM(referrer), '')), '(direct)') AS referrer,
    NULLIF(TRIM(landing_page), '')                        AS landing_page,
    product_handle(landing_page)                          AS product_handle, -- NULL if not a /products/ page
    CAST(pageviews AS INTEGER)                            AS pageviews,
    CAST(NULLIF(TRIM(pageviews_per_session), '') AS REAL) AS pageviews_per_session,
    CAST(NULLIF(TRIM(added_to_cart_rate), '') AS REAL)    AS added_to_cart_rate,
    CAST(NULLIF(TRIM(conversion_rate), '') AS REAL)       AS conversion_rate,
    CAST(NULLIF(TRIM(bounce_rate), '') AS REAL)           AS bounce_rate,
    CAST(checkout_sessions AS INTEGER)                    AS checkout_sessions
FROM raw_referrals;

DROP TABLE IF EXISTS stg_meta_campaigns;
CREATE TABLE stg_meta_campaigns AS
SELECT
    DATE(reporting_starts)                                AS reporting_start,
    DATE(reporting_ends)                                  AS reporting_end,
    TRIM(campaign_name)                                   AS campaign_name,
    NULLIF(TRIM(delivery_status), '')                     AS delivery_status,
    CAST(NULLIF(TRIM(results), '') AS REAL)               AS results,
    NULLIF(TRIM(result_indicator), '')                    AS result_indicator,  -- what "results" counts
    CAST(NULLIF(TRIM(reach), '') AS INTEGER)              AS reach,
    CAST(NULLIF(TRIM(spend_usd), '') AS REAL)             AS spend_usd,
    CAST(NULLIF(TRIM(impressions), '') AS INTEGER)        AS impressions,
    CAST(NULLIF(TRIM(link_clicks), '') AS INTEGER)        AS link_clicks,
    CAST(NULLIF(TRIM(clicks_all), '') AS INTEGER)         AS clicks_all
FROM raw_meta_campaigns;

DROP TABLE IF EXISTS stg_meta_ad_sets;
CREATE TABLE stg_meta_ad_sets AS
SELECT
    DATE(reporting_starts)                                AS reporting_start,
    DATE(reporting_ends)                                  AS reporting_end,
    TRIM(ad_set_name)                                     AS ad_set_name,
    NULLIF(TRIM(delivery_status), '')                     AS delivery_status,
    CAST(NULLIF(TRIM(results), '') AS REAL)               AS results,
    NULLIF(TRIM(result_indicator), '')                    AS result_indicator,
    CAST(NULLIF(TRIM(reach), '') AS INTEGER)              AS reach,
    CAST(NULLIF(TRIM(spend_usd), '') AS REAL)             AS spend_usd,
    CAST(NULLIF(TRIM(impressions), '') AS INTEGER)        AS impressions,
    CAST(NULLIF(TRIM(link_clicks), '') AS INTEGER)        AS link_clicks,
    CAST(NULLIF(TRIM(clicks_all), '') AS INTEGER)         AS clicks_all
FROM raw_meta_ad_sets;
