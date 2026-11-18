# 10-minute presentation: 6 slides

| # | Slide | Time | What to show | The sentence to say |
|---|---|---|---|---|
| 1 | The problem | 1 min | Six export logos, no arrows between them | "Breaking Games had six exports that didn't connect, so every question took days and the headline numbers, like 91% abandonment, couldn't be trusted." |
| 2 | The pipeline | 2 min | The layer diagram from the README; run `python run_pipeline.py` live (about 5 seconds) | "One command rebuilds everything from the raw files, raw to staging to dimensions to facts to one dashboard table, and 48 tests have to pass before any number reaches the dashboard." |
| 3 | Data access trade-off | 1 min | Two columns: what I did / what production would do | "For speed I gave the AI assistant direct access to the data; in production I'd use a self-hosted or zero-retention model and develop on masked data." |
| 4 | Findings | 3 min | Dashboard: Pareto chart, channels panel, abandonment panel | "Three Eldervale products earn half of all revenue, Organic Search converts 3.9 times better than the $37K Meta spend at $329 per checkout, and real abandonment is 50.8%, not 91%." |
| 5 | Live demo | 2 min | One dashboard panel, then ask the Copilot "What is total revenue?" and open the SQL | "Mike can ask in plain English and see the exact SQL and whether the answer is exact or an estimate, and the AI tools lifted product traffic coverage from 38% to 96% of revenue with me approving every match." |
| 6 | What's next | 1 min | dbt, DuckDB, review screen, CI; data I wish I had | "Next is dbt and a cloud warehouse, a review screen for the AI suggestions, and full-year order data so abandonment can be measured every month, not just July." |

Backup: a 2-minute screen recording of the dashboard and one Copilot question, in case the live demo fails.

Be ready for Mike's three questions on every number: where did it come from, what if it's off, and what would change your mind.
