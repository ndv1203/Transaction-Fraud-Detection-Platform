"""Data access layer (Repository pattern) for the PostgreSQL 3-Tier schema.

Supports idempotent writes (`raw`, `core`, `analytics`), real-time card velocity
lookups for inference, fraud analyst alert review workflows, and dashboard KPI
queries against `analytics` views.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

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
    CoreTransactionFeature,
    CoreTransactionLabel,
    RawIngestionBatch,
    RawTransaction,
    utc_now,
)

VALID_ALERT_STATUSES: frozenset[str] = frozenset(
    {"NEW", "INVESTIGATING", "CONFIRMED_FRAUD", "FALSE_POSITIVE"}
)


class PostgresQueries:
    """Parameterized idempotent SQL statements for the 3-tier PostgreSQL schema."""

    INSERT_INGESTION_BATCH = """
        INSERT INTO raw.ingestion_batches (
            batch_id, source_name, started_at, completed_at,
            status, input_count, accepted_count, rejected_count, error_summary
        ) VALUES (
            :batch_id, :source_name, :started_at, :completed_at,
            :status, :input_count, :accepted_count, :rejected_count,
            CAST(:error_summary AS JSONB)
        )
        ON CONFLICT (batch_id) DO UPDATE SET
            completed_at = EXCLUDED.completed_at,
            status = EXCLUDED.status,
            input_count = EXCLUDED.input_count,
            accepted_count = EXCLUDED.accepted_count,
            rejected_count = EXCLUDED.rejected_count,
            error_summary = EXCLUDED.error_summary;
    """

    INSERT_RAW_TRANSACTION = """
        INSERT INTO raw.raw_transactions (
            source_trans_num, source_name, payload, is_valid,
            validation_errors, batch_id, ingested_at
        ) VALUES (
            :source_trans_num, :source_name, CAST(:payload AS JSONB), :is_valid,
            CAST(:validation_errors AS JSONB), :batch_id, :ingested_at
        )
        RETURNING raw_id;
    """

    UPSERT_CARD = """
        INSERT INTO core.cards (
            cc_num, gender, dob, job, city, state_code, zip,
            lat, lon, city_pop, created_at
        ) VALUES (
            :cc_num, :gender, :dob, :job, :city, :state_code, :zip,
            :lat, :lon, :city_pop, :created_at
        )
        ON CONFLICT (cc_num) DO UPDATE SET
            city = COALESCE(EXCLUDED.city, core.cards.city),
            state_code = COALESCE(EXCLUDED.state_code, core.cards.state_code),
            job = COALESCE(EXCLUDED.job, core.cards.job),
            city_pop = COALESCE(EXCLUDED.city_pop, core.cards.city_pop)
        RETURNING card_id;
    """

    UPSERT_MERCHANT = """
        INSERT INTO core.merchants (
            merchant_name, primary_category, created_at
        ) VALUES (
            :merchant_name, :primary_category, :created_at
        )
        ON CONFLICT (merchant_name) DO UPDATE SET
            primary_category = COALESCE(
                EXCLUDED.primary_category, core.merchants.primary_category
            )
        RETURNING merchant_id;
    """

    UPSERT_TRANSACTION = """
        INSERT INTO core.transactions (
            trans_num, card_id, merchant_id, category, amt,
            event_time, unix_time, merch_lat, merch_lon,
            ingested_at, processing_status, batch_id
        ) VALUES (
            :trans_num, :card_id, :merchant_id, :category, :amt,
            :event_time, :unix_time, :merch_lat, :merch_lon,
            :ingested_at, :processing_status, :batch_id
        )
        ON CONFLICT (trans_num) DO NOTHING
        RETURNING transaction_id;
    """

    UPSERT_TRANSACTION_LABEL = """
        INSERT INTO core.transaction_labels (
            transaction_id, actual_is_fraud, label_source, labeled_at
        ) VALUES (
            :transaction_id, :actual_is_fraud, :label_source, :labeled_at
        )
        ON CONFLICT (transaction_id) DO UPDATE SET
            actual_is_fraud = EXCLUDED.actual_is_fraud,
            label_source = EXCLUDED.label_source,
            labeled_at = EXCLUDED.labeled_at;
    """

    UPSERT_TRANSACTION_FEATURES = """
        INSERT INTO core.transaction_features (
            transaction_id, tx_count_1h, tx_count_6h, tx_count_24h,
            amt_sum_1h, amt_sum_24h, amt_to_card_mean_ratio, amt_to_cat_median_ratio,
            unique_merchants_24h, time_since_last_tx_sec, dist_home_to_merch_km,
            merch_to_merch_dist_km, implied_speed_kmh, hour_of_day, day_of_week,
            is_weekend, is_night_tx, customer_age, feature_generated_at
        ) VALUES (
            :transaction_id, :tx_count_1h, :tx_count_6h, :tx_count_24h,
            :amt_sum_1h, :amt_sum_24h,
            :amt_to_card_mean_ratio, :amt_to_cat_median_ratio,
            :unique_merchants_24h, :time_since_last_tx_sec, :dist_home_to_merch_km,
            :merch_to_merch_dist_km, :implied_speed_kmh, :hour_of_day, :day_of_week,
            :is_weekend, :is_night_tx, :customer_age, :feature_generated_at
        )
        ON CONFLICT (transaction_id) DO UPDATE SET
            tx_count_1h = EXCLUDED.tx_count_1h,
            tx_count_6h = EXCLUDED.tx_count_6h,
            tx_count_24h = EXCLUDED.tx_count_24h,
            amt_sum_1h = EXCLUDED.amt_sum_1h,
            amt_sum_24h = EXCLUDED.amt_sum_24h,
            amt_to_card_mean_ratio = EXCLUDED.amt_to_card_mean_ratio,
            amt_to_cat_median_ratio = EXCLUDED.amt_to_cat_median_ratio,
            unique_merchants_24h = EXCLUDED.unique_merchants_24h,
            time_since_last_tx_sec = EXCLUDED.time_since_last_tx_sec,
            dist_home_to_merch_km = EXCLUDED.dist_home_to_merch_km,
            merch_to_merch_dist_km = EXCLUDED.merch_to_merch_dist_km,
            implied_speed_kmh = EXCLUDED.implied_speed_kmh,
            hour_of_day = EXCLUDED.hour_of_day,
            day_of_week = EXCLUDED.day_of_week,
            is_weekend = EXCLUDED.is_weekend,
            is_night_tx = EXCLUDED.is_night_tx,
            customer_age = EXCLUDED.customer_age,
            feature_generated_at = EXCLUDED.feature_generated_at;
    """

    INSERT_FRAUD_PREDICTION = """
        INSERT INTO core.fraud_predictions (
            transaction_id, detection_method, risk_score,
            is_flagged, risk_level, model_version, predicted_at
        ) VALUES (
            :transaction_id, :detection_method, :risk_score,
            :is_flagged, :risk_level, :model_version, :predicted_at
        )
        RETURNING prediction_id;
    """

    INSERT_FRAUD_ALERT = """
        INSERT INTO core.fraud_alerts (
            prediction_id, transaction_id, alert_status,
            alert_reason, reviewer_notes, created_at, reviewed_at
        ) VALUES (
            :prediction_id, :transaction_id, :alert_status,
            CAST(:alert_reason AS JSONB), :reviewer_notes, :created_at, :reviewed_at
        )
        RETURNING alert_id;
    """

    # --- Read & Operational Queries (for FastAPI inference & Dashboard UI) ---

    SELECT_TRANSACTION_BY_TRANS_NUM = """
        SELECT
            t.transaction_id, t.trans_num, t.card_id, c.cc_num,
            t.merchant_id, m.merchant_name, t.category, t.amt,
            t.event_time, t.unix_time, t.merch_lat, t.merch_lon,
            t.processing_status
        FROM core.transactions t
        JOIN core.cards c ON c.card_id = t.card_id
        JOIN core.merchants m ON m.merchant_id = t.merchant_id
        WHERE t.trans_num = :trans_num;
    """

    SELECT_RECENT_CARD_TRANSACTIONS = """
        SELECT
            t.transaction_id, t.trans_num, c.cc_num, t.merchant_id,
            t.category, t.amt, t.event_time, t.unix_time,
            t.merch_lat, t.merch_lon
        FROM core.transactions t
        JOIN core.cards c ON c.card_id = t.card_id
        WHERE c.cc_num = :cc_num
          AND t.unix_time >= :since_unix_time
        ORDER BY t.unix_time DESC
        LIMIT :limit;
    """

    SELECT_ALERTS = """
        SELECT
            a.alert_id, a.prediction_id, a.transaction_id, t.trans_num,
            c.cc_num, m.merchant_name, t.category, t.amt, t.event_time,
            p.risk_score, p.risk_level, p.detection_method,
            a.alert_status, a.alert_reason, a.reviewer_notes,
            a.created_at, a.reviewed_at
        FROM core.fraud_alerts a
        JOIN core.fraud_predictions p ON p.prediction_id = a.prediction_id
        JOIN core.transactions t ON t.transaction_id = a.transaction_id
        JOIN core.cards c ON c.card_id = t.card_id
        JOIN core.merchants m ON m.merchant_id = t.merchant_id
        WHERE (
            CAST(:alert_status AS VARCHAR) IS NULL
            OR a.alert_status = CAST(:alert_status AS VARCHAR)
        )
        ORDER BY a.created_at DESC
        LIMIT :limit OFFSET :offset;
    """

    UPDATE_ALERT_STATUS = """
        UPDATE core.fraud_alerts
        SET alert_status = :alert_status,
            reviewer_notes = COALESCE(:reviewer_notes, reviewer_notes),
            reviewed_at = :reviewed_at
        WHERE alert_id = :alert_id
        RETURNING alert_id;
    """

    # --- Analytics Star-Schema Sync & Reporting Queries ---

    UPSERT_DIM_TIME = """
        INSERT INTO analytics.dim_time (
            time_key, date_actual, year, month, day,
            hour_of_day, day_of_week, day_name, is_weekend, is_night_window
        ) VALUES (
            :time_key, :date_actual, :year, :month, :day,
            :hour_of_day, :day_of_week, :day_name, :is_weekend, :is_night_window
        )
        ON CONFLICT (time_key) DO NOTHING;
    """

    UPSERT_DIM_CARD = """
        INSERT INTO analytics.dim_cards (
            card_key, cc_num, gender, age_group, city, state_code, city_pop, job
        ) VALUES (
            :card_key, :cc_num, :gender, :age_group, :city, :state_code, :city_pop, :job
        )
        ON CONFLICT (card_key) DO UPDATE SET
            age_group = COALESCE(EXCLUDED.age_group, analytics.dim_cards.age_group),
            city = COALESCE(EXCLUDED.city, analytics.dim_cards.city),
            state_code = COALESCE(EXCLUDED.state_code, analytics.dim_cards.state_code),
            job = COALESCE(EXCLUDED.job, analytics.dim_cards.job);
    """

    UPSERT_DIM_MERCHANT = """
        INSERT INTO analytics.dim_merchants (
            merchant_key, merchant_name, primary_category
        ) VALUES (
            :merchant_key, :merchant_name, :primary_category
        )
        ON CONFLICT (merchant_key) DO UPDATE SET
            primary_category = COALESCE(
                EXCLUDED.primary_category, analytics.dim_merchants.primary_category
            );
    """

    UPSERT_DIM_CATEGORY = """
        INSERT INTO analytics.dim_categories (
            category_code, is_online_channel
        ) VALUES (
            :category_code, :is_online_channel
        )
        ON CONFLICT (category_code) DO UPDATE SET
            is_online_channel = EXCLUDED.is_online_channel
        RETURNING category_key;
    """

    UPSERT_FACT_TRANSACTION = """
        INSERT INTO analytics.fact_transactions (
            transaction_id, trans_num, time_key, card_key, merchant_key,
            category_key, amt, dist_home_to_merch_km, implied_speed_kmh,
            tx_count_24h, risk_score, risk_level, is_flagged, is_confirmed_fraud
        ) VALUES (
            :transaction_id, :trans_num, :time_key, :card_key, :merchant_key,
            :category_key, :amt, :dist_home_to_merch_km, :implied_speed_kmh,
            :tx_count_24h, :risk_score, :risk_level, :is_flagged, :is_confirmed_fraud
        )
        ON CONFLICT (transaction_id) DO UPDATE SET
            risk_score = EXCLUDED.risk_score,
            risk_level = EXCLUDED.risk_level,
            is_flagged = EXCLUDED.is_flagged,
            is_confirmed_fraud = COALESCE(
                EXCLUDED.is_confirmed_fraud,
                analytics.fact_transactions.is_confirmed_fraud
            );
    """

    SELECT_DAILY_FRAUD_SUMMARY = """
        SELECT
            date_actual, total_transactions, total_amount,
            flagged_count, confirmed_fraud_count,
            flagged_amount, confirmed_fraud_amount,
            flagged_rate, confirmed_fraud_rate
        FROM analytics.agg_daily_fraud
        ORDER BY date_actual DESC
        LIMIT :limit;
    """

    SELECT_CATEGORY_METRICS = """
        SELECT
            category_key, category_code, is_online_channel,
            total_transactions, avg_amt, median_amt,
            suspicious_count, confirmed_fraud_count,
            suspicious_rate, confirmed_fraud_rate
        FROM analytics.agg_category_metrics
        ORDER BY suspicious_rate DESC;
    """


class FraudRepository:
    """Repository wrapping idempotent CRUD and analytics queries across 3 schemas."""

    def __init__(self, session: Any) -> None:
        """Initialize the repository with a database session.

        Args:
            session: Active SQLAlchemy `Session` (or compatible mock in tests).
        """
        self.session = session

    def _execute(self, sql: str, params: dict[str, Any]) -> Any:
        """Execute a parameterized SQL statement on the bound session."""
        try:
            from sqlalchemy import text

            stmt = text(sql)
        except ImportError:
            stmt = sql
        return self.session.execute(stmt, params)

    @staticmethod
    def _rows_to_dicts(result: Any) -> list[dict[str, Any]]:
        """Convert SQLAlchemy or mock query results into a list of dictionaries."""
        if hasattr(result, "mappings"):
            return [dict(row) for row in result.mappings().all()]
        if hasattr(result, "fetchall"):
            return [
                dict(row) if isinstance(row, dict) else {"value": row}
                for row in result.fetchall()
            ]
        return []

    # -------------------------------------------------------------------------
    # RAW & CORE WRITES
    # -------------------------------------------------------------------------

    def save_ingestion_batch(self, batch: RawIngestionBatch) -> RawIngestionBatch:
        """Create or update an ingestion batch record in `raw.ingestion_batches`.

        Args:
            batch: `RawIngestionBatch` entity to persist.

        Returns:
            The persisted `RawIngestionBatch` instance.
        """
        params = batch.to_dict()
        params["batch_id"] = str(batch.batch_id)
        params["error_summary"] = (
            json.dumps(batch.error_summary)
            if batch.error_summary is not None
            else None
        )
        self._execute(PostgresQueries.INSERT_INGESTION_BATCH, params)
        return batch

    def complete_ingestion_batch(
        self,
        batch: RawIngestionBatch,
        *,
        status: str = "SUCCEEDED",
        input_count: int = 0,
        accepted_count: int = 0,
        rejected_count: int = 0,
        error_summary: dict[str, Any] | None = None,
    ) -> RawIngestionBatch:
        """Finalize an ingestion batch with record counts and error summary.

        Args:
            batch: Target `RawIngestionBatch` entity.
            status: Final batch status (`SUCCEEDED`, `FAILED`, `PARTIAL`).
            input_count: Total input records read.
            accepted_count: Valid records promoted to `core`.
            rejected_count: Invalid/duplicate records quarantined in `raw`.
            error_summary: Optional JSON-serializable error breakdown.

        Returns:
            Updated `RawIngestionBatch` instance.
        """
        batch.completed_at = utc_now()
        batch.status = status
        batch.input_count = input_count
        batch.accepted_count = accepted_count
        batch.rejected_count = rejected_count
        batch.error_summary = error_summary
        return self.save_ingestion_batch(batch)

    def log_raw_transaction(self, raw_tx: RawTransaction) -> int | None:
        """Insert a raw transaction payload into `raw.raw_transactions`.

        Args:
            raw_tx: `RawTransaction` entity (valid or quarantined).

        Returns:
            Generated `raw_id` if returned by PostgreSQL, else `None`.
        """
        params = {
            "source_trans_num": raw_tx.source_trans_num,
            "source_name": raw_tx.source_name,
            "payload": json.dumps(raw_tx.payload, default=str),
            "is_valid": raw_tx.is_valid,
            "validation_errors": (
                json.dumps(raw_tx.validation_errors)
                if raw_tx.validation_errors is not None
                else None
            ),
            "batch_id": (
                str(raw_tx.batch_id)
                if isinstance(raw_tx.batch_id, UUID)
                else raw_tx.batch_id
            ),
            "ingested_at": raw_tx.ingested_at,
        }
        result = self._execute(PostgresQueries.INSERT_RAW_TRANSACTION, params)
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            raw_tx.raw_id = int(row[0])
        return raw_tx.raw_id

    def upsert_card(self, card: CoreCard) -> int | None:
        """Insert or update a cardholder record in `core.cards`.

        Args:
            card: `CoreCard` entity.

        Returns:
            Internal `card_id` if returned, else `None`.
        """
        result = self._execute(PostgresQueries.UPSERT_CARD, card.to_dict())
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            card.card_id = int(row[0])
        return card.card_id

    def upsert_merchant(self, merchant: CoreMerchant) -> int | None:
        """Insert or update a merchant record in `core.merchants`.

        Args:
            merchant: `CoreMerchant` entity.

        Returns:
            Internal `merchant_id` if returned, else `None`.
        """
        result = self._execute(PostgresQueries.UPSERT_MERCHANT, merchant.to_dict())
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            merchant.merchant_id = int(row[0])
        return merchant.merchant_id

    def insert_transaction_idempotent(self, tx: CoreTransaction) -> int | None:
        """Insert a normalized transaction into `core.transactions` idempotently.

        Args:
            tx: `CoreTransaction` entity.

        Returns:
            Generated `transaction_id` if newly inserted, or `None` if already
            present (`ON CONFLICT DO NOTHING`).
        """
        params = tx.to_dict()
        params["batch_id"] = (
            str(tx.batch_id) if isinstance(tx.batch_id, UUID) else tx.batch_id
        )
        result = self._execute(PostgresQueries.UPSERT_TRANSACTION, params)
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            tx.transaction_id = int(row[0])
        return tx.transaction_id

    def upsert_transaction_label(self, label: CoreTransactionLabel) -> None:
        """Store ground-truth fraud label in `core.transaction_labels`.

        Args:
            label: `CoreTransactionLabel` entity.
        """
        self._execute(PostgresQueries.UPSERT_TRANSACTION_LABEL, label.to_dict())

    def upsert_transaction_features(self, features: CoreTransactionFeature) -> None:
        """Store computed transaction features in `core.transaction_features`.

        Args:
            features: `CoreTransactionFeature` entity.
        """
        self._execute(PostgresQueries.UPSERT_TRANSACTION_FEATURES, features.to_dict())

    def save_prediction(self, prediction: CoreFraudPrediction) -> int | None:
        """Insert a risk score record into `core.fraud_predictions`.

        Args:
            prediction: `CoreFraudPrediction` entity.

        Returns:
            Generated `prediction_id` if returned, else `None`.
        """
        result = self._execute(
            PostgresQueries.INSERT_FRAUD_PREDICTION, prediction.to_dict()
        )
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            prediction.prediction_id = int(row[0])
        return prediction.prediction_id

    def create_alert(self, alert: CoreFraudAlert) -> int | None:
        """Insert an explainable alert record into `core.fraud_alerts`.

        Args:
            alert: `CoreFraudAlert` entity.

        Returns:
            Generated `alert_id` if returned, else `None`.
        """
        params = alert.to_dict()
        params["alert_reason"] = json.dumps(alert.alert_reason, default=str)
        result = self._execute(PostgresQueries.INSERT_FRAUD_ALERT, params)
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            alert.alert_id = int(row[0])
        return alert.alert_id

    # -------------------------------------------------------------------------
    # READ & ALERT WORKFLOW QUERIES (API & DASHBOARD)
    # -------------------------------------------------------------------------

    def get_transaction_by_trans_num(self, trans_num: str) -> dict[str, Any] | None:
        """Fetch a single normalized transaction by its business key `trans_num`.

        Args:
            trans_num: Unique Sparkov transaction identifier.

        Returns:
            Transaction record dictionary if found, otherwise `None`.
        """
        result = self._execute(
            PostgresQueries.SELECT_TRANSACTION_BY_TRANS_NUM,
            {"trans_num": trans_num},
        )
        rows = self._rows_to_dicts(result)
        return rows[0] if rows else None

    def get_recent_card_transactions(
        self,
        cc_num: str,
        since_unix_time: int,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Fetch recent transactions for a card to compute real-time velocity.

        Args:
            cc_num: Credit card number (`core.cards.cc_num`).
            since_unix_time: Inclusive Unix epoch lower bound (e.g., `now - 86400`).
            limit: Maximum number of recent rows to return.

        Returns:
            List of transaction dictionaries ordered newest-first.
        """
        result = self._execute(
            PostgresQueries.SELECT_RECENT_CARD_TRANSACTIONS,
            {"cc_num": cc_num, "since_unix_time": since_unix_time, "limit": limit},
        )
        return self._rows_to_dicts(result)

    def list_alerts(
        self,
        *,
        alert_status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List fraud alerts joined with transaction and prediction context.

        Args:
            alert_status: Optional status filter (`NEW`, `INVESTIGATING`,
                `CONFIRMED_FRAUD`, `FALSE_POSITIVE`).
            limit: Maximum number of alerts to return.
            offset: Pagination offset.

        Returns:
            List of enriched alert dictionaries ordered newest-first.

        Raises:
            ValueError: If `alert_status` is provided and not in
                `VALID_ALERT_STATUSES`.
        """
        if alert_status is not None and alert_status not in VALID_ALERT_STATUSES:
            raise ValueError(
                f"Invalid alert_status '{alert_status}'. "
                f"Expected one of {sorted(VALID_ALERT_STATUSES)}."
            )
        result = self._execute(
            PostgresQueries.SELECT_ALERTS,
            {"alert_status": alert_status, "limit": limit, "offset": offset},
        )
        return self._rows_to_dicts(result)

    def update_alert_status(
        self,
        alert_id: int,
        alert_status: str,
        *,
        reviewer_notes: str | None = None,
    ) -> int | None:
        """Update the review status and optional analyst notes for a fraud alert.

        Args:
            alert_id: Primary key of the alert in `core.fraud_alerts`.
            alert_status: New workflow status.
            reviewer_notes: Optional analyst investigation comments.

        Returns:
            Updated `alert_id` if the row existed, else `None`.

        Raises:
            ValueError: If `alert_status` is not in `VALID_ALERT_STATUSES`.
        """
        if alert_status not in VALID_ALERT_STATUSES:
            raise ValueError(
                f"Invalid alert_status '{alert_status}'. "
                f"Expected one of {sorted(VALID_ALERT_STATUSES)}."
            )
        result = self._execute(
            PostgresQueries.UPDATE_ALERT_STATUS,
            {
                "alert_id": alert_id,
                "alert_status": alert_status,
                "reviewer_notes": reviewer_notes,
                "reviewed_at": utc_now(),
            },
        )
        row = result.fetchone() if hasattr(result, "fetchone") else None
        return int(row[0]) if row is not None else None

    # -------------------------------------------------------------------------
    # ANALYTICS STAR-SCHEMA SYNC & KPI QUERIES
    # -------------------------------------------------------------------------

    def upsert_dim_time(self, dim_time: AnalyticsDimTime) -> None:
        """Insert a time-hour dimension row into `analytics.dim_time`."""
        self._execute(PostgresQueries.UPSERT_DIM_TIME, dim_time.to_dict())

    def upsert_dim_card(self, dim_card: AnalyticsDimCard) -> None:
        """Upsert a cardholder dimension row into `analytics.dim_cards`."""
        self._execute(PostgresQueries.UPSERT_DIM_CARD, dim_card.to_dict())

    def upsert_dim_merchant(self, dim_merchant: AnalyticsDimMerchant) -> None:
        """Upsert a merchant dimension row into `analytics.dim_merchants`."""
        self._execute(PostgresQueries.UPSERT_DIM_MERCHANT, dim_merchant.to_dict())

    def upsert_dim_category(self, dim_category: AnalyticsDimCategory) -> int | None:
        """Upsert a category dimension row into `analytics.dim_categories`.

        Args:
            dim_category: `AnalyticsDimCategory` entity.

        Returns:
            Surrogate `category_key` if returned, else `None`.
        """
        result = self._execute(
            PostgresQueries.UPSERT_DIM_CATEGORY, dim_category.to_dict()
        )
        row = result.fetchone() if hasattr(result, "fetchone") else None
        if row is not None:
            dim_category.category_key = int(row[0])
        return dim_category.category_key

    def upsert_fact_transaction(self, fact_tx: AnalyticsFactTransaction) -> None:
        """Upsert a scored transaction fact row into `analytics.fact_transactions`."""
        self._execute(PostgresQueries.UPSERT_FACT_TRANSACTION, fact_tx.to_dict())

    def get_daily_fraud_summary(self, *, limit: int = 30) -> list[dict[str, Any]]:
        """Query daily fraud metrics from `analytics.agg_daily_fraud`.

        Args:
            limit: Maximum number of recent days to return.

        Returns:
            List of daily KPI dictionaries ordered newest-first.
        """
        result = self._execute(
            PostgresQueries.SELECT_DAILY_FRAUD_SUMMARY, {"limit": limit}
        )
        return self._rows_to_dicts(result)

    def get_category_metrics(self) -> list[dict[str, Any]]:
        """Query per-category fraud KPIs from `analytics.agg_category_metrics`.

        Returns:
            List of category metric dictionaries ordered by suspicious rate.
        """
        result = self._execute(PostgresQueries.SELECT_CATEGORY_METRICS, {})
        return self._rows_to_dicts(result)
