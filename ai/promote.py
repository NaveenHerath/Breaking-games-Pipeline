"""Promote approved URL matches into the seed, rebuild, and show before vs after.

    python ai/promote.py

Reads review/url_suggestions.csv, keeps rows with approved = yes, and appends them to
seeds/map_product_handle.csv, skipping any product that already has a page and any handle another
product already uses (so pageviews are never counted twice). Then reruns run_pipeline.py.
Commit seeds/map_product_handle.csv afterwards: Git history is the audit trail of every decision.
"""
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bgpipe.config import REVIEW_DIR, SEEDS_DIR  # noqa: E402
from bgpipe.db import connect  # noqa: E402

SEED = SEEDS_DIR / "map_product_handle.csv"


def match_stats():
    conn = connect(read_only=True)
    row = conn.execute("""
        SELECT SUM(has_page_match), COUNT(*), SUM(pageviews),
               SUM(CASE WHEN has_page_match THEN revenue ELSE 0 END) / SUM(revenue)
        FROM mart_holiday_dashboard""").fetchone()
    conn.close()
    return {"matched": row[0], "products": row[1], "pageviews": row[2], "revenue_covered": row[3]}


def main():
    review = pd.read_csv(REVIEW_DIR / "url_suggestions.csv", dtype=str).fillna("")
    approved = review[review["approved"].str.strip().str.lower() == "yes"]
    seed = pd.read_csv(SEED, dtype=str)

    titles, handles = set(seed["product_title"]), set(seed["shopify_handle"])
    new_rows, skipped = [], []
    for _, r in approved.iterrows():
        if r["product_title"] in titles:
            skipped.append(f"{r['product_title']} (already has a page)")
        elif not r["handle"] or r["handle"] in handles:
            skipped.append(f"{r['product_title']} -> {r['handle'] or '(empty)'} (handle missing or already used)")
        else:
            new_rows.append({"product_title": r["product_title"], "shopify_handle": r["handle"],
                             "match_method": "ai_" + r["method"]})
            titles.add(r["product_title"])
            handles.add(r["handle"])

    before = match_stats()
    if new_rows:
        pd.concat([seed, pd.DataFrame(new_rows)], ignore_index=True).to_csv(SEED, index=False)
    print(f"Approved rows: {len(approved)} | added to seed: {len(new_rows)} | skipped: {len(skipped)}")
    for s in skipped:
        print(f"  skipped: {s}")

    print("\nRebuilding the pipeline with the new seed...")
    result = subprocess.run([sys.executable, str(ROOT / "run_pipeline.py")], capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout[-3000:], result.stderr[-2000:])
        sys.exit("Pipeline failed after promotion - fix it, or revert seeds/map_product_handle.csv with git.")
    after = match_stats()

    print(f"\n{'':24}{'before':>12}{'after':>12}")
    print(f"{'products with a page':24}{before['matched']:>12}{after['matched']:>12}   (of {after['products']})")
    print(f"{'pageviews assigned':24}{before['pageviews']:>12,}{after['pageviews']:>12,}")
    print(f"{'revenue covered':24}{before['revenue_covered']:>12.1%}{after['revenue_covered']:>12.1%}")


if __name__ == "__main__":
    main()
