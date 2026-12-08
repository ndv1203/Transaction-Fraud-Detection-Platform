"""Pydantic v2 request and response schemas for the Fraud Detection REST API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RiskLevel(StrEnum):
    """Categorical risk tier assigned to a scored transaction."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class AlertStatus(StrEnum):
    """Workflow lifecycle statuses for fraud analyst alert review."""

    NEW = "NEW"
    UNDER_REVIEW = "UNDER_REVIEW"
    CONFIRMED_FRAUD = "CONFIRMED_FRAUD"
    FALSE_POSITIVE = "FALSE_POSITIVE"
    CLOSED = "CLOSED"


class DetectionMethod(StrEnum):
    """Detection engine that produced a fraud risk prediction."""

    RULE_BASED = "RULE_BASED"
    ML_MODEL = "ML_MODEL"
    HYBRID = "HYBRID"


class HealthResponse(BaseModel):
    """API and database liveness response payload."""

    status: str = Field(..., examples=["ok"])
    database_connected: bool
    version: str = Field(default="0.1.0")


class TransactionScoreRequest(BaseModel):
    """Incoming transaction payload submitted for real-time fraud scoring."""

    model_config = ConfigDict(str_strip_whitespace=True)

    trans_num: str = Field(..., min_length=1, max_length=64)
    cc_num: str = Field(..., min_length=4, max_length=32)
    merchant: str = Field(..., min_length=1, max_length=255)
    category: str = Field(..., min_length=1, max_length=64)
    amt: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    event_time: datetime
    gender: str | None = Field(default=None, max_length=8)
    city: str | None = Field(default=None, max_length=128)
    state_code: str | None = Field(default=None, max_length=16)
    zip: str | None = Field(default=None, max_length=16)
    lat: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    lon: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    city_pop: int | None = Field(default=None, ge=0)
    job: str | None = Field(default=None, max_length=128)
    dob: date | None = None
    merch_lat: Decimal | None = Field(
        default=None, ge=Decimal("-90"), le=Decimal("90")
    )
    merch_lon: Decimal | None = Field(
        default=None, ge=Decimal("-180"), le=Decimal("180")
    )


class TransactionScoreResponse(BaseModel):
    """Fraud scoring result returned by `POST /api/v1/fraud/score`."""

    trans_num: str
    transaction_id: int | None = None
    prediction_id: int | None = None
    alert_id: int | None = None
    risk_score: Decimal = Field(..., ge=Decimal("0"), le=Decimal("1"))
    risk_level: RiskLevel
    is_flagged: bool
    detection_method: DetectionMethod
    model_version: str
    triggered_rules: list[str] = Field(default_factory=list)
    predicted_at: datetime


class TransactionDetailResponse(BaseModel):
    """Detailed transaction view including recent 24-hour card activity."""

    transaction_id: int
    trans_num: str
    cc_num: str
    merchant_name: str
    category: str
    amt: Decimal
    event_time: datetime
    unix_time: int
    merch_lat: Decimal | None = None
    merch_lon: Decimal | None = None
    processing_status: str
    recent_card_transactions: list[dict[str, Any]] = Field(default_factory=list)


class AlertItemResponse(BaseModel):
    """Enriched fraud alert item returned in paginated alert listings."""

    alert_id: int
    prediction_id: int
    transaction_id: int
    trans_num: str
    cc_num: str
    merchant_name: str
    category: str
    amt: Decimal
    event_time: datetime
    risk_score: Decimal
    risk_level: RiskLevel
    detection_method: str
    alert_status: AlertStatus
    alert_reason: dict[str, Any] | None = None
    reviewer_notes: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class AlertListResponse(BaseModel):
    """Paginated response wrapper for `GET /api/v1/fraud/alerts`."""

    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1, le=200)
    count: int = Field(..., ge=0)
    items: list[AlertItemResponse] = Field(default_factory=list)


class AlertUpdateRequest(BaseModel):
    """Analyst review payload for `PATCH /api/v1/fraud/alerts/{alert_id}`."""

    alert_status: AlertStatus
    reviewer_notes: str | None = Field(default=None, max_length=2000)


class AlertUpdateResponse(BaseModel):
    """Confirmation payload after updating an alert review status."""

    alert_id: int
    alert_status: AlertStatus
    reviewer_notes: str | None = None


class DashboardOverviewResponse(BaseModel):
    """Executive KPI summary for Dashboard Page 1."""

    total_transactions: int = 0
    total_volume_usd: Decimal = Decimal("0.00")
    suspicious_transactions: int = 0
    confirmed_fraud_transactions: int = 0
    suspicious_amount_usd: Decimal = Decimal("0.00")
    confirmed_fraud_amount_usd: Decimal = Decimal("0.00")
    suspicious_rate: Decimal = Decimal("0.000000")
    confirmed_fraud_rate: Decimal = Decimal("0.000000")


class CategoryMetricItem(BaseModel):
    """Per-category fraud and transaction summary metric."""

    category_key: int
    category_code: str
    is_online_channel: bool
    total_transactions: int
    avg_amt: Decimal
    median_amt: Decimal
    suspicious_count: int
    confirmed_fraud_count: int
    suspicious_rate: Decimal
    confirmed_fraud_rate: Decimal


class FraudDistributionResponse(BaseModel):
    """Category-level fraud distribution payload for Dashboard Page 3."""

    categories: list[CategoryMetricItem] = Field(default_factory=list)
