-- =====================================================================================
-- 02 DIMENSIONS: describe what things are.
-- dim_product  : one row per product, with its web page handle (from the approved seed)
-- dim_referrer : one row per referrer, with its marketing channel (from the approved seed)
-- Seeds (seed_*) are small hand-reviewed CSVs in seeds/, committed to Git.
-- =====================================================================================

DROP TABLE IF EXISTS dim_product;
CREATE TABLE dim_product AS
SELECT
    ROW_NUMBER() OVER (ORDER BY s.product_title)          AS product_id,
    s.product_title,
    slugify(s.product_title)                              AS product_slug,
    s.product_type,
    s.product_vendor,
    m.shopify_handle,                                     -- NULL = no approved page match yet
    m.match_method                                        -- exact_slug / manual / ai_fuzzy / ai_llm
FROM stg_shopify_sales s
LEFT JOIN seed_map_product_handle m
       ON m.product_title = s.product_title;

DROP TABLE IF EXISTS dim_referrer;
CREATE TABLE dim_referrer AS
SELECT
    ROW_NUMBER() OVER (ORDER BY r.referrer)               AS referrer_id,
    r.referrer,
    t.channel,                                            -- NULL = new referrer, not yet labelled (test fails)
    t.channel_type
FROM (SELECT DISTINCT referrer FROM stg_referrals) r
LEFT JOIN seed_referrer_channel t
       ON t.referrer = r.referrer;
