"""Unit tests for API and migration parity checks."""

from __future__ import annotations

from database.connection import SCHEMA_SQL_PATH
from fraud_detection.config import PROJECT_ROOT


def test_initial_migration_matches_schema_sql() -> None:
    """Verify `001_initial_3tier_schema.sql` matches `database/schema.sql`."""
    migration_path = (
        PROJECT_ROOT / "database" / "migrations" / "001_initial_3tier_schema.sql"
    )
    assert migration_path.exists()
    assert migration_path.read_text(encoding="utf-8") == SCHEMA_SQL_PATH.read_text(
        encoding="utf-8"
    )
