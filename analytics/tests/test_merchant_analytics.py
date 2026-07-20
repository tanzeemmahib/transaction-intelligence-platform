"""Per-location merchant analytics tests."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from analytics.merchant_analytics import merchant_metrics
from analytics.tests.factories import make_transaction


def test_same_merchant_id_in_different_locations_is_not_collapsed() -> None:
    metrics = merchant_metrics(
        (
            make_transaction(1, merchant_id="MER-0001", city="Vancouver"),
            make_transaction(2, merchant_id="MER-0001", city="Toronto"),
        )
    )
    assert len(metrics) == 2
    assert {item.merchant_location.city for item in metrics} == {"Toronto", "Vancouver"}


def test_merchant_successful_revenue_and_average_exclude_other_statuses() -> None:
    metric = merchant_metrics(
        (
            make_transaction(1, amount_cents=100),
            make_transaction(2, amount_cents=300),
            make_transaction(3, amount_cents=10_000, status="declined"),
        )
    )[0]
    assert metric.successful_revenue_cents == 400
    assert metric.average_successful_purchase_cents == Decimal("200.00")
    assert metric.median_successful_purchase_cents == Decimal("200.00")


def test_merchant_with_no_success_has_absent_average() -> None:
    metric = merchant_metrics((make_transaction(1, status="pending"),))[0]
    assert metric.successful_transaction_count == 0
    assert metric.average_successful_purchase_cents is None


def test_merchant_rates_customers_and_refunds() -> None:
    metric = merchant_metrics(
        (
            make_transaction(1, account_id="ACC-A"),
            make_transaction(2, account_id="ACC-B", status="declined"),
            make_transaction(3, account_id="ACC-A", status="reversed", amount_cents=500),
            make_transaction(4, account_id="ACC-B", status="pending"),
        )
    )[0]
    assert metric.unique_customer_count == 2
    assert metric.decline_count == 1
    assert metric.failure_count == 1
    assert metric.decline_rate == Decimal("0.2500")
    assert metric.refund_rate == Decimal("0.2500")
    assert metric.refunded_amount_cents == 500


def test_merchant_daily_metrics_include_active_dates_without_sparse_zero_expansion() -> None:
    first = make_transaction(1)
    third = make_transaction(2, occurred_at_utc=first.occurred_at_utc + timedelta(days=2))
    daily = merchant_metrics((first, third))[0].daily_successful_metrics
    assert len(daily) == 2
    assert [point.successful_transaction_count for point in daily] == [1, 1]


def test_merchant_identity_conflict_is_not_silently_ignored() -> None:
    records = (
        make_transaction(1, merchant_name="Maple Basket Market"),
        make_transaction(2, merchant_name="Conflicting Merchant"),
    )
    with pytest.raises(ValueError, match="conflicting"):
        merchant_metrics(records)
