# Breaking Games pipeline (fast track)
Stack: Windows, Python, SQLite, pandas, Chart.js, Streamlit, Anthropic API, pytest.
Raw data: data/raw/*.csv (read-only, never edit). Old work for reference only: data/archive/breaking_games.db.
Output database: data/warehouse.db, rebuilt from scratch by run_pipeline.py.
Layers: raw_* -> stg_* -> dim_* / int_* -> fct_* -> mart_holiday_dashboard. SQL lives in sql/ as numbered files.
Seeds: seeds/*.csv are small hand-approved lookup tables (committed to Git), loaded as seed_* tables.
Golden numbers: 99 products; revenue 61,085.33 (sum of total_sales); 1,062 carts; 28 bot carts (any line quantity > 5); July 2025 adjusted abandonment 50.8% (96 / (96 + 93)); naive abandonment 91.2% (1 - 93/1,062); Meta spend 37,200.94; Meta cost per checkout session ~329 (facebook + instagram = 113 sessions); 8 channels; top 3 products are Eldervale lines (~50.5% of revenue), top 10 ~74.5%; Organic Search converts ~3.9x Meta per pageview (6.7x per session).
Rules: show aggregates, not row dumps. Explain every change in plain English. Stop and ask if a golden number doesn't match.
Git: commits are authored by Naveen only, one plain sentence, no AI attribution. Ask before committing or pushing.
