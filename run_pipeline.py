"""Rebuild the whole warehouse from the raw CSVs with one command:

    python run_pipeline.py

Steps: delete data/warehouse.db -> load raw CSVs -> load seeds -> run sql/*.sql in order
       -> print row counts and headline numbers -> run the test suite (quality gate)
       -> export dashboard/data.json (only if every test passed).
If any test fails the run stops with exit code 1 and nothing downstream (dashboard export) runs.
"""
import subprocess
import sys
import time

from bgpipe.config import BOT_QUANTITY_THRESHOLD, SQL_DIR, WAREHOUSE
from bgpipe.db import connect
from bgpipe.ingest import load_raw, load_seeds
from dashboard.export_data import main as export_dashboard

# Values substituted into the SQL files, like dbt variables: {{NAME}} -> value.
SQL_VARS = {"BOT_QUANTITY_THRESHOLD": BOT_QUANTITY_THRESHOLD}


def run_sql_files(conn):
    for path in sorted(SQL_DIR.glob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        for name, value in SQL_VARS.items():
            sql = sql.replace("{{" + name + "}}", str(value))
        conn.executescript(sql)
        print(f"  ran {path.name}")


def print_counts(conn, prefixes=("raw_", "seed_", "stg_", "dim_", "int_", "fct_", "mart_")):
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for prefix in prefixes:
        for t in sorted(x for x in tables if x.startswith(prefix)):
            n = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            print(f"  {t:<28}{n:>8,}")


def print_headline(conn):
    cur = conn.execute("SELECT * FROM mart_kpis")
    row = dict(zip([c[0] for c in cur.description], cur.fetchone()))
    for key, value in row.items():
        print(f"  {key:<34}{value}")


def main():
    start = time.time()
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    if WAREHOUSE.exists():
        WAREHOUSE.unlink()  # rebuild from scratch every time: no hidden state

    conn = connect()
    try:
        print("1. Loading raw CSVs")
        load_raw(conn)
        print("2. Loading seeds")
        load_seeds(conn)
        print("3. Running SQL layers")
        run_sql_files(conn)
        conn.commit()
        print("\nRow counts")
        print_counts(conn)
        print("\nHeadline numbers (mart_kpis)")
        print_headline(conn)
    finally:
        conn.close()

    print("\n4. Quality gate (pytest)")
    result = subprocess.run([sys.executable, "-m", "pytest"])
    if result.returncode != 0:
        print("\nQUALITY GATE FAILED: the numbers above are NOT trustworthy. Fix the failing test(s) first.")
        return 1

    print("\n5. Exporting dashboard data")
    export_dashboard()

    print(f"\nAll tests passed. Built {WAREHOUSE.name} in {time.time() - start:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
