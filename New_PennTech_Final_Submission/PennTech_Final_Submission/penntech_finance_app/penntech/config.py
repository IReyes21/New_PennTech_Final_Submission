"""Settings, paths and the SQL file loader. Deployment-specific values come from
environment variables so the same code runs on a laptop, in Docker or in the cloud.
"""
import os
from functools import lru_cache
from pathlib import Path


VERSION = "2.0.0"

# --------------------------------------------------------------- configuration
# Everything deployment-specific comes from environment variables so the same
# code runs on a laptop, in Docker, or on a cloud host.
BASE_DIR = Path(__file__).resolve().parent.parent
JAVA_DIR = BASE_DIR / "java"
RACKET_FILE = BASE_DIR / "racket" / "DSL_1.rkt"
RACKET_RULES_FILE = BASE_DIR / "racket" / "DSL_2.rkt"
SQL_DIR = BASE_DIR / "sql"
WEB_DIR = BASE_DIR / "web"
DB_PATH = os.environ.get("PENNTECH_DB", str(BASE_DIR / "penntech.db"))
OWNER = os.environ.get("PENNTECH_OWNER", "Isaac Reyes")
AI_MODEL = os.environ.get("PENNTECH_AI_MODEL", "claude-sonnet-5-5")
STARTING_CASH = 100_000.0
MAX_EXPRESSION_CHARS = 1000
MAX_WATCHLIST = 30


@lru_cache(maxsize=None)
def read_sql(name):
    """Load a SQL file from the sql/ folder (the SQL lives in .sql files, not in Python)."""
    return (SQL_DIR / name).read_text(encoding="utf-8")
