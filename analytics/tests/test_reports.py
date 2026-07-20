"""Report composition and terminal presentation tests."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from analytics.config import AnalyticsConfig
from analytics.reports import build_report, format_cad, render_summary, render_table
from analytics.tests.factories import make_transaction


FIXED_REPORT_TIME = datetime(2026, 7, 20, 12, tzinfo=UTC)


def test_report_metadata_uses_fixed_timestamp_and_source() -> None:
    records = (make_transaction(1), make_transaction(2, status="declined"))
    report = build_report(
        records,
        source_type="csv",
        source_identifier="sample.csv",
        generated_at_utc=FIXED_REPORT_TIME,
    )
    assert report.metadata.generated_at_utc == FIXED_REPORT_TIME
    assert report.metadata.source_type == "csv"
    assert report.metadata.transaction_count == 2
    assert report.metadata.reporting_timezone == "UTC"
    assert report.metadata.configuration_fingerprint == AnalyticsConfig().fingerprint


def test_report_handles_empty_input() -> None:
    report = build_report(
        (),
        source_type="fixture",
        source_identifier="empty",
        generated_at_utc=FIXED_REPORT_TIME,
    )
    assert report.summary.transaction_count == 0
    assert report.customer_metrics == ()
    assert report.merchant_metrics == ()
    assert report.anomalies == ()
    assert report.metadata.period_start_utc is None


def test_report_requires_timezone_aware_generation_time() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        build_report(
            (),
            source_type="fixture",
            source_identifier="test",
            generated_at_utc=datetime(2026, 1, 1),
        )


def test_anomaly_counts_are_sorted_by_type_and_severity() -> None:
    config = AnalyticsConfig(large_transaction_threshold_cents=1_000)
    report = build_report(
        (make_transaction(1, amount_cents=1_000), make_transaction(2, amount_cents=2_000)),
        source_type="fixture",
        source_identifier="test",
        config=config,
        generated_at_utc=FIXED_REPORT_TIME,
    )
    assert [item.key for item in report.anomaly_counts_by_type] == sorted(
        item.key for item in report.anomaly_counts_by_type
    )
    assert [item.key for item in report.anomaly_counts_by_severity] == ["low", "high"]


def test_terminal_money_format_uses_integer_cents_boundary() -> None:
    assert format_cad(1_234) == "$12.34 CAD"
    assert format_cad(123_456_789) == "$1,234,567.89 CAD"


def test_terminal_table_is_readable_and_empty_safe() -> None:
    table = render_table(("name", "count"), (("approved", 10), ("declined", 2)))
    assert "name" in table
    assert "approved" in table
    assert "---" in table
    assert render_table(("name",), ()) == "(no records)"


def test_summary_distinguishes_all_activity_from_approved_value() -> None:
    report = build_report(
        (make_transaction(1, amount_cents=100), make_transaction(2, amount_cents=900, status="declined")),
        source_type="fixture",
        source_identifier="test",
        generated_at_utc=FIXED_REPORT_TIME,
    )
    output = render_summary(report)
    assert "All-record amount: $10.00 CAD" in output
    assert "Approved value: $1.00 CAD" in output
