"""Data Copilot core: the prompt, the SQL safety checks, the exact/estimate label and the query runner.

Standard library only, so the same file runs locally (copilot/engine.py) and in the Vercel function
(web/api/ask.py, where synthetic/build_demo.py copies it as _core.py). Edit it here, nowhere else.

Safety checks, in order:
 1. Claude only sees the schema (table + column names and short notes), never data rows.
 2. The answer must be ONE statement starting with SELECT or WITH; anything that could change
    data (INSERT, UPDATE, DROP, ATTACH, PRAGMA, ...) is rejected before it reaches the database.
 3. The query is wrapped so it returns at most ROW_LIMIT rows.
 4. It runs on a READ-ONLY connection, so even a missed check cannot change the warehouse.
 5. A time limit aborts any query that runs longer than TIME_LIMIT_S seconds.
"""
import re
import sqlite3
import time

ROW_LIMIT = 200
TIME_LIMIT_S = 5
TABLE_PREFIXES = ("dim_", "fct_", "mart_", "int_", "stg_")
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex|truncate)\b", re.I)

NOTES = """Notes:
- Revenue = total_sales (incl. tax). mart_kpis is one row of headline numbers; prefer it for totals.
- mart_holiday_dashboard: one row per product (rank, revenue, share, reprint_bucket, pageviews).
- fct_channel_performance: one row per marketing channel; conversion_rate = checkout sessions / sessions.
- fct_campaign_performance: Meta campaigns; cost_per_result is only comparable within one objective.
- fct_checkout_summary: per month; completed_orders exist for 2025-07 only.
- int_carts: one row per abandoned cart; is_bot = 1 when any line quantity > 5.
- Rates are stored as fractions (0.508 = 50.8%). Money is USD."""

SYSTEM = (
    "You translate business questions about a board game publisher's store data into ONE SQLite "
    "SELECT query over the schema provided. Use only listed tables and columns. Prefer mart_* and fct_* "
    "tables. Return a single statement with no trailing semicolon. If the question cannot be answered "
    "from this schema, return sql as an empty string and explain why in plan."
)
SCHEMA_JSON = {
    "type": "object",
    "properties": {
        "sql": {"type": "string", "description": "one SQLite SELECT/WITH query"},
        "plan": {"type": "string", "description": "one sentence: how the query answers the question"},
    },
    "required": ["sql", "plan"],
    "additionalProperties": False,
}

# Anything that depends on matching products to web pages, or on the bot rule, is an estimate.
ESTIMATE_SIGNALS = {
    "pageviews": "product pageviews depend on matching products to their web pages",
    "sessions": "product traffic depends on matching products to their web pages",
    "has_page_match": "depends on product-to-page matching",
    "is_bot": "bot carts come from a rule (any line quantity > 5), not ground truth",
    "clean": "excludes rule-flagged bot carts",
    "abandoned_carts": "abandoned carts are linked to products by name and exclude rule-flagged bots",
}
PRODUCT_ONLY_SIGNALS = ("pageviews", "sessions", "abandoned_carts")  # exact at channel / month level
PRODUCT_TRAFFIC_TABLES = ("mart_holiday_dashboard", "fct_product_performance", "stg_referrals", "int_referral_traffic")


def schema_text(conn):
    lines = []
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        if table.startswith(TABLE_PREFIXES):
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
            lines.append(f"{table}({', '.join(cols)})")
    return "\n".join(lines) + "\n\n" + NOTES


def build_prompt(schema, question):
    return f"Schema:\n{schema}\n\nQuestion: {question}"


def check_sql(sql):
    """Return a cleaned query or raise ValueError explaining why it was rejected."""
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        raise ValueError("No query was generated.")
    if ";" in sql:
        raise ValueError("Only a single statement is allowed.")
    if not re.match(r"^(select|with)\b", sql, re.I):
        raise ValueError("Only SELECT or WITH queries are allowed.")
    if FORBIDDEN.search(sql):
        raise ValueError(f"Forbidden keyword: {FORBIDDEN.search(sql).group(0).upper()}")
    return sql


def label(sql):
    """('exact', []) or ('estimate', [reasons]) for a query."""
    s = sql.lower()
    product_level = any(t in s for t in PRODUCT_TRAFFIC_TABLES)
    reasons = [why for word, why in ESTIMATE_SIGNALS.items()
               if word in s and (word not in PRODUCT_ONLY_SIGNALS or product_level)]
    return ("estimate", sorted(set(reasons))) if reasons else ("exact", [])


def run_query(conn, sql):
    """Run an already-checked query on a read-only connection. Returns (columns, rows)."""
    deadline = time.time() + TIME_LIMIT_S
    conn.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 10_000)  # non-zero aborts
    try:
        cur = conn.execute(f"SELECT * FROM ({sql}) LIMIT {ROW_LIMIT}")
        return [c[0] for c in cur.description], cur.fetchall()
    except sqlite3.OperationalError as e:
        if "interrupted" in str(e):
            raise ValueError(f"Query took longer than {TIME_LIMIT_S}s and was stopped.") from e
        raise
