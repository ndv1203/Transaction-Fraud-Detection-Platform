"""Unit tests for the PostgreSQL 3-tier database schema, manager, and repository."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from database.connection import SCHEMA_SQL_PATH, DatabaseManager, load_schema_sql
from database.models import (
    SCHEMA_TABLES,
    AnalyticsDimCard,
    AnalyticsDimCategory,
    AnalyticsDimMerchant,
    AnalyticsDimTime,
    AnalyticsFactTransaction,
    CoreCard,
    CoreFraudAlert,
    CoreFraudPrediction,
    CoreMerchant,
    CoreTransaction,
    CoreTransactionFeature,
    CoreTransactionLabel,
    RawIngestionBatch,
    RawTransaction,
)
from database.repository import FraudRepository


class _FakeMappings:
    """Minimal mock mimicking SQLAlchemy `Result.mappings()`."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def all(self) -> list[dict[str, Any]]:
        return self._rows


class _FakeResult:
    """Minimal mock mimicking SQLAlchemy `Result`."""

    def __init__(
        self,
        row_id: int = 101,
        mapping_rows: list[dict[str, Any]] | None = None,
    ) -> None:
        self._row_id = row_id
        self._mapping_rows = mapping_rows or []

    def fetchone(self) -> tuple[int]:
        return (self._row_id,)

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._mapping_rows)


class _FakeSession:
    """In-memory mock session recording executed SQL statements and parameters."""

    def __init__(self, mapping_rows: list[dict[str, Any]] | None = None) -> None:
        self.executed: list[tuple[str, dict[str, Any]]] = []
        self._mapping_rows = mapping_rows or []

    def execute(self, stmt: Any, params: dict[str, Any]) -> _FakeResult:
        self.executed.append((str(stmt), params))
        return _FakeResult(row_id=101, mapping_rows=self._mapping_rows)


def test_postgres_3tier_schema_ddl_completeness() -> None:
    """Verify `database/schema.sql` defines all 3 schemas, 14 tables, and 3 views."""
    ddl = load_schema_sql(SCHEMA_SQL_PATH)
    for schema_name, tables in SCHEMA_TABLES.items():
        assert f"CREATE SCHEMA IF NOT EXISTS {schema_name};" in ddl
        for tbl in tables:
            assert f"CREATE TABLE IF NOT EXISTS {tbl}" in ddl

    for view_name in (
        "analytics.agg_hourly_transactions",
        "analytics.agg_daily_fraud",
        "analytics.agg_category_metrics",
    ):
        assert f"CREATE OR REPLACE VIEW {view_name}" in ddl


def test_analytics_dim_time_builder() -> None:
    """Verify `AnalyticsDimTime.from_datetime` derives keys and flags accurately."""
    dt = datetime(2020, 6, 21, 23, 15, 0, tzinfo=UTC)
    dim_t = AnalyticsDimTime.from_datetime(dt)
    assert dim_t.time_key == 2020062123
    assert dim_t.is_weekend is True
    assert dim_t.is_night_window is True
    assert dim_t.to_dict()["hour_of_day"] == 23


def test_database_manager_health_check_with_in_memory_sqlite() -> None:
    """Verify `DatabaseManager` SQLAlchemy engine lifecycle and health check."""
    db = DatabaseManager(url="sqlite:///:memory:", echo=False)
    try:
        assert db.health_check() is True
    finally:
        db.dispose()


def test_repository_write_and_analytics_sync_operations() -> None:
    """Verify idempotent writes across raw, core, and analytics schemas."""
    dt = datetime(2020, 6, 21, 23, 15, 0, tzinfo=UTC)
    session = _FakeSession()
    repo = FraudRepository(session)

    batch = RawIngestionBatch(source_name="sparkov_fraudTrain_csv")
    repo.save_ingestion_batch(batch)
    repo.complete_ingestion_batch(
        batch, input_count=5, accepted_count=5, rejected_count=0
    )

    raw_tx = RawTransaction(
        source_name="sparkov_fraudTrain_csv",
        source_trans_num="tx_001",
        payload={"trans_num": "tx_001", "amt": 4.97},
        batch_id=batch.batch_id,
    )
    assert repo.log_raw_transaction(raw_tx) == 101

    card = CoreCard(cc_num="1111222233334444", state_code="NC")
    assert repo.upsert_card(card) == 101

    merch = CoreMerchant(
        merchant_name="fraud_Kiehn Inc", primary_category="gas_transport"
    )
    assert repo.upsert_merchant(merch) == 101

    tx = CoreTransaction(
        trans_num="tx_001",
        card_id=101,
        merchant_id=101,
        category="misc_net",
        amt=Decimal("4.97"),
        event_time=dt,
        unix_time=1546300818,
        batch_id=batch.batch_id,
    )
    assert repo.insert_transaction_idempotent(tx) == 101

    repo.upsert_transaction_label(
        CoreTransactionLabel(transaction_id=101, actual_is_fraud=False)
    )
    repo.upsert_transaction_features(
        CoreTransactionFeature(
            transaction_id=101, tx_count_24h=4, implied_speed_kmh=Decimal("45.20")
        )
    )

    pred = CoreFraudPrediction(
        transaction_id=101,
        detection_method="HYBRID",
        risk_score=Decimal("0.85000"),
        is_flagged=True,
        risk_level="HIGH",
        model_version="lgbm_v1.0",
    )
    assert repo.save_prediction(pred) == 101

    alert = CoreFraudAlert(
        prediction_id=101,
        transaction_id=101,
        alert_reason={"triggered_rules": ["R001_IMPOSSIBLE_TRAVEL"]},
    )
    assert repo.create_alert(alert) == 101

    # Sync Star-Schema dimensions and fact table.
    repo.upsert_dim_time(AnalyticsDimTime.from_datetime(dt))
    repo.upsert_dim_card(AnalyticsDimCard(card_key=101, cc_num="1111222233334444"))
    repo.upsert_dim_merchant(
        AnalyticsDimMerchant(merchant_key=101, merchant_name="fraud_Kiehn Inc")
    )
    cat_key = repo.upsert_dim_category(
        AnalyticsDimCategory(category_code="misc_net", is_online_channel=True)
    )
    assert cat_key == 101
    repo.upsert_fact_transaction(
        AnalyticsFactTransaction(
            transaction_id=101,
            trans_num="tx_001",
            time_key=2020062123,
            card_key=101,
            merchant_key=101,
            category_key=101,
            amt=Decimal("4.97"),
            is_flagged=True,
        )
    )
    assert len(session.executed) == 15


def test_repository_read_and_alert_workflow_queries() -> None:
    """Verify transaction lookups, alert filtering, status updates, and KPI queries."""
    sample_rows = [
        {"trans_num": "tx_001", "cc_num": "1111", "amt": Decimal("995.00")}
    ]
    session = _FakeSession(mapping_rows=sample_rows)
    repo = FraudRepository(session)

    tx = repo.get_transaction_by_trans_num("tx_001")
    assert tx is not None
    assert tx["trans_num"] == "tx_001"

    recent = repo.get_recent_card_transactions("1111", since_unix_time=1590000000)
    assert len(recent) == 1

    alerts = repo.list_alerts(alert_status="NEW", limit=20, offset=0)
    assert len(alerts) == 1

    updated_id = repo.update_alert_status(
        101, "CONFIRMED_FRAUD", reviewer_notes="Verified with cardholder"
    )
    assert updated_id == 101

    daily = repo.get_daily_fraud_summary(limit=7)
    categories = repo.get_category_metrics()
    assert len(daily) == 1
    assert len(categories) == 1

    with pytest.raises(ValueError, match="Invalid alert_status"):
        repo.list_alerts(alert_status="UNKNOWN_STATUS")

    with pytest.raises(ValueError, match="Invalid alert_status"):
        repo.update_alert_status(101, "INVALID_STATUS")
