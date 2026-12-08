"""CLI entrypoint to verify PostgreSQL connectivity and initialize 3-tier DDL."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_PROJECT_ROOT), str(_PROJECT_ROOT / "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from database.connection import SCHEMA_SQL_PATH, DatabaseManager  # noqa: E402
from fraud_detection.utils.logger import get_logger  # noqa: E402

logger = get_logger("scripts.init_db")


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for database initialization.

    Returns:
        Parsed `argparse.Namespace`.
    """
    parser = argparse.ArgumentParser(
        description="Initialize the 3-tier PostgreSQL schema (raw, core, analytics)."
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Optional SQLAlchemy database URL overriding DATABASE_URL / config.yaml.",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=SCHEMA_SQL_PATH,
        help="Path to the SQL DDL script (defaults to database/schema.sql).",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only verify database connectivity without applying DDL.",
    )
    return parser.parse_args()


def main() -> None:
    """Connect to PostgreSQL, verify health, and optionally apply `schema.sql`."""
    args = parse_args()
    db = DatabaseManager(url=args.url)
    try:
        if not db.health_check():
            logger.error("Cannot reach database at configured URL.")
            sys.exit(1)
        logger.info("Database connectivity check passed.")

        if args.check_only:
            return

        db.init_schema(schema_path=args.schema)
        logger.info("Database schema initialization complete.")
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
