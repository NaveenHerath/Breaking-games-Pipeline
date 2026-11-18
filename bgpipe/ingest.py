"""Load raw CSVs and seed CSVs into the warehouse, unchanged.

Raw tables keep every value as TEXT, exactly as exported. All cleaning happens in sql/01_staging.sql,
so any number can be traced back to the raw row it came from. Two lineage columns are added.
"""
from datetime import datetime, timezone

import pandas as pd

from .config import RAW_DIR, RAW_FILES, SEEDS_DIR


def _read_text_csv(path):
    # dtype=str + keep_default_na=False: nothing is converted, blanks stay as ''.
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8", encoding_errors="replace")


def load_raw(conn):
    missing = [f"{name}.csv" for name in RAW_FILES if not (RAW_DIR / f"{name}.csv").exists()]
    if missing:
        raise FileNotFoundError(f"Missing raw file(s) in {RAW_DIR}: {', '.join(missing)}")

    loaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    counts = {}
    for name in RAW_FILES:
        df = _read_text_csv(RAW_DIR / f"{name}.csv")
        df["_source_file"] = f"{name}.csv"
        df["_loaded_at"] = loaded_at
        df.to_sql(f"raw_{name}", conn, if_exists="replace", index=False)
        counts[f"raw_{name}"] = len(df)
    return counts


def load_seeds(conn):
    counts = {}
    for path in sorted(SEEDS_DIR.glob("*.csv")):
        df = _read_text_csv(path)
        df.to_sql(f"seed_{path.stem}", conn, if_exists="replace", index=False)
        counts[f"seed_{path.stem}"] = len(df)
    return counts
