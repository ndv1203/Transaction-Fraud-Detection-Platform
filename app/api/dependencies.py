"""FastAPI dependency injection providers and baseline rule-based risk scorer."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from app.api.schemas import RiskLevel, TransactionScoreRequest
from database.connection import DatabaseManager
from database.repository import FraudRepository

_db_manager: DatabaseManager | None = None


def get_db_manager() -> DatabaseManager:
    """Return the process-wide `DatabaseManager` singleton.

    Returns:
        Configured `DatabaseManager` instance.
    """
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager


def dispose_db_manager() -> None:
    """Dispose and reset the process-wide `DatabaseManager` singleton."""
    global _db_manager
    if _db_manager is not None:
        _db_manager.dispose()
        _db_manager = None


def get_repository() -> Iterator[FraudRepository]:
    """Yield a `FraudRepository` bound to a transactional database session.

    Yields:
        A `FraudRepository` instance for the lifetime of the HTTP request.
    """
    db = get_db_manager()
    with db.session() as session:
        yield FraudRepository(session)


def score_transaction_baseline(
    payload: TransactionScoreRequest,
    recent_card_txs: list[dict[str, Any]] | None = None,
) -> tuple[Decimal, RiskLevel, bool, list[str]]:
    """Compute an explainable baseline fraud risk score from EDA-backed rules.

    Args:
        payload: Incoming validated `TransactionScoreRequest`.
        recent_card_txs: Optional list of recent 24-hour transactions for the
            same credit card (`cc_num`).

    Returns:
        Tuple of `(risk_score, risk_level, is_flagged, triggered_rules)`.
    """
    score = Decimal("0.05")
    triggered_rules: list[str] = []
    recent_count = len(recent_card_txs or [])
    is_online = payload.category.endswith("_net")
    hour = payload.event_time.hour

    # R001: High-value online tx (EDA: shopping_net/misc_net median ~$800-$995).
    if is_online and payload.amt >= Decimal("500.00"):
        score += Decimal("0.45")
        triggered_rules.append("R001_HIGH_AMOUNT_ONLINE")

    # R002: Nighttime high-risk window (EDA: 22:00 - 03:59 surge).
    if hour >= 22 or hour <= 3:
        score += Decimal("0.20")
        triggered_rules.append("R002_NIGHT_WINDOW")

    # R003: High 24-hour card velocity (EDA: Fraud Burst pattern).
    if recent_count >= 5:
        score += Decimal("0.25")
        triggered_rules.append("R003_HIGH_VELOCITY_24H")

    # R004: Small card-testing transactions in gas/grocery_net (EDA: $10-$15 pattern).
    if payload.category in {"gas_transport", "grocery_net"} and payload.amt <= Decimal(
        "15.00"
    ):
        score += Decimal("0.20")
        triggered_rules.append("R004_CARD_TESTING_SMALL_AMT")

    # R005: Very large single transaction amount.
    if payload.amt >= Decimal("800.00"):
        score += Decimal("0.30")
        triggered_rules.append("R005_EXTREME_AMOUNT")

    clamped_score = min(score, Decimal("0.99000")).quantize(Decimal("0.00001"))

    if clamped_score >= Decimal("0.70"):
        risk_level = RiskLevel.HIGH
    elif clamped_score >= Decimal("0.40"):
        risk_level = RiskLevel.MEDIUM
    else:
        risk_level = RiskLevel.LOW

    is_flagged = clamped_score >= Decimal("0.50")
    return clamped_score, risk_level, is_flagged, triggered_rules
