"""Unit and PostgreSQL integration tests for the FastAPI Backend API."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_db_manager, get_repository
from app.api.main import create_app
from database.connection import SCHEMA_SQL_PATH, DatabaseManager
from fraud_detection.config import PROJECT_ROOT


class _StubDatabaseManager:
    """Stub `DatabaseManager` returning a deterministic health status."""

    def __init__(self, connected: bool = True) -> None:
        self._connected = connected

    def health_check(self) -> bool:
        return self._connected


class _InMemoryFraudRepository:
    """Lightweight in-memory `FraudRepository` fake for fast unit tests."""

    def __init__(self) -> None:
        self._next_id = 1
        self.transactions: dict[str, dict[str, Any]] = {}
        self.alerts: dict[int, dict[str, Any]] = {}
        self.daily_summary: list[dict[str, Any]] = [
            {
                "date_actual": datetime(2020, 6, 21, tzinfo=UTC).date(),
                "total_transactions": 100,
                "total_amount": Decimal("12500.50"),
                "flagged_count": 6,
                "confirmed_fraud_count": 3,
                "flagged_amount": Decimal("4200.00"),
                "confirmed_fraud_amount": Decimal("2700.00"),
                "flagged_rate": Decimal("0.060000"),
                "confirmed_fraud_rate": Decimal("0.030000"),
            }
        ]
        self.category_metrics: list[dict[str, Any]] = [
            {
                "category_key": 1,
                "category_code": "shopping_net",
                "is_online_channel": True,
                "total_transactions": 40,
                "avg_amt": Decimal("250.00"),
                "median_amt": Decimal("120.00"),
                "suspicious_count": 4,
                "confirmed_fraud_count": 2,
                "suspicious_rate": Decimal("0.100000"),
                "confirmed_fraud_rate": Decimal("0.050000"),
            }
        ]

    def _alloc_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def get_recent_card_transactions(
        self, cc_num: str, since_unix_time: int, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        rows = [
            tx
            for tx in self.transactions.values()
            if tx["cc_num"] == cc_num and tx["unix_time"] >= since_unix_time
        ]
        return rows[:limit]

    def upsert_card(self, card: Any) -> int:
        return self._alloc_id()

    def upsert_merchant(self, merchant: Any) -> int:
        return self._alloc_id()

    def insert_transaction_idempotent(self, tx: Any) -> int | None:
        if tx.trans_num in self.transactions:
            return None
        tx_id = self._alloc_id()
        self.transactions[tx.trans_num] = {
            "transaction_id": tx_id,
            "trans_num": tx.trans_num,
            "cc_num": "1111222233334444",
            "merchant_name": "fraud_Rippin_Shop",
            "category": tx.category,
            "amt": tx.amt,
            "event_time": tx.event_time,
            "unix_time": tx.unix_time,
            "merch_lat": tx.merch_lat,
            "merch_lon": tx.merch_lon,
            "processing_status": tx.processing_status,
        }
        return tx_id

    def get_transaction_by_trans_num(self, trans_num: str) -> dict[str, Any] | None:
        return self.transactions.get(trans_num)

    def save_prediction(self, prediction: Any) -> int:
        return self._alloc_id()

    def create_alert(self, alert: Any) -> int:
        alert_id = self._alloc_id()
        now = datetime.now(UTC)
        self.alerts[alert_id] = {
            "alert_id": alert_id,
            "prediction_id": alert.prediction_id,
            "transaction_id": alert.transaction_id,
            "trans_num": "tx_high_risk_001",
            "cc_num": "1111222233334444",
            "merchant_name": "fraud_Rippin_Shop",
            "category": "shopping_net",
            "amt": Decimal("995.50"),
            "event_time": now,
            "risk_score": Decimal("0.99000"),
            "risk_level": "HIGH",
            "detection_method": "RULE_BASED",
            "alert_status": alert.alert_status,
            "alert_reason": alert.alert_reason,
            "reviewer_notes": alert.reviewer_notes,
            "created_at": now,
            "reviewed_at": None,
        }
        return alert_id

    def list_alerts(
        self,
        *,
        alert_status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        rows = list(self.alerts.values())
        if alert_status is not None:
            rows = [r for r in rows if r["alert_status"] == alert_status]
        return rows[offset : offset + limit]

    def update_alert_status(
        self,
        alert_id: int,
        alert_status: str,
        *,
        reviewer_notes: str | None = None,
    ) -> int | None:
        if alert_id not in self.alerts:
            return None
        self.alerts[alert_id]["alert_status"] = alert_status
        if reviewer_notes is not None:
            self.alerts[alert_id]["reviewer_notes"] = reviewer_notes
        return alert_id

    def upsert_dim_time(self, dim_time: Any) -> None:
        return None

    def upsert_dim_card(self, dim_card: Any) -> None:
        return None

    def upsert_dim_merchant(self, dim_merchant: Any) -> None:
        return None

    def upsert_dim_category(self, dim_category: Any) -> int:
        return 1

    def upsert_fact_transaction(self, fact_tx: Any) -> None:
        return None

    def get_daily_fraud_summary(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return self.daily_summary[:limit]

    def get_category_metrics(self) -> list[dict[str, Any]]:
        return self.category_metrics


@pytest.fixture()
def api_client() -> Iterator[tuple[TestClient, _InMemoryFraudRepository]]:
    """Create a FastAPI `TestClient` with overridden in-memory repository."""
    app = create_app()
    fake_repo = _InMemoryFraudRepository()

    app.dependency_overrides[get_db_manager] = lambda: _StubDatabaseManager(True)
    app.dependency_overrides[get_repository] = lambda: fake_repo

    with TestClient(app) as client:
        yield client, fake_repo

    app.dependency_overrides.clear()


def test_initial_migration_matches_schema_sql() -> None:
    """Verify `001_initial_3tier_schema.sql` matches `database/schema.sql`."""
    migration_path = (
        PROJECT_ROOT / "database" / "migrations" / "001_initial_3tier_schema.sql"
    )
    assert migration_path.exists()
    assert migration_path.read_text(encoding="utf-8") == SCHEMA_SQL_PATH.read_text(
        encoding="utf-8"
    )


def test_health_endpoint(
    api_client: tuple[TestClient, _InMemoryFraudRepository],
) -> None:
    """Verify `GET /health` reports healthy API and DB status."""
    client, _ = api_client
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True


def test_score_transaction_and_alert_workflow(
    api_client: tuple[TestClient, _InMemoryFraudRepository],
) -> None:
    """Verify scoring, transaction lookup, alert listing, and alert review PATCH."""
    client, _ = api_client
    payload = {
        "trans_num": "tx_high_risk_001",
        "cc_num": "1111222233334444",
        "merchant": "fraud_Rippin_Shop",
        "category": "shopping_net",
        "amt": "995.50",
        "event_time": "2020-06-21T23:30:00Z",
        "state_code": "NC",
        "lat": "36.0788",
        "lon": "-81.1781",
        "merch_lat": "36.0112",
        "merch_lon": "-82.0483",
    }

    score_resp = client.post("/api/v1/fraud/score", json=payload)
    assert score_resp.status_code == 201
    scored = score_resp.json()
    assert scored["is_flagged"] is True
    assert scored["risk_level"] == "HIGH"
    assert "R001_HIGH_AMOUNT_ONLINE" in scored["triggered_rules"]
    assert "R002_NIGHT_WINDOW" in scored["triggered_rules"]
    assert scored["alert_id"] is not None

    # Fetch stored transaction detail.
    tx_resp = client.get("/api/v1/transactions/tx_high_risk_001")
    assert tx_resp.status_code == 200
    assert tx_resp.json()["trans_num"] == "tx_high_risk_001"

    # List alerts filtered by NEW status.
    alerts_resp = client.get(
        "/api/v1/fraud/alerts?alert_status=NEW&page=1&page_size=20"
    )
    assert alerts_resp.status_code == 200
    alerts_body = alerts_resp.json()
    assert alerts_body["count"] == 1
    alert_id = alerts_body["items"][0]["alert_id"]

    # Update alert status via PATCH.
    patch_resp = client.patch(
        f"/api/v1/fraud/alerts/{alert_id}",
        json={
            "alert_status": "CONFIRMED_FRAUD",
            "reviewer_notes": "Confirmed fraudulent online purchase.",
        },
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["alert_status"] == "CONFIRMED_FRAUD"


def test_error_handling_404_and_422(
    api_client: tuple[TestClient, _InMemoryFraudRepository],
) -> None:
    """Verify 404 for missing records and 422 for invalid Pydantic inputs."""
    client, _ = api_client

    assert client.get("/api/v1/transactions/nonexistent_tx").status_code == 404
    assert (
        client.patch(
            "/api/v1/fraud/alerts/99999",
            json={"alert_status": "FALSE_POSITIVE"},
        ).status_code
        == 404
    )

    # Negative amount must fail Pydantic validation with HTTP 422.
    bad_payload = {
        "trans_num": "tx_bad_001",
        "cc_num": "1111222233334444",
        "merchant": "Store",
        "category": "misc_net",
        "amt": "-50.00",
        "event_time": "2020-06-21T12:00:00Z",
    }
    assert client.post("/api/v1/fraud/score", json=bad_payload).status_code == 422

    # Invalid alert_status enum query param must fail with HTTP 422.
    assert client.get("/api/v1/fraud/alerts?alert_status=BAD_STATUS").status_code == 422


def test_dashboard_kpi_endpoints(
    api_client: tuple[TestClient, _InMemoryFraudRepository],
) -> None:
    """Verify Executive Overview and Fraud Distribution endpoints."""
    client, _ = api_client

    overview_resp = client.get("/api/v1/dashboard/overview?days=30")
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    assert overview["total_transactions"] == 100
    assert overview["suspicious_transactions"] == 6
    assert overview["confirmed_fraud_transactions"] == 3

    dist_resp = client.get("/api/v1/dashboard/fraud/distribution")
    assert dist_resp.status_code == 200
    dist = dist_resp.json()
    assert len(dist["categories"]) == 1
    assert dist["categories"][0]["category_code"] == "shopping_net"


@pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") != "1",
    reason="Set RUN_POSTGRES_INTEGRATION_TESTS=1 with a live PostgreSQL DATABASE_URL.",
)
def test_live_postgres_end_to_end_api_flow() -> None:
    """Run full end-to-end API flow against a live PostgreSQL 16 database."""
    db_url = os.environ["DATABASE_URL"]
    db = DatabaseManager(url=db_url)
    try:
        assert db.health_check() is True
        db.init_schema(SCHEMA_SQL_PATH)
    finally:
        db.dispose()

    app = create_app()
    with TestClient(app) as client:
        assert client.get("/health").json()["database_connected"] is True

        tx_payload = {
            "trans_num": "pg_ci_tx_001",
            "cc_num": "4444555566667777",
            "merchant": "fraud_CI_Merchant",
            "category": "shopping_net",
            "amt": "920.00",
            "event_time": "2020-07-01T23:45:00Z",
            "gender": "F",
            "city": "Austin",
            "state_code": "TX",
            "zip": "78701",
            "lat": "30.2672",
            "lon": "-97.7431",
            "city_pop": 950000,
            "job": "Engineer",
            "dob": "1990-01-15",
            "merch_lat": "30.3000",
            "merch_lon": "-97.7000",
        }
        score_resp = client.post("/api/v1/fraud/score", json=tx_payload)
        assert score_resp.status_code == 201
        alert_id = score_resp.json()["alert_id"]
        assert alert_id is not None

        tx_resp = client.get("/api/v1/transactions/pg_ci_tx_001")
        assert tx_resp.status_code == 200
        assert tx_resp.json()["cc_num"] == "4444555566667777"

        alerts_resp = client.get("/api/v1/fraud/alerts?alert_status=NEW")
        assert alerts_resp.status_code == 200
        assert alerts_resp.json()["count"] >= 1

        patch_resp = client.patch(
            f"/api/v1/fraud/alerts/{alert_id}",
            json={"alert_status": "CONFIRMED_FRAUD", "reviewer_notes": "CI verified"},
        )
        assert patch_resp.status_code == 200

        overview_resp = client.get("/api/v1/dashboard/overview")
        assert overview_resp.status_code == 200
        assert overview_resp.json()["total_transactions"] >= 1

        dist_resp = client.get("/api/v1/dashboard/fraud/distribution")
        assert dist_resp.status_code == 200
        assert len(dist_resp.json()["categories"]) >= 1
