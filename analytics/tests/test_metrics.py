"""Exact summary and cent-statistics tests."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from analytics.metrics import average_cents, median_cents, rate, summary_metrics
from analytics.tests.factories import make_transaction


def test_empty_summary_has_zero_counts_and_absent_statistics() -> None:
    summary = summary_metrics(())
    assert summary.transaction_count == 0
    assert summary.all_amount_cents == 0
    assert summary.average_amount_cents is None
    assert summary.median_amount_cents is None
    assert summary.earliest_timestamp is None


def test_one_transaction_summary() -> None:
    summary = summary_metrics((make_transaction(1, amount_cents=1_234),))
    assert summary.transaction_count == 1
    assert summary.all_amount_cents == 1_234
    assert summary.average_amount_cents == Decimal("1234.00")
    assert summary.median_amount_cents == Decimal("1234.00")
    assert summary.minimum_amount_cents == 1_234
    assert summary.maximum_amount_cents == 1_234


def test_integer_cent_precision_is_not_lost() -> None:
    summary = summary_metrics(
        (make_transaction(1, amount_cents=10), make_transaction(2, amount_cents=20))
    )
    assert summary.all_amount_cents == 30
    assert isinstance(summary.all_amount_cents, int)
    assert summary.average_amount_cents == Decimal("15.00")


def test_average_rounds_half_up_to_one_hundredth_cent() -> None:
    assert average_cents((1, 1, 2)) == Decimal("1.33")
    assert average_cents((1, 2, 2)) == Decimal("1.67")
    assert average_cents(()) is None


def test_even_and_odd_median_cases() -> None:
    assert median_cents((100, 300, 200)) == Decimal("200.00")
    assert median_cents((100, 200, 300, 400)) == Decimal("250.00")
    assert median_cents((1, 2)) == Decimal("1.50")


def test_all_unsuccessful_transactions_have_no_successful_average() -> None:
    records = (
        make_transaction(1, amount_cents=100, status="declined"),
        make_transaction(2, amount_cents=200, status="pending"),
        make_transaction(3, amount_cents=300, status="reversed"),
    )
    summary = summary_metrics(records)
    assert summary.all_amount_cents == 600
    assert summary.successful_transaction_count == 0
    assert summary.successful_amount_cents == 0
    assert summary.average_successful_amount_cents is None


def test_summary_tracks_period_accounts_merchants_and_approved_value() -> None:
    records = (
        make_transaction(1, account_id="ACC-A", amount_cents=100),
        make_transaction(
            2,
            account_id="ACC-B",
            amount_cents=900,
            status="declined",
            merchant_id="MER-0002",
            city="Toronto",
        ),
    )
    summary = summary_metrics(records)
    assert summary.successful_amount_cents == 100
    assert summary.unique_account_count == 2
    assert summary.unique_merchant_location_count == 2
    assert summary.earliest_timestamp == records[0].occurred_at_utc
    assert summary.latest_timestamp == records[1].occurred_at_utc


def test_rate_uses_decimal_and_handles_zero_denominator() -> None:
    assert rate(1, 3) == Decimal("0.3333")
    assert rate(0, 0) == Decimal("0.0000")
