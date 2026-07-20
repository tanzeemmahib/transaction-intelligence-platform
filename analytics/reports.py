"""Compose complete reports and concise deterministic terminal views."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import Decimal

from analytics.aggregations import all_grouped_metrics
from analytics.anomalies import detect_anomalies
from analytics.config import AnalyticsConfig
from analytics.customer_analytics import customer_metrics
from analytics.merchant_analytics import merchant_metrics
from analytics.metrics import summary_metrics
from analytics.models import (
    AnalyticsReport,
    ConfigurationItem,
    CountMetric,
    CustomerMetrics,
    MerchantMetrics,
    ReportMetadata,
    TimeSeriesPoint,
    Transaction,
)
from analytics.repository import TransactionRepository
from analytics.time_analytics import build_time_analytics


REPORT_VERSION = "milestone3:v1"


def build_report(
    transactions: Iterable[Transaction],
    *,
    source_type: str,
    source_identifier: str,
    config: AnalyticsConfig | None = None,
    generated_at_utc: datetime | None = None,
) -> AnalyticsReport:
    configuration = config or AnalyticsConfig()
    records = tuple(sorted(transactions, key=lambda item: (item.occurred_at_utc, item.transaction_id)))
    generated_at = generated_at_utc or datetime.now(UTC)
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at_utc must be timezone-aware")
    generated_at = generated_at.astimezone(UTC)

    summary = summary_metrics(records)
    anomalies = detect_anomalies(records, configuration)
    type_counts = Counter(item.anomaly_type for item in anomalies)
    severity_counts = Counter(item.severity for item in anomalies)

    return AnalyticsReport(
        metadata=ReportMetadata(
            report_version=REPORT_VERSION,
            generated_at_utc=generated_at,
            source_type=source_type,
            source_identifier=source_identifier,
            transaction_count=len(records),
            period_start_utc=summary.earliest_timestamp,
            period_end_utc=summary.latest_timestamp,
            reporting_timezone="UTC",
            configuration_fingerprint=configuration.fingerprint,
        ),
        summary=summary,
        grouped_metrics=all_grouped_metrics(records),
        customer_metrics=customer_metrics(records),
        merchant_metrics=merchant_metrics(records),
        time_metrics=build_time_analytics(records),
        anomalies=anomalies,
        anomaly_counts_by_type=tuple(
            CountMetric(key, type_counts[key]) for key in sorted(type_counts)
        ),
        anomaly_counts_by_severity=tuple(
            CountMetric(key, severity_counts[key]) for key in ("low", "medium", "high")
            if severity_counts[key]
        ),
        rule_configuration=tuple(
            ConfigurationItem(key, value)
            for key, value in sorted(configuration.as_dict().items())
        ),
    )


def build_report_from_repository(
    repository: TransactionRepository,
    *,
    config: AnalyticsConfig | None = None,
    generated_at_utc: datetime | None = None,
) -> AnalyticsReport:
    records = repository.load_transactions()
    return build_report(
        records,
        source_type=repository.source_type,
        source_identifier=repository.source_identifier,
        config=config,
        generated_at_utc=generated_at_utc,
    )


def format_cad(cents: int) -> str:
    dollars = (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))
    return f"${dollars:,.2f} CAD"


def _format_optional_decimal(value: Decimal | None) -> str:
    return "n/a" if value is None else format(value, "f")


def _format_rate(value: Decimal) -> str:
    return f"{(value * Decimal(100)).quantize(Decimal('0.01'))}%"


def render_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    if not rows:
        return "(no records)"
    text_rows = [[str(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in text_rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    header_line = "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    separator = "  ".join("-" * width for width in widths)
    body = [
        "  ".join(value.ljust(widths[index]) for index, value in enumerate(row))
        for row in text_rows
    ]
    return "\n".join((header_line, separator, *body))


def render_summary(report: AnalyticsReport) -> str:
    summary = report.summary
    return "\n".join(
        (
            f"Source: {report.metadata.source_type} ({report.metadata.source_identifier})",
            f"Transactions: {summary.transaction_count:,}",
            f"All-record amount: {format_cad(summary.all_amount_cents)}",
            f"Approved transactions: {summary.successful_transaction_count:,}",
            f"Approved value: {format_cad(summary.successful_amount_cents)}",
            f"Average all-record amount (cents): {_format_optional_decimal(summary.average_amount_cents)}",
            f"Median all-record amount (cents): {_format_optional_decimal(summary.median_amount_cents)}",
            f"Unique accounts: {summary.unique_account_count:,}",
            f"Unique merchant locations: {summary.unique_merchant_location_count:,}",
            f"Period UTC: {summary.earliest_timestamp} to {summary.latest_timestamp}",
        )
    )


def render_customers(customers: Sequence[CustomerMetrics], limit: int) -> str:
    selected = customers[:limit]
    rows = [
        (
            item.account_id,
            item.transaction_count,
            item.successful_transaction_count,
            item.total_successful_spend_cents,
            _format_rate(item.successful_transaction_rate),
            item.refund_count,
            item.favorite_merchant_location.label if item.favorite_merchant_location else "n/a",
        )
        for item in selected
    ]
    return render_table(
        ("account", "count", "approved", "spend_cents", "approval", "refunds", "favorite_merchant"),
        rows,
    )


def render_merchants(merchants: Sequence[MerchantMetrics], limit: int) -> str:
    selected = merchants[:limit]
    rows = [
        (
            item.merchant_location.label,
            item.merchant_category,
            item.transaction_count,
            item.successful_transaction_count,
            item.successful_revenue_cents,
            _format_rate(item.decline_rate),
            item.refund_count,
        )
        for item in selected
    ]
    return render_table(
        ("merchant_location", "category", "count", "approved", "revenue_cents", "decline", "refunds"),
        rows,
    )


def render_daily(points: Sequence[TimeSeriesPoint], limit: int) -> str:
    selected = points[:limit]
    return render_table(
        ("date_utc", "count", "all_cents", "approved", "approved_cents"),
        [
            (
                point.period_start,
                point.transaction_count,
                point.all_amount_cents,
                point.successful_transaction_count,
                point.successful_amount_cents,
            )
            for point in selected
        ],
    )


def render_anomalies(report: AnalyticsReport, limit: int) -> str:
    counts = ", ".join(
        f"{item.key}={item.count}" for item in report.anomaly_counts_by_type
    ) or "none"
    rows = [
        (
            item.anomaly_id,
            item.severity,
            item.anomaly_type,
            item.account_id or "n/a",
            item.transaction_id or "n/a",
        )
        for item in report.anomalies[:limit]
    ]
    return f"Anomaly counts: {counts}\n" + render_table(
        ("anomaly_id", "severity", "type", "account", "transaction"), rows
    )
