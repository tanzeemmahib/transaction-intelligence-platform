"""Domain model and configuration validation tests."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from analytics.config import AnalyticsConfig, AnalyticsConfigurationError
from analytics.models import MerchantLocationKey
from analytics.tests.factories import make_transaction


def test_transaction_is_immutable_and_normalizes_timestamp_to_utc() -> None:
    transaction = make_transaction(
        1,
        occurred_at_utc=datetime(2025, 1, 1, 5, tzinfo=timezone(timedelta(hours=5))),
    )
    assert transaction.occurred_at_utc == datetime(2025, 1, 1, tzinfo=UTC)
    with pytest.raises(FrozenInstanceError):
        transaction.status = "declined"  # type: ignore[misc]


def test_transaction_requires_timezone_aware_timestamp() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        make_transaction(1, occurred_at_utc=datetime(2025, 1, 1))


@pytest.mark.parametrize("amount", [0, -1])
def test_transaction_requires_positive_integer_cents(amount: int) -> None:
    with pytest.raises(ValueError, match="greater than zero"):
        make_transaction(1, amount_cents=amount)
    with pytest.raises(TypeError, match="integer"):
        make_transaction(1, amount_cents=1.5)  # type: ignore[arg-type]


def test_transaction_rejects_invalid_enum_and_location_values() -> None:
    with pytest.raises(ValueError, match="unsupported status"):
        make_transaction(1, status="failed")
    with pytest.raises(ValueError, match="inconsistent"):
        make_transaction(1, city="Toronto", province="BC")
    with pytest.raises(ValueError, match="payment_method"):
        make_transaction(1, channel="in_store", payment_method="bank_transfer")


def test_transaction_status_and_channel_properties() -> None:
    assert make_transaction(1).is_successful
    assert make_transaction(2, status="declined").is_declined
    assert make_transaction(3, status="reversed").is_refund
    assert make_transaction(4, channel="mobile", payment_method="digital_wallet").is_online
    assert not make_transaction(5, channel="in_store").is_online


def test_merchant_location_key_keeps_same_merchant_in_distinct_cities() -> None:
    vancouver = MerchantLocationKey("MER-0001", "Vancouver", "BC")
    toronto = MerchantLocationKey("MER-0001", "Toronto", "ON")
    assert vancouver != toronto
    assert sorted((toronto, vancouver)) == [toronto, vancouver]


def test_default_config_is_valid_and_fingerprint_is_deterministic() -> None:
    first = AnalyticsConfig()
    second = AnalyticsConfig()
    assert first.large_transaction_threshold_cents == 50_000
    assert first.fingerprint == second.fingerprint
    assert len(first.fingerprint) == 64


@pytest.mark.parametrize(
    "overrides",
    [
        {"large_transaction_threshold_cents": 0},
        {"decline_burst_count": 1},
        {"refund_rate_threshold": Decimal("1.1")},
        {"refund_minimum_transactions": 2, "refund_minimum_count": 3},
        {"large_transaction_rule_id": ""},
    ],
)
def test_config_rejects_invalid_thresholds(overrides) -> None:
    with pytest.raises(AnalyticsConfigurationError):
        AnalyticsConfig(**overrides)


def test_config_mapping_rejects_unknowns_and_binary_float_decimals() -> None:
    with pytest.raises(AnalyticsConfigurationError, match="unknown"):
        AnalyticsConfig.from_mapping({"unknown": 1})
    with pytest.raises(AnalyticsConfigurationError, match="JSON string"):
        AnalyticsConfig.from_mapping({"refund_rate_threshold": 0.2})
    config = AnalyticsConfig.from_mapping({"refund_rate_threshold": "0.25"})
    assert config.refund_rate_threshold == Decimal("0.25")
