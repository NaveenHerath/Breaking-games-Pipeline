"""Build the public demo site's data from SYNTHETIC data only.

    python synthetic/build_demo.py

1. Generate the synthetic exports (synthetic/make_sample.py).
2. Draft seeds for them with the same bootstrap rules as the real project.
3. Run the real run_pipeline.py twice, with BG_* variables pointing at the synthetic files:
     before = exact name matches only      after = plus the AI-approved page matches
   Golden-number tests are skipped (they describe the real data); every structure test still runs.
4. Write web/data.json (dashboard + before/after comparison), web/db/demo.db (read-only Copilot DB),
   web/api/_core.py (copy of copilot/core.py) and web/dashboard.html (copy of dashboard/index.html).
No real data is read at any point.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "synthetic" / "output"
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT / "scripts"))
from bootstrap_seeds import build_product_handle_seed, build_referrer_seed  # noqa: E402

# In the real project these came from the AI URL matcher + human review. On synthetic data the
# renamed pages are known by construction, so the approved matches are written out directly.
AI_APPROVED = [
    ("Hollowmere 2nd Edition: Standard", "hollowmere-standard-edition-core", "ai_llm"),
    ("Hollowmere - EPIC Upgrade Kit", "hollowmere-epic-edition-core", "ai_llm"),
    ("Hollowmere - GRAND Upgrade Kit", "hollowmere-grand-edition-core", "ai_llm"),
    ("Hollowmere - Exclusive Play Mat", "hollowmere-custom-play-mat", "ai_llm"),
    ("Hollowmere - Wyvern Mercenary Mini Expansion", "hollowmere-wyvern-miniature", "ai_llm"),
    ("Panic Stations: Overtime Expansion", "panic-stations-overtime-pack", "ai_llm"),
    ("Tumble Town: Booster Pack", "promo-tumble-town-booster-pack", "ai_fuzzy_auto"),
    ("Cosmic Cupcakes: Sprinkles Expansion", "cosmic-cupcakes-sprinkles", "ai_llm"),
]


def make_seeds(raw, seeds_dir, with_ai):
    seeds_dir.mkdir(parents=True, exist_ok=True)
    referrals = pd.read_csv(raw / "referrals.csv", dtype=str)
    sales = pd.read_csv(raw / "shopify_sales.csv", dtype=str)
    build_referrer_seed(referrals).to_csv(seeds_dir / "referrer_channel.csv", index=False)
    handles = build_product_handle_seed(sales, referrals)
    if with_ai:
        ai = pd.DataFrame(AI_APPROVED, columns=["product_title", "shopify_handle", "match_method"])
        handles = pd.concat([handles, ai], ignore_index=True)
    handles.to_csv(seeds_dir / "map_product_handle.csv", index=False)


def run_pipeline(raw, seeds_dir, warehouse, dashboard_dir):
    env = {**os.environ, "BG_SYNTHETIC": "1", "BG_RAW_DIR": str(raw), "BG_SEEDS_DIR": str(seeds_dir),
           "BG_WAREHOUSE": str(warehouse), "BG_DASHBOARD_DIR": str(dashboard_dir)}
    dashboard_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([sys.executable, str(ROOT / "run_pipeline.py")], env=env, cwd=ROOT,
                            capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout[-4000:], result.stderr[-2000:])
        sys.exit("Pipeline failed on the synthetic data.")
    print(f"  built {warehouse.name}: {result.stdout.strip().splitlines()[-1]}")


def stats(db):
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    one = lambda sql: conn.execute(sql).fetchone()  # noqa: E731
    matched, products, pageviews, covered = one(
        "SELECT SUM(has_page_match), COUNT(*), SUM(pageviews), "
        "SUM(CASE WHEN has_page_match THEN revenue ELSE 0 END) / SUM(revenue) FROM mart_holiday_dashboard")
    k = dict(zip([c[0] for c in conn.execute("SELECT * FROM mart_kpis").description],
                 one("SELECT * FROM mart_kpis")))
    ratio = one("SELECT o.checkouts_per_pageview / m.checkouts_per_pageview FROM fct_channel_performance o, "
                "fct_channel_performance m WHERE o.channel = 'Organic Search' AND m.channel = 'Meta'")[0]
    investigate = one("SELECT COUNT(*) FROM mart_holiday_dashboard WHERE reprint_bucket = 'Investigate'")[0]
    conn.close()
    return {"matched": matched, "products": products, "pageviews": pageviews, "covered": covered,
            "investigate": investigate, "ratio": ratio, **k}


def comparison(b, a):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    return [
        {"area": "Abandonment rate", "before": pct(a["abandonment_naive"]), "after": pct(a["abandonment_adjusted"]),
         "meaning": "The scary number compared years of carts with one month of orders. Same month on both sides, bots removed."},
        {"area": "Products linked to their web page", "before": f"{b['matched']} of {b['products']}",
         "after": f"{a['matched']} of {a['products']}",
         "meaning": "AI matcher found renamed pages; a human approved every match."},
        {"area": "Revenue with traffic data", "before": pct(b["covered"]), "after": pct(a["covered"]),
         "meaning": "The flagship products were invisible before because their pages were renamed."},
        {"area": "Pageviews tied to products", "before": f"{b['pageviews']:,}", "after": f"{a['pageviews']:,}",
         "meaning": "Traffic recovered for product-level conversion analysis."},
        {"area": "Meta spend, judged", "before": f"${a['meta_spend']:,.0f} spent",
         "after": f"${a['meta_cost_per_checkout_session']:,.0f} per checkout",
         "meaning": f"Organic Search converts {a['ratio']:.1f}x better per pageview at no media cost."},
        {"area": "Products to investigate", "before": str(b["investigate"]), "after": str(a["investigate"]),
         "meaning": "Better traffic data exposes products with attention but few sales."},
        {"area": "Automated checks", "before": "0", "after": "every build",
         "meaning": "Keys, joins, channels and reconciliations are tested; a failure stops the run."},
        {"area": "Time to rebuild", "before": "days of spreadsheets", "after": "seconds, one command",
         "meaning": "Same input, same output, every time."},
    ]


def main():
    raw = OUT / "raw"
    subprocess.run([sys.executable, str(ROOT / "synthetic" / "make_sample.py"), str(raw)], check=True)

    print("Building BEFORE (exact name matches only) and AFTER (plus AI-approved matches)")
    make_seeds(raw, OUT / "seeds_before", with_ai=False)
    make_seeds(raw, OUT / "seeds_after", with_ai=True)
    run_pipeline(raw, OUT / "seeds_before", OUT / "before.db", OUT / "dashboard_before")
    run_pipeline(raw, OUT / "seeds_after", OUT / "demo.db", OUT / "dashboard_after")
    before, after = stats(OUT / "before.db"), stats(OUT / "demo.db")

    data = json.loads((OUT / "dashboard_after" / "data.json").read_text(encoding="utf-8"))
    data["dataset"] = "synthetic"
    data["comparison"] = comparison(before, after)
    (WEB / "db").mkdir(parents=True, exist_ok=True)
    (WEB / "api").mkdir(parents=True, exist_ok=True)
    (WEB / "data.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    shutil.copyfile(OUT / "demo.db", WEB / "db" / "demo.db")
    core = (ROOT / "copilot" / "core.py").read_text(encoding="utf-8")
    (WEB / "api" / "_core.py").write_text("# GENERATED by synthetic/build_demo.py from copilot/core.py - do not edit.\n"
                                          + core, encoding="utf-8")
    shutil.copyfile(ROOT / "dashboard" / "index.html", WEB / "dashboard.html")

    print("\nBefore -> after (synthetic):")
    for row in data["comparison"]:
        print(f"  {row['area']:<36}{row['before']:>22}  ->  {row['after']}")
    print(f"\nWrote web/data.json, web/db/demo.db ({(WEB / 'db' / 'demo.db').stat().st_size / 1e6:.1f} MB), "
          "web/api/_core.py, web/dashboard.html")


if __name__ == "__main__":
    main()
