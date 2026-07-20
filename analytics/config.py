"""Typed, validated configuration for deterministic anomaly rules."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any, Mapping


class AnalyticsConfigurationError(ValueError):
    """Raised when analytical rule configuration is invalid."""


_DECIMAL_FIELDS = {
    "spending_spike_mad_multiplier",
    "spending_spike_zero_mad_multiplier",
    "refund_rate_threshold",
    "improbable_travel_speed_kmh",
    "merchant_outlier_mad_multiplier",
}


@dataclass(frozen=True)
class AnalyticsConfig:
    """All anomaly thresholds and versioned rule identifiers."""

    large_transaction_threshold_cents: int = 50_000
    spending_spike_min_history: int = 5
    spending_spike_mad_multiplier: Decimal = Decimal("6")
    spending_spike_zero_mad_multiplier: Decimal = Decimal("3")
    spending_spike_minimum_delta_cents: int = 10_000
    decline_burst_count: int = 3
    decline_window_minutes: int = 10
    refund_minimum_transactions: int = 10
    refund_minimum_count: int = 3
    refund_rate_threshold: Decimal = Decimal("0.20")
    rapid_purchase_count: int = 3
    rapid_purchase_window_seconds: int = 300
    improbable_travel_speed_kmh: Decimal = Decimal("900")
    merchant_outlier_minimum_successful_count: int = 5
    merchant_outlier_minimum_peer_count: int = 5
    merchant_outlier_mad_multiplier: Decimal = Decimal("5")
    duplicate_lookalike_window_seconds: int = 120
    large_transaction_rule_id: str = "large_transaction:v1"
    spending_spike_rule_id: str = "account_spending_spike:v1"
    decline_burst_rule_id: str = "multiple_declines:v1"
    refund_frequency_rule_id: str = "high_refund_frequency:v1"
    rapid_purchase_rule_id: str = "rapid_purchases:v1"
    improbable_travel_rule_id: str = "improbable_location_movement:v1"
    merchant_outlier_rule_id: str = "merchant_outlier:v1"
    duplicate_lookalike_rule_id: str = "duplicate_looking_transactions:v1"

    def __post_init__(self) -> None:
        positive_integer_fields = (
            "large_transaction_threshold_cents",
            "spending_spike_min_history",
            "spending_spike_minimum_delta_cents",
            "decline_window_minutes",
            "refund_minimum_transactions",
            "refund_minimum_count",
            "rapid_purchase_window_seconds",
            "merchant_outlier_minimum_successful_count",
            "merchant_outlier_minimum_peer_count",
            "duplicate_lookalike_window_seconds",
        )
        for field_name in positive_integer_fields:
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise AnalyticsConfigurationError(f"{field_name} must be a positive integer")

        for field_name in ("decline_burst_count", "rapid_purchase_count"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 2:
                raise AnalyticsConfigurationError(f"{field_name} must be an integer of at least 2")

        for field_name in _DECIMAL_FIELDS:
            value = getattr(self, field_name)
            if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
                raise AnalyticsConfigurationError(
                    f"{field_name} must be a positive finite Decimal"
                )

        if self.refund_rate_threshold > 1:
            raise AnalyticsConfigurationError("refund_rate_threshold must not exceed 1")
        if self.refund_minimum_count > self.refund_minimum_transactions:
            raise AnalyticsConfigurationError(
                "refund_minimum_count must not exceed refund_minimum_transactions"
            )
        for field_info in fields(self):
            if field_info.name.endswith("_rule_id"):
                value = getattr(self, field_info.name)
                if not isinstance(value, str) or not value.strip():
                    raise AnalyticsConfigurationError(f"{field_info.name} must not be blank")

    def as_dict(self) -> dict[str, str | int]:
        values: dict[str, str | int] = {}
        for field_info in fields(self):
            value = getattr(self, field_info.name)
            values[field_info.name] = str(value) if isinstance(value, Decimal) else value
        return values

    @property
    def fingerprint(self) -> str:
        encoded = json.dumps(self.as_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @classmethod
    def from_mapping(cls, overrides: Mapping[str, Any]) -> AnalyticsConfig:
        known_fields = {field_info.name for field_info in fields(cls)}
        unexpected = sorted(set(overrides) - known_fields)
        if unexpected:
            raise AnalyticsConfigurationError(
                "unknown configuration fields: " + ", ".join(unexpected)
            )

        converted: dict[str, Any] = {}
        for key, value in overrides.items():
            if key in _DECIMAL_FIELDS:
                if isinstance(value, float):
                    raise AnalyticsConfigurationError(
                        f"{key} must be written as a JSON string to avoid binary floating point"
                    )
                try:
                    converted[key] = Decimal(str(value))
                except Exception as error:
                    raise AnalyticsConfigurationError(f"{key} is not a valid decimal") from error
            else:
                converted[key] = value
        return cls(**converted)
