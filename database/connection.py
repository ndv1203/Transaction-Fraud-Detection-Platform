"""Database connection, engine lifecycle, and DDL initialization for PostgreSQL."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fraud_detection.config import PROJECT_ROOT, load_config
from fraud_detection.utils.logger import get_logger

logger = get_logger(__name__)

SCHEMA_SQL_PATH = PROJECT_ROOT / "database" / "schema.sql"


def load_schema_sql(schema_path: str | Path = SCHEMA_SQL_PATH) -> str:
    """Read the 3-tier PostgreSQL DDL script (`database/schema.sql`).

    Args:
        schema_path: Path to the SQL DDL file.

    Returns:
        Full SQL script contents as a UTF-8 string.

    Raises:
        FileNotFoundError: If `schema_path` does not exist.
    """
    path = Path(schema_path)
    if not path.exists():
        raise FileNotFoundError(f"Database DDL file not found: {path}")
    return path.read_text(encoding="utf-8")


class DatabaseManager:
    """Manage SQLAlchemy engines, transactional sessions, and schema initialization."""

    def __init__(self, url: str | None = None, echo: bool | None = None) -> None:
        """Initialize the database manager from arguments or project settings.

        Args:
            url: Optional SQLAlchemy database URL. Falls back to `DATABASE_URL`
                or `configs/config.yaml`.
            echo: Optional SQLAlchemy SQL logging flag.
        """
        cfg = load_config()
        self.url = url or cfg.database.url
        self.echo = cfg.database.echo if echo is None else echo
        self._engine: Any = None
        self._session_factory: Any = None

    @property
    def engine(self) -> Any:
        """Lazily initialize and return a SQLAlchemy `Engine`."""
        if self._engine is None:
            try:
                from sqlalchemy import create_engine
            except ImportError as exc:
                raise RuntimeError(
                    "SQLAlchemy is required to open a live database connection. "
                    "Install it via `uv add sqlalchemy psycopg[binary]`."
                ) from exc
            self._engine = create_engine(
                self.url, echo=self.echo, pool_pre_ping=True
            )
        return self._engine

    @contextmanager
    def session(self) -> Iterator[Any]:
        """Provide a transactional SQLAlchemy session scope.

        Yields:
            Active SQLAlchemy `Session` that commits on success or rolls back
            on exception.
        """
        if self._session_factory is None:
            from sqlalchemy.orm import sessionmaker

            self._session_factory = sessionmaker(
                bind=self.engine, autoflush=False, autocommit=False
            )
        sess = self._session_factory()
        try:
            yield sess
            sess.commit()
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

    def health_check(self) -> bool:
        """Verify live database connectivity by executing `SELECT 1`.

        Returns:
            `True` if the database responds cleanly, `False` otherwise.
        """
        from sqlalchemy import text

        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception as exc:
            logger.error("Database health check failed: %s", exc)
            return False

    def init_schema(self, schema_path: str | Path = SCHEMA_SQL_PATH) -> None:
        """Execute the 3-tier PostgreSQL DDL script against the database.

        Uses `exec_driver_sql` so PostgreSQL `::type` casts and multi-statement
        DDL blocks are sent directly to `psycopg` without SQLAlchemy `:param`
        parsing.

        Args:
            schema_path: Path to the SQL DDL script (`database/schema.sql`).
        """
        ddl = load_schema_sql(schema_path)
        with self.engine.begin() as conn:
            conn.exec_driver_sql(ddl)
        logger.info("Initialized 3-tier PostgreSQL schema from %s.", schema_path)

    def dispose(self) -> None:
        """Dispose of the underlying SQLAlchemy connection pool."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
            self._session_factory = None
