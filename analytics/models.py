"""Immutable domain models shared by all analytics input modes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from backend.app.transaction_generator import (
    CITIES,
    CURRENCY,
    MERCHANTS,
    PAYMENT_METHODS,
    PAYMENT_METHODS_BY_CHANNEL,
    STATUSES,
)


Severity = Literal["low", "medium", "high"]
SUPPORTED_CATEGORIES = frozenset(merchant.category for merchant in MERCHANTS)
SUPPORTED_LOCATIONS = frozenset(CITIES)


@dataclass(frozen=True, order=True)
class MerchantLocationKey:
    """Stable identity for one merchant at one generated Canadian location."""

    merchant_id: str
    city: str
    province: str

    @property
    def label(self) -> str:
        return f"{self.merchant_id}|{self.city}|{self.province}"


@dataclass(frozen=True)
class Transaction:
    """A fully validated transaction independent of CSV or database storage."""

    transaction_id: str
    occurred_at_utc: datetime
    account_id: str
    merchant_location: MerchantLocationKey
    merchant_name: str
    merchant_category: str
    amount_cents: int
    currency: str
    payment_method: str
    channel: str
    status: str

    def __post_init__(self) -> None:
        text_values = {
            "transaction_id": self.transaction_id,
            "account_id": self.account_id,
            "merchant_id": self.merchant_location.merchant_id,
            "merchant_name": self.merchant_name,
            "merchant_category": self.merchant_category,
            "city": self.merchant_location.city,
            "province": self.merchant_location.province,
        }
        for field, value in text_values.items():
            if not value or not value.strip():
                raise ValueError(f"{field} must not be blank")

        if isinstance(self.amount_cents, bool) or not isinstance(self.amount_cents, int):
            raise TypeError("amount_cents must be an integer")
        if self.amount_cents <= 0:
            raise ValueError("amount_cents must be greater than zero")
        if self.occurred_at_utc.tzinfo is None or self.occurred_at_utc.utcoffset() is None:
            raise ValueError("occurred_at_utc must be timezone-aware")

        object.__setattr__(self, "occurred_at_utc", self.occurred_at_utc.astimezone(UTC))

        if self.currency != CURRENCY:
            raise ValueError(f"unsupported currency: {self.currency}")
        if self.status not in STATUSES:
            raise ValueError(f"unsupported status: {self.status}")
        if self.payment_method not in PAYMENT_METHODS:
            raise ValueError(f"unsupported payment_method: {self.payment_method}")
        if self.channel not in PAYMENT_METHODS_BY_CHANNEL:
            raise ValueError(f"unsupported channel: {self.channel}")
        if self.payment_method not in PAYMENT_METHODS_BY_CHANNEL[self.channel]:
            raise ValueError("payment_method is inconsistent with channel")
        if self.merchant_category not in SUPPORTED_CATEGORIES:
            raise ValueError(f"unsupported merchant_category: {self.merchant_category}")
        if (self.merchant_location.city, self.merchant_location.province) not in SUPPORTED_LOCATIONS:
            raise ValueError("merchant city and province are inconsistent")

    @property
    def is_successful(self) -> bool:
        return self.status == "approved"

    @property
    def is_declined(self) -> bool:
        return self.status == "declined"

    @property
    def is_refund(self) -> bool:
        return self.status == "reversed"

    @property
    def is_online(self) -> bool:
        return self.channel in {"online", "mobile"}


@dataclass(frozen=True)
class AggregateMetric:
    key: str
    transaction_count: int
    all_amount_cents: int
    successful_transaction_count: int
    successful_amount_cents: int


@dataclass(frozen=True)
class SummaryMetrics:
    transaction_count: int
    all_amount_cents: int
    successful_transaction_count: int
    successful_amount_cents: int
    average_amount_cents: Decimal | None
    median_amount_cents: Decimal | None
    average_successful_amount_cents: Decimal | None
    median_successful_amount_cents: Decimal | None
    minimum_amount_cents: int | None
    maximum_amount_cents: int | None
    earliest_timestamp: datetime | None
    latest_timestamp: datetime | None
    unique_account_count: int
    unique_merchant_location_count: int


@dataclass(frozen=True)
class TimeSeriesPoint:
    period_start: date
    transaction_count: int
    all_amount_cents: int
    successful_transaction_count: int
    successful_amount_cents: int


@dataclass(frozen=True)
class RollingPoint:
    day: date
    successful_count_7d: int
    successful_amount_cents_7d: int
    successful_count_30d: int
    successful_amount_cents_30d: int


@dataclass(frozen=True)
class DistributionPoint:
    key: str
    transaction_count: int
    successful_transaction_count: int
    successful_amount_cents: int


@dataclass(frozen=True)
class CustomerMetrics:
    account_id: str
    transaction_count: int
    successful_transaction_count: int
    total_successful_spend_cents: int
    average_successful_purchase_cents: Decimal | None
    median_successful_purchase_cents: Decimal | None
    largest_successful_purchase_cents: int | None
    smallest_successful_purchase_cents: int | None
    first_transaction_timestamp: datetime
    latest_transaction_timestamp: datetime
    unique_merchant_location_count: int
    favorite_merchant_location: MerchantLocationKey | None
    favorite_merchant_category: str | None
    online_transaction_count: int
    in_person_transaction_count: int
    online_share: Decimal
    successful_transaction_rate: Decimal
    decline_count: int
    decline_rate: Decimal
    failed_count: int
    refund_count: int
    refunded_amount_cents: int


@dataclass(frozen=True)
class MerchantMetrics:
    merchant_location: MerchantLocationKey
    merchant_name: str
    merchant_category: str
    transaction_count: int
    successful_transaction_count: int
    successful_revenue_cents: int
    average_successful_purchase_cents: Decimal | None
    median_successful_purchase_cents: Decimal | None
    unique_customer_count: int
    refund_count: int
    refunded_amount_cents: int
    refund_rate: Decimal
    decline_count: int
    decline_rate: Decimal
    failure_count: int
    failure_rate: Decimal
    first_transaction_timestamp: datetime
    latest_transaction_timestamp: datetime
    daily_successful_metrics: tuple[TimeSeriesPoint, ...]


@dataclass(frozen=True)
class TimeAnalytics:
    daily: tuple[TimeSeriesPoint, ...]
    weekly: tuple[TimeSeriesPoint, ...]
    monthly: tuple[TimeSeriesPoint, ...]
    rolling: tuple[RollingPoint, ...]
    by_hour_utc: tuple[DistributionPoint, ...]
    by_day_of_week_utc: tuple[DistributionPoint, ...]
    weekday_weekend: tuple[DistributionPoint, ...]


@dataclass(frozen=True)
class EvidenceItem:
    key: str
    value: str | int


@dataclass(frozen=True)
class Anomaly:
    anomaly_id: str
    anomaly_type: str
    severity: Severity
    reason: str
    account_id: str | None
    transaction_id: str | None
    merchant_location: MerchantLocationKey | None
    occurred_at_utc: datetime | None
    window_start_utc: datetime | None
    window_end_utc: datetime | None
    evidence: tuple[EvidenceItem, ...]
    rule_id: str


@dataclass(frozen=True)
class GroupedMetrics:
    name: str
    values: tuple[AggregateMetric, ...]


@dataclass(frozen=True)
class CountMetric:
    key: str
    count: int


@dataclass(frozen=True)
class ConfigurationItem:
    key: str
    value: str | int


@dataclass(frozen=True)
class ReportMetadata:
    report_version: str
    generated_at_utc: datetime
    source_type: str
    source_identifier: str
    transaction_count: int
    period_start_utc: datetime | None
    period_end_utc: datetime | None
    reporting_timezone: str
    configuration_fingerprint: str


@dataclass(frozen=True)
class AnalyticsReport:
    metadata: ReportMetadata
    summary: SummaryMetrics
    grouped_metrics: tuple[GroupedMetrics, ...]
    customer_metrics: tuple[CustomerMetrics, ...]
    merchant_metrics: tuple[MerchantMetrics, ...]
    time_metrics: TimeAnalytics
    anomalies: tuple[Anomaly, ...]
    anomaly_counts_by_type: tuple[CountMetric, ...]
    anomaly_counts_by_severity: tuple[CountMetric, ...]
    rule_configuration: tuple[ConfigurationItem, ...]
