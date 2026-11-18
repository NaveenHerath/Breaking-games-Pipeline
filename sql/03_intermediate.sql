-- =====================================================================================
-- 03 INTERMEDIATE: reshape staging into the grain the facts need.
-- int_carts       : checkout LINES collapsed to one row per CART
-- int_clean_carts : carts minus bots/tests (any line quantity > {{BOT_QUANTITY_THRESHOLD}})
-- =====================================================================================

DROP TABLE IF EXISTS int_carts;
CREATE TABLE int_carts AS
SELECT
    cart_id,
    MIN(created_at_local)                                 AS created_at_local,
    MIN(created_at_utc)                                   AS created_at_utc,
    STRFTIME('%Y-%m', MIN(created_at_local))              AS cart_month,     -- store-local month
    COUNT(*)                                              AS line_count,
    SUM(line_quantity)                                    AS total_units,
    MAX(line_quantity)                                    AS max_line_quantity,
    COUNT(DISTINCT line_product_name)                     AS distinct_products,
    -- cart-level fields sit on one line only; MAX() picks that single non-blank value
    MAX(subtotal)                                         AS subtotal,
    MAX(total)                                            AS total,
    MAX(shipping_city IS NOT NULL)                        AS has_address,
    MAX(shipping_country)                                 AS shipping_country,
    MAX(source)                                           AS source,
    MAX(risk_level)                                       AS risk_level,
    CASE WHEN MAX(line_quantity) > {{BOT_QUANTITY_THRESHOLD}} THEN 1 ELSE 0 END AS is_bot
FROM stg_shopify_checkouts
GROUP BY cart_id;

DROP TABLE IF EXISTS int_clean_carts;
CREATE TABLE int_clean_carts AS
SELECT *
FROM int_carts
WHERE is_bot = 0;
