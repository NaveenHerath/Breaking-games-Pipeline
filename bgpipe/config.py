"""Project paths and constants. Everything is relative to the repo root, so nothing is hard-coded."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
WAREHOUSE = ROOT / "data" / "warehouse.db"
SEEDS_DIR = ROOT / "seeds"
SQL_DIR = ROOT / "sql"
REVIEW_DIR = ROOT / "review"
DASHBOARD_DIR = ROOT / "dashboard"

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
