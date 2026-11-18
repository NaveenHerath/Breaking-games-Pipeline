"""Project paths and constants. Everything is relative to the repo root, so nothing is hard-coded.

Defaults point at the real data. The synthetic demo build (synthetic/build_demo.py) overrides them
with BG_* environment variables, so the exact same pipeline code builds both.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _path(env_name, default):
    return Path(os.environ[env_name]) if os.environ.get(env_name) else default


RAW_DIR = _path("BG_RAW_DIR", ROOT / "data" / "raw")
WAREHOUSE = _path("BG_WAREHOUSE", ROOT / "data" / "warehouse.db")
SEEDS_DIR = _path("BG_SEEDS_DIR", ROOT / "seeds")
SQL_DIR = ROOT / "sql"
REVIEW_DIR = ROOT / "review"
DASHBOARD_DIR = _path("BG_DASHBOARD_DIR", ROOT / "dashboard")
SYNTHETIC = os.environ.get("BG_SYNTHETIC") == "1"   # skips golden-number tests (they describe real data)

# The six raw exports the pipeline expects. A missing file stops the run.
RAW_FILES = [
    "shopify_sales",
    "shopify_orders",
    "shopify_checkouts",
    "referrals",
    "meta_campaigns",
    "meta_ad_sets",
]

# The eight allowed marketing channels (the referrer taxonomy must use only these).
CHANNELS = [
    "Direct",
    "Organic Search",
    "Paid Ads",
    "Meta",
    "Other Social",
    "Email",
    "Referral",
    "Internal",
]

# A cart with any line quantity above this is treated as a bot / test cart.
BOT_QUANTITY_THRESHOLD = 5
