"""FastAPI route definitions for health checks, fraud scoring, alerts, and KPIs."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import (
    get_db_manager,
    get_repository,
    score_transaction_baseline,
)
from app.api.schemas import (
    AlertItemResponse,
    AlertListResponse,
    AlertStatus,
    AlertUpdateRequest,
    AlertUpdateResponse,
    CategoryMetricItem,
    DashboardOverviewResponse,
    DetectionMethod,
    FraudDistributionResponse,
    HealthResponse,
    TransactionDetailResponse,
    TransactionScoreRequest,
    TransactionScoreResponse,
)
from database.connection import DatabaseManager
from database.models import (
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
    utc_now,
)
from database.repository import FraudRepository

health_router = APIRouter(tags=["Health"])
api_router = APIRouter(prefix="/api/v1")

RepoDep = Annotated[FraudRepository, Depends(get_repository)]
DbManagerDep = Annotated[DatabaseManager, Depends(get_db_manager)]


@health_router.get("/health", response_model=HealthResponse)
def health_check(db: DbManagerDep) -> HealthResponse:
    """Report API liveness and PostgreSQL connectivity status.

    Args:
        db: Injected `DatabaseManager` instance.

    Returns:
        `HealthResponse` with connectivity status.
    """
    connected = db.health_check()
    return HealthResponse(
        status="ok" if connected else "degraded",
        database_connected=connected,
    )


@api_router.post(
    "/fraud/score",
    response_model=TransactionScoreResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Fraud Scoring"],
)
def score_transaction(
    payload: TransactionScoreRequest,
    repo: RepoDep,
) -> TransactionScoreResponse:
    """Ingest, score, and persist a single transaction across `core` & `analytics`.

    Args:
        payload: Validated transaction request body.
        repo: Injected `FraudRepository` bound to an active session.

    Returns:
        `TransactionScoreResponse` with score, risk tier, and alert reference.
    """
    unix_ts = int(payload.event_time.timestamp())
    recent_txs = repo.get_recent_card_transactions(
        cc_num=payload.cc_num,
        since_unix_time=unix_ts - 86_400,
        limit=100,
    )

    risk_score, risk_level, is_flagged, triggered_rules = score_transaction_baseline(
        payload, recent_card_txs=recent_txs
    )

    # Persist normalized card, merchant, and transaction idempotently.
    card_id = repo.upsert_card(
        CoreCard(
            cc_num=payload.cc_num,
            gender=payload.gender,
            dob=payload.dob,
            job=payload.job,
            city=payload.city,
            state_code=payload.state_code,
            zip=payload.zip,
            lat=payload.lat,
            lon=payload.lon,
            city_pop=payload.city_pop,
        )
    )
    merchant_id = repo.upsert_merchant(
        CoreMerchant(
            merchant_name=payload.merchant,
            primary_category=payload.category,
        )
    )

    if card_id is None or merchant_id is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resolve card or merchant identifier in database.",
        )

    tx_id = repo.insert_transaction_idempotent(
        CoreTransaction(
            trans_num=payload.trans_num,
            card_id=card_id,
            merchant_id=merchant_id,
            category=payload.category,
            amt=payload.amt,
            event_time=payload.event_time,
            unix_time=unix_ts,
            merch_lat=payload.merch_lat,
            merch_lon=payload.merch_lon,
            processing_status="SCORED",
        )
    )

    # If the transaction already existed (idempotent replay), retrieve its ID.
    if tx_id is None:
        existing = repo.get_transaction_by_trans_num(payload.trans_num)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Transaction could not be persisted or retrieved.",
            )
        tx_id = int(existing["transaction_id"])

    predicted_at = utc_now()
    model_version = "rules_baseline_v1.0"
    prediction_id = repo.save_prediction(
        CoreFraudPrediction(
            transaction_id=tx_id,
            detection_method=DetectionMethod.RULE_BASED.value,
            risk_score=risk_score,
            is_flagged=is_flagged,
            risk_level=risk_level.value,
            model_version=model_version,
            predicted_at=predicted_at,
        )
    )

    alert_id: int | None = None
    if is_flagged and prediction_id is not None:
        alert_id = repo.create_alert(
            CoreFraudAlert(
                prediction_id=prediction_id,
                transaction_id=tx_id,
                alert_status=AlertStatus.NEW.value,
                alert_reason={
                    "triggered_rules": triggered_rules,
                    "recent_24h_tx_count": len(recent_txs),
                },
            )
        )

    # Synchronize Star-Schema analytics tables for real-time Dashboard visibility.
    dim_time = AnalyticsDimTime.from_datetime(payload.event_time)
    repo.upsert_dim_time(dim_time)
    repo.upsert_dim_card(
        AnalyticsDimCard(
            card_key=card_id,
            cc_num=payload.cc_num,
            gender=payload.gender,
            city=payload.city,
            state_code=payload.state_code,
            city_pop=payload.city_pop,
            job=payload.job,
        )
    )
    repo.upsert_dim_merchant(
        AnalyticsDimMerchant(
            merchant_key=merchant_id,
            merchant_name=payload.merchant,
            primary_category=payload.category,
        )
    )
    cat_key = repo.upsert_dim_category(
        AnalyticsDimCategory(
            category_code=payload.category,
            is_online_channel=payload.category.endswith("_net"),
        )
    )
    if cat_key is not None:
        repo.upsert_fact_transaction(
            AnalyticsFactTransaction(
                transaction_id=tx_id,
                trans_num=payload.trans_num,
                time_key=dim_time.time_key,
                card_key=card_id,
                merchant_key=merchant_id,
                category_key=cat_key,
                amt=payload.amt,
                tx_count_24h=len(recent_txs) + 1,
                risk_score=risk_score,
                risk_level=risk_level.value,
                is_flagged=is_flagged,
            )
        )

    return TransactionScoreResponse(
        trans_num=payload.trans_num,
        transaction_id=tx_id,
        prediction_id=prediction_id,
        alert_id=alert_id,
        risk_score=risk_score,
        risk_level=risk_level,
        is_flagged=is_flagged,
        detection_method=DetectionMethod.RULE_BASED,
        model_version=model_version,
        triggered_rules=triggered_rules,
        predicted_at=predicted_at,
    )


@api_router.get(
    "/transactions/{trans_num}",
    response_model=TransactionDetailResponse,
    tags=["Transactions"],
)
def get_transaction_detail(
    trans_num: str,
    repo: RepoDep,
) -> TransactionDetailResponse:
    """Retrieve a single transaction along with its 24-hour card activity history.

    Args:
        trans_num: Unique Sparkov transaction identifier.
        repo: Injected `FraudRepository`.

    Returns:
        `TransactionDetailResponse` with card activity context.

    Raises:
        HTTPException: 404 if `trans_num` does not exist.
    """
    tx = repo.get_transaction_by_trans_num(trans_num)
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{trans_num}' not found.",
        )

    recent_txs = repo.get_recent_card_transactions(
        cc_num=str(tx["cc_num"]),
        since_unix_time=int(tx["unix_time"]) - 86_400,
        limit=50,
    )
    return TransactionDetailResponse(
        transaction_id=int(tx["transaction_id"]),
        trans_num=str(tx["trans_num"]),
        cc_num=str(tx["cc_num"]),
        merchant_name=str(tx["merchant_name"]),
        category=str(tx["category"]),
        amt=Decimal(str(tx["amt"])),
        event_time=tx["event_time"],
        unix_time=int(tx["unix_time"]),
        merch_lat=tx.get("merch_lat"),
        merch_lon=tx.get("merch_lon"),
        processing_status=str(tx["processing_status"]),
        recent_card_transactions=recent_txs,
    )


@api_router.get(
    "/fraud/alerts",
    response_model=AlertListResponse,
    tags=["Fraud Alerts"],
)
def list_fraud_alerts(
    repo: RepoDep,
    alert_status: Annotated[AlertStatus | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AlertListResponse:
    """Return a paginated list of fraud alerts with optional status filtering.

    Args:
        repo: Injected `FraudRepository`.
        alert_status: Optional workflow status filter.
        page: 1-based page index.
        page_size: Number of items per page (1..200).

    Returns:
        `AlertListResponse` containing matching enriched alerts.
    """
    offset = (page - 1) * page_size
    rows = repo.list_alerts(
        alert_status=alert_status.value if alert_status is not None else None,
        limit=page_size,
        offset=offset,
    )
    items = [AlertItemResponse.model_validate(row) for row in rows]
    return AlertListResponse(
        page=page,
        page_size=page_size,
        count=len(items),
        items=items,
    )


@api_router.patch(
    "/fraud/alerts/{alert_id}",
    response_model=AlertUpdateResponse,
    tags=["Fraud Alerts"],
)
def update_fraud_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    repo: RepoDep,
) -> AlertUpdateResponse:
    """Update the analyst investigation status and notes for a fraud alert.

    Args:
        alert_id: Alert primary key in `core.fraud_alerts`.
        payload: Target status and optional review notes.
        repo: Injected `FraudRepository`.

    Returns:
        `AlertUpdateResponse` confirming the update.

    Raises:
        HTTPException: 404 if `alert_id` does not exist.
    """
    updated_id = repo.update_alert_status(
        alert_id=alert_id,
        alert_status=payload.alert_status.value,
        reviewer_notes=payload.reviewer_notes,
    )
    if updated_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert with ID {alert_id} not found.",
        )

    return AlertUpdateResponse(
        alert_id=updated_id,
        alert_status=payload.alert_status,
        reviewer_notes=payload.reviewer_notes,
    )


@api_router.get(
    "/dashboard/overview",
    response_model=DashboardOverviewResponse,
    tags=["Dashboard"],
)
def get_dashboard_overview(
    repo: RepoDep,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> DashboardOverviewResponse:
    """Aggregate Executive KPI summary metrics from `analytics.agg_daily_fraud`.

    Args:
        repo: Injected `FraudRepository`.
        days: Rolling window of recent days to aggregate.

    Returns:
        `DashboardOverviewResponse` with volume, flagged, and confirmed KPIs.
    """
    daily_rows = repo.get_daily_fraud_summary(limit=days)
    if not daily_rows:
        return DashboardOverviewResponse()

    total_tx = sum(int(r.get("total_transactions", 0)) for r in daily_rows)
    total_vol = sum(
        (Decimal(str(r.get("total_amount", 0))) for r in daily_rows),
        Decimal("0.00"),
    )
    flagged_tx = sum(int(r.get("flagged_count", 0)) for r in daily_rows)
    confirmed_tx = sum(int(r.get("confirmed_fraud_count", 0)) for r in daily_rows)
    flagged_amt = sum(
        (Decimal(str(r.get("flagged_amount", 0))) for r in daily_rows),
        Decimal("0.00"),
    )
    confirmed_amt = sum(
        (Decimal(str(r.get("confirmed_fraud_amount", 0))) for r in daily_rows),
        Decimal("0.00"),
    )

    if total_tx > 0:
        suspicious_rate = (Decimal(flagged_tx) / Decimal(total_tx)).quantize(
            Decimal("0.000001")
        )
        confirmed_rate = (Decimal(confirmed_tx) / Decimal(total_tx)).quantize(
            Decimal("0.000001")
        )
    else:
        suspicious_rate = Decimal("0.000000")
        confirmed_rate = Decimal("0.000000")

    return DashboardOverviewResponse(
        total_transactions=total_tx,
        total_volume_usd=total_vol.quantize(Decimal("0.01")),
        suspicious_transactions=flagged_tx,
        confirmed_fraud_transactions=confirmed_tx,
        suspicious_amount_usd=flagged_amt.quantize(Decimal("0.01")),
        confirmed_fraud_amount_usd=confirmed_amt.quantize(Decimal("0.01")),
        suspicious_rate=suspicious_rate,
        confirmed_fraud_rate=confirmed_rate,
    )


@api_router.get(
    "/dashboard/fraud/distribution",
    response_model=FraudDistributionResponse,
    tags=["Dashboard"],
)
def get_fraud_distribution(repo: RepoDep) -> FraudDistributionResponse:
    """Retrieve per-category fraud distribution from `analytics.agg_category_metrics`.

    Args:
        repo: Injected `FraudRepository`.

    Returns:
        `FraudDistributionResponse` containing category-level KPIs.
    """
    rows = repo.get_category_metrics()
    categories = [CategoryMetricItem.model_validate(row) for row in rows]
    return FraudDistributionResponse(categories=categories)
