"""Database connections. SQL files can call slugify() and product_handle() as SQL functions."""
import sqlite3

from .config import WAREHOUSE
from .text import product_handle, slugify


def connect(path=WAREHOUSE, read_only=False):
    """Open the warehouse. read_only=True is used by tests, the dashboard export and the Copilot."""
    if read_only:
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run: python run_pipeline.py")
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(path)
    conn.create_function("slugify", 1, slugify, deterministic=True)
    conn.create_function("product_handle", 1, product_handle, deterministic=True)
    return conn
