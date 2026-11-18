"""Data Copilot engine (local): English question -> one safe SQL query -> result table + exact/estimate label.

    python copilot/engine.py "What is total revenue?"

The prompt and every safety check live in copilot/core.py (shared with the Vercel demo).
This file adds the local pieces: the warehouse connection, the Claude call, and a pandas result.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import (ROW_LIMIT, SCHEMA_JSON, SYSTEM, build_prompt, check_sql,  # noqa: E402,F401
                  label, run_query, schema_text)
from bgpipe import llm  # noqa: E402
from bgpipe.db import connect  # noqa: E402


def run_sql(sql):
    conn = connect(read_only=True)
    try:
        columns, rows = run_query(conn, sql)
    finally:
        conn.close()
    return pd.DataFrame(rows, columns=columns)


def ask(question):
    """Returns dict: question, sql, plan, result (DataFrame or None), label, label_reasons, error."""
    conn = connect(read_only=True)
    try:
        schema = schema_text(conn)
    finally:
        conn.close()
    out = {"question": question, "sql": "", "plan": "", "result": None,
           "label": None, "label_reasons": [], "error": None}
    try:
        answer = llm.ask_json(llm.SONNET, SYSTEM, build_prompt(schema, question), SCHEMA_JSON)
        out["plan"], out["sql"] = answer["plan"], answer["sql"]
        sql = check_sql(answer["sql"])
        out["result"] = run_sql(sql)
        out["label"], out["label_reasons"] = label(sql)
    except (ValueError, RuntimeError, sqlite3.Error) as e:
        out["error"] = str(e)
    return out


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is total revenue?"
    r = ask(q)
    print(f"Q: {q}\nPlan: {r['plan']}\nSQL: {r['sql']}")
    if r["error"]:
        print(f"Rejected / failed: {r['error']}")
    else:
        print(r["result"].to_string(index=False))
        print(f"Label: {r['label'].upper()}" + (f" ({'; '.join(r['label_reasons'])})" if r["label_reasons"] else ""))
    print(f"Cost: {llm.COST}")
