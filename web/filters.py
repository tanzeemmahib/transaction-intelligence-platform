"""Validated, deterministic filtering shared by every HTTP endpoint."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from analytics.models import Anomaly, SUPPORTED_CATEGORIES, Transaction
from backend.app.transaction_generator import CITIES, STATUSES


SEVERITIES = ("low", "medium", "high")
SEVERITY_RANK = {severity: index for index, severity in enumerate(SEVERITIES)}
ANOMALY_TYPES = (
    "account_spending_spike",
    "duplicate_looking_transactions",
    "high_refund_frequency_account",
    "high_refund_frequency_merchant",
    "improbable_location_movement",
    "large_transaction",
    "merchant_outlier",
    "multiple_declines",
    "rapid_purchases",
)
SUPPORTED_CITIES = frozenset(city for city, _ in CITIES)
SUPPORTED_PROVINCES = frozenset(province for _, province in CITIES)
SUPPORTED_LOCATIONS = frozenset(CITIES)
CustomerSort = Literal["account_id", "successful_spend"]
MerchantSort = Literal["merchant_location", "successful_revenue"]


class FilterValidationError(ValueError):
    """Raised when a filter cannot be interpreted safely."""


@dataclass(frozen=True)
class TransactionFilters:
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = None
    account_id: str | None = None
    merchant_id: str | None = None
    city: str | None = None
    province: str | None = None
    category: str | None = None

    def validate(self) -> None:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise FilterValidationError("start_date must be on or before end_date")
        if self.status is not None and self.status not in STATUSES:
            raise FilterValidationError(f"unsupported status: {self.status}")
        if self.category is not None and self.category not in SUPPORTED_CATEGORIES:
            raise FilterValidationError(f"unsupported category: {self.category}")
        if self.city is not None and self.city not in SUPPORTED_CITIES:
            raise FilterValidationError(f"unsupported city: {self.city}")
        if self.province is not None and self.province not in SUPPORTED_PROVINCES:
            raise FilterValidationError(f"unsupported province: {self.province}")
        if self.city and self.province and (self.city, self.province) not in SUPPORTED_LOCATIONS:
            raise FilterValidationError("city and province do not describe a supported location")
        for name in ("account_id", "merchant_id"):
            value = getattr(self, name)
            if value is not None and not value.strip():
                raise FilterValidationError(f"{name} must not be blank")


@dataclass(frozen=True)
class AnomalyFilters:
    anomaly_type: str | None = None
    minimum_severity: str | None = None

    def validate(self) -> None:
        if self.anomaly_type is not None and self.anomaly_type not in ANOMALY_TYPES:
            raise FilterValidationError(f"unsupported anomaly_type: {self.anomaly_type}")
        if self.minimum_severity is not None and self.minimum_severity not in SEVERITIES:
            raise FilterValidationError(
                f"unsupported minimum_severity: {self.minimum_severity}"
            )


def filter_transactions(
    transactions: tuple[Transaction, ...], filters: TransactionFilters
) -> tuple[Transaction, ...]:
    """Return the stable source order after applying inclusive UTC-date filters."""

    filters.validate()
    return tuple(
        transaction
        for transaction in transactions
        if (filters.start_date is None or transaction.occurred_at_utc.date() >= filters.start_date)
        and (filters.end_date is None or transaction.occurred_at_utc.date() <= filters.end_date)
        and (filters.status is None or transaction.status == filters.status)
        and (filters.account_id is None or transaction.account_id == filters.account_id)
        and (
            filters.merchant_id is None
            or transaction.merchant_location.merchant_id == filters.merchant_id
        )
        and (filters.city is None or transaction.merchant_location.city == filters.city)
        and (
            filters.province is None
            or transaction.merchant_location.province == filters.province
        )
        and (filters.category is None or transaction.merchant_category == filters.category)
    )


def filter_anomalies(
    anomalies: tuple[Anomaly, ...], filters: AnomalyFilters
) -> tuple[Anomaly, ...]:
    filters.validate()
    minimum_rank = (
        SEVERITY_RANK[filters.minimum_severity]
        if filters.minimum_severity is not None
        else 0
    )
    return tuple(
        anomaly
        for anomaly in anomalies
        if (filters.anomaly_type is None or anomaly.anomaly_type == filters.anomaly_type)
        and SEVERITY_RANK[anomaly.severity] >= minimum_rank
    )
