# Breaking Games Data Pipeline

Breaking Games had six exports (Shopify sales, orders and abandoned checkouts, site referrals, Meta
campaigns and ad sets) that didn't connect, so every question took days of spreadsheet work and the
headline numbers couldn't be trusted. This project turns them into one tested, rebuildable warehouse,
a holiday dashboard, and AI tools that fix the weakest joins with a human approving every suggestion.

## How it fits together

```
 data/raw/*.csv  (6 exports, read-only)            seeds/*.csv  (small, human-approved lookups in Git)
        │                                                  │
        ▼                                                  ▼
   raw_*      loaded as-is, plus _source_file / _loaded_at (lineage)
        │
   stg_*      01_staging.sql        clean names, types, blanks -> NULL; no logic
        │
   dim_* / int_*   02-03            dim_product, dim_referrer, int_carts (one row per cart), int_clean_carts
        │
   fct_*      04_facts.sql          product, channel, campaign, monthly checkout facts
        │
   mart_*     05_mart.sql           mart_holiday_dashboard (one wide row per product) + mart_kpis
        │
   QUALITY GATE  pytest: golden numbers + structure. A failure stops the run.
        │
        ├──► dashboard/  Chart.js page reading data.json
        └──► copilot/    Streamlit Data Copilot (English -> safe SQL)

 AI side loop:  ai/ tools write review/*.csv ──► you approve ──► ai/promote.py ──► seeds/ ──► rebuild
```

## Run it

```bash
python -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt
# put the 6 CSVs in data/raw/ (shopify_sales.csv, shopify_orders.csv, shopify_checkouts.csv,
# referrals.csv, meta_campaigns.csv, meta_ad_sets.csv)

python run_pipeline.py                       # rebuild everything from scratch + tests + dashboard data
python -m http.server 8000 -d dashboard      # dashboard at http://localhost:8000
streamlit run copilot/app.py                 # Data Copilot (needs ANTHROPIC_API_KEY in .env)
```

`run_pipeline.py` deletes `data/warehouse.db`, reloads every raw file, runs `sql/01-05` in order, runs
48 tests, and only then exports the dashboard data. Same input, same output, every time.

## Public demo (synthetic data)

`web/` is a Vercel site: an overview with the before/after table, the dashboard, and the Data Copilot as a
Python serverless function (`web/api/ask.py`). It ships **synthetic data only**: `synthetic/make_sample.py`
invents exports with the same columns and shape, and `synthetic/build_demo.py` runs this same pipeline on
them (golden-number tests skip; all structure tests run) and writes `web/data.json` and `web/db/demo.db`.

```bash
python synthetic/build_demo.py      # rebuild the demo data, then commit web/
```

Deploy: on vercel.com, **Add New → Project → import this repo**, set **Root Directory = `web`**, add the
environment variable `ANTHROPIC_API_KEY` (use a separate key with a spend limit), and deploy. Every push
to `main` redeploys.

## Key findings

| Question | Answer |
|---|---|
| What do we reprint? | Revenue is concentrated: the top 3 products (all *Dwellings of Eldervale*) are **50.5%** of $61,085 revenue, the top 10 are **74.5%**. 11 products are "Print heavy". |
| Did the $37K on Meta work? | Meta spent **$37,200.94** for 113 checkout sessions = **$329 per checkout session**. Organic Search converts **3.9x** better per pageview (6.7x per session) at no media cost. |
| Is 91% abandonment real? | No. 91.2% compares 1,062 carts from 2016–2025 with 93 orders from July 2025 only. Same month on both sides, 28 bot carts removed: **50.8%**. |
| Which ads to cut? | "DA \| Sales" spent $12,917 with no recorded result. Cost per result is only comparable within an objective (Meta's "results" mean different things per campaign). |

Exact vs estimate: revenue, units, spend, orders, carts and channel conversion are exact. Product
pageviews depend on matching products to web pages (now 89 of 99 products, 95.8% of revenue) and bot
removal is a rule, so those are labelled estimates everywhere they appear.

## The quality gate

48 pytest checks run on every build: every golden number (99 products, $61,085.33, 1,062 carts, 28 bot
carts, 50.8%, 91.2%, $37,200.94, $329.21, top-3 Eldervale, 3.9x), unique non-NULL keys, every fact row
linked to its dimension, only the 8 allowed channels, no traffic lost in joins, the mart reconciling to
raw revenue, and the Copilot's SQL safety checks. Break one number on purpose and the run stops with
`QUALITY GATE FAILED`.

## AI tools and their results

Rule for all of them: **AI suggests, a human approves, approved rows become seeds.** No AI tool writes
to the warehouse. Total API spend while building: about $0.06.

| Tool | How | Result |
|---|---|---|
| URL matcher (`ai/url_matcher.py`) | rapidfuzz scores titles vs page handles locally; ≥90 with matching numbers auto-accepts, <60 rejects, the unsure middle goes to Claude Haiku | Products with a page **68 → 89**, pageviews assigned **125,942 → 237,391**, revenue with traffic data **37.8% → 95.8%**. Found the renamed Eldervale pages. Cost $0.002. |
| Referrer labeller (`ai/referrer_labeller.py`) | Claude Haiku labels referrers with the 8 channel definitions, labels hidden | **89.1%** agreement on 422 referrers; **100%** when Claude says high confidence, so review effort goes to the low-confidence rows. Cost $0.012. |
| Bot check (`ai/bot_check.py`) | Isolation Forest (scikit-learn, no API) on 7 per-cart features | Re-finds 14 of the 28 rule-flagged carts in its top 5% and 24 of 28 in its top 10%. Most rule carts are just 6 units of one product, so the `> 5` rule may be catching real bulk buyers: worth checking with the team. |
| Data Copilot (`copilot/`) | Claude Sonnet writes one SQL query from the schema only | Answers "What is total revenue?" with 61,085.33 (exact). SELECT-only, 200-row limit, read-only connection, 5 s timeout, exact/estimate label on every answer. |

## Data access note

For speed, the AI coding assistant worked directly on the real data, and the API tools send only
schema, product titles, page handles and referrer names (no customer data). In production I'd use a
self-hosted open-weight model or a zero-retention enterprise model (AWS Bedrock, Azure OpenAI or an
enterprise Claude plan) and develop against masked or synthetic data.

## Next steps

- Move the SQL layers into **dbt** for lineage graphs and built-in tests; move from SQLite to **DuckDB** or a cloud warehouse.
- A proper **review screen** instead of editing CSVs, and scheduled re-runs of the AI tools on new data.
- **CI** (GitHub Actions) on a small synthetic sample so every push is tested without real data.
- Replace the draft referrer taxonomy with the hand-labelled Project 3 version and re-score the labeller.
- Confirm the reprint thresholds (75% / 95% of revenue, 1,000 pageviews) with the team.

## Project layout

| Path | What it holds |
|---|---|
| `run_pipeline.py` | The one command |
| `bgpipe/` | Shared code: paths, ingest, text matching, DB connection, Claude API wrapper |
| `sql/` | The five numbered SQL layers |
| `seeds/` | Approved lookups: `referrer_channel.csv`, `map_product_handle.csv` |
| `tests/` | The quality gate |
| `dashboard/` | Export script + Chart.js page |
| `copilot/` | Copilot engine + Streamlit app |
| `ai/` | Bot check, URL matcher, referrer labeller, promote script |
| `scripts/bootstrap_seeds.py` | One-time draft of the seeds |
| `review/`, `data/`, `.env` | Local only, never committed |
