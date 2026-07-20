"""Offline tests for database invariant evaluation."""

from __future__ import annotations

from datetime import UTC, datetime

from database.scripts.validate_database import ValidationReport, find_invariant_failures


def valid_report() -> ValidationReport:
    return ValidationReport(
        transaction_count=1_000,
        unique_transaction_count=1_000,
        non_positive_amount_count=0,
        invalid_currency_count=0,
        invalid_status_count=0,
        invalid_payment_method_count=0,
        invalid_channel_count=0,
        missing_merchant_reference_count=0,
        orphan_transaction_count=0,
        total_amount_cents=13_431_803,
        minimum_timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        maximum_timestamp=datetime(2025, 12, 31, tzinfo=UTC),
        merchant_count=250,
        transactions_by_status={
            "approved": 886,
            "declined": 59,
            "pending": 43,
            "reversed": 12,
        },
    )


def test_valid_report_has_no_failures() -> None:
    assert find_invariant_failures(valid_report(), expected_count=1_000) == ()


def test_validation_reports_multiple_failures() -> None:
    report = ValidationReport(
        transaction_count=2,
        unique_transaction_count=1,
        non_positive_amount_count=1,
        invalid_currency_count=1,
        invalid_status_count=1,
        invalid_payment_method_count=1,
        invalid_channel_count=1,
        missing_merchant_reference_count=1,
        orphan_transaction_count=1,
        total_amount_cents=0,
        minimum_timestamp=None,
        maximum_timestamp=None,
        merchant_count=0,
        transactions_by_status={"approved": 1},
    )
    failures = find_invariant_failures(report, expected_count=1_000)
    combined = " | ".join(failures)
    assert "expected 1,000" in combined
    assert "not unique" in combined
    assert "non-positive" in combined
    assert "orphan" in combined
    assert "status groups" in combined
    assert "no merchants" in combined
    assert "timestamp bounds" in combined
