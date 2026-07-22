"""Map domain reports to stable, display-ready HTTP contracts."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from math import ceil
from typing import Sequence, TypeVar

from analytics.metrics import rate
from analytics.models import (
    AggregateMetric,
    AnalyticsReport,
    Anomaly,
    CustomerMetrics,
    DistributionPoint,
    MerchantMetrics,
    TimeSeriesPoint,
)
from web.filters import CustomerSort, MerchantSort
from web.schemas import (
    AggregateResponse,
    AnomalyPage,
    AnomalyResponse,
    CountResponse,
    CustomerPage,
    CustomerResponse,
    DistributionResponse,
    MerchantPage,
    MerchantResponse,
    PageMeta,
    RollingPointResponse,
    SummaryResponse,
    TimePointResponse,
    TimeSeriesResponse,
)


Item = TypeVar("Item")


def _datetime_text(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value is not None else None


def _decimal_text(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


def _aggregate(item: AggregateMetric) -> AggregateResponse:
    return AggregateResponse(
        key=item.key,
        transaction_count=item.transaction_count,
        all_amount_cents=item.all_amount_cents,
        approved_transaction_count=item.successful_transaction_count,
        approved_amount_cents=item.successful_amount_cents,
    )


def _group(report: AnalyticsReport, name: str) -> tuple[AggregateMetric, ...]:
    return next(group.values for group in report.grouped_metrics if group.name == name)


def present_summary(report: AnalyticsReport) -> SummaryResponse:
    statuses = _group(report, "status")
    reversed_group = next((item for item in statuses if item.key == "reversed"), None)
    summary = report.summary
    return SummaryResponse(
        source_type=report.metadata.source_type,
        source_identifier=report.metadata.source_identifier,
        transaction_count=summary.transaction_count,
        all_amount_cents=summary.all_amount_cents,
        approved_transaction_count=summary.successful_transaction_count,
        approved_amount_cents=summary.successful_amount_cents,
        approval_rate=format(
            rate(summary.successful_transaction_count, summary.transaction_count), "f"
        ),
        reversal_count=reversed_group.transaction_count if reversed_group else 0,
        reversed_amount_cents=reversed_group.all_amount_cents if reversed_group else 0,
        average_amount_cents=_decimal_text(summary.average_amount_cents),
        median_amount_cents=_decimal_text(summary.median_amount_cents),
        minimum_amount_cents=summary.minimum_amount_cents,
        maximum_amount_cents=summary.maximum_amount_cents,
        unique_customer_count=summary.unique_account_count,
        merchant_location_count=summary.unique_merchant_location_count,
        period_start_utc=_datetime_text(summary.earliest_timestamp),
        period_end_utc=_datetime_text(summary.latest_timestamp),
        anomaly_count=len(report.anomalies),
        status_distribution=tuple(_aggregate(item) for item in statuses),
        province_distribution=tuple(
            _aggregate(item) for item in _group(report, "province")
        ),
    )


def _page(items: Sequence[Item], page: int, page_size: int) -> tuple[tuple[Item, ...], PageMeta]:
    total = len(items)
    start = (page - 1) * page_size
    selected = tuple(items[start : start + page_size])
    return selected, PageMeta(
        page=page,
        page_size=page_size,
        total_items=total,
        total_pages=ceil(total / page_size) if total else 0,
    )


def _customer(item: CustomerMetrics) -> CustomerResponse:
    return CustomerResponse(
        account_id=item.account_id,
        transaction_count=item.transaction_count,
        approved_transaction_count=item.successful_transaction_count,
        approved_spend_cents=item.total_successful_spend_cents,
        average_approved_purchase_cents=_decimal_text(
            item.average_successful_purchase_cents
        ),
        median_approved_purchase_cents=_decimal_text(
            item.median_successful_purchase_cents
        ),
        largest_approved_purchase_cents=item.largest_successful_purchase_cents,
        smallest_approved_purchase_cents=item.smallest_successful_purchase_cents,
        first_transaction_utc=_datetime_text(item.first_transaction_timestamp) or "",
        latest_transaction_utc=_datetime_text(item.latest_transaction_timestamp) or "",
        unique_merchant_location_count=item.unique_merchant_location_count,
        favorite_merchant_location=(
            item.favorite_merchant_location.label
            if item.favorite_merchant_location is not None
            else None
        ),
        favorite_merchant_category=item.favorite_merchant_category,
        online_transaction_count=item.online_transaction_count,
        in_person_transaction_count=item.in_person_transaction_count,
        online_share=format(item.online_share, "f"),
        approval_rate=format(item.successful_transaction_rate, "f"),
        decline_count=item.decline_count,
        decline_rate=format(item.decline_rate, "f"),
        failure_count=item.failed_count,
        reversal_count=item.refund_count,
        reversed_amount_cents=item.refunded_amount_cents,
    )


def present_customers(
    customers: tuple[CustomerMetrics, ...],
    *,
    page: int,
    page_size: int,
    sort: CustomerSort,
) -> CustomerPage:
    if sort == "successful_spend":
        ordered = tuple(
            sorted(
                customers,
                key=lambda item: (
                    -item.total_successful_spend_cents,
                    -item.successful_transaction_count,
                    item.account_id,
                ),
            )
        )
    else:
        ordered = tuple(sorted(customers, key=lambda item: item.account_id))
    selected, metadata = _page(ordered, page, page_size)
    return CustomerPage(items=tuple(_customer(item) for item in selected), page=metadata)


def _time_point(item: TimeSeriesPoint) -> TimePointResponse:
    return TimePointResponse(
        period_start=item.period_start.isoformat(),
        transaction_count=item.transaction_count,
        all_amount_cents=item.all_amount_cents,
        approved_transaction_count=item.successful_transaction_count,
        approved_amount_cents=item.successful_amount_cents,
    )


def _merchant(item: MerchantMetrics) -> MerchantResponse:
    location = item.merchant_location
    return MerchantResponse(
        merchant_location=location.label,
        merchant_id=location.merchant_id,
        merchant_name=item.merchant_name,
        category=item.merchant_category,
        city=location.city,
        province=location.province,
        transaction_count=item.transaction_count,
        approved_transaction_count=item.successful_transaction_count,
        approved_revenue_cents=item.successful_revenue_cents,
        average_approved_purchase_cents=_decimal_text(
            item.average_successful_purchase_cents
        ),
        median_approved_purchase_cents=_decimal_text(
            item.median_successful_purchase_cents
        ),
        unique_customer_count=item.unique_customer_count,
        reversal_count=item.refund_count,
        reversed_amount_cents=item.refunded_amount_cents,
        reversal_rate=format(item.refund_rate, "f"),
        decline_count=item.decline_count,
        decline_rate=format(item.decline_rate, "f"),
        failure_count=item.failure_count,
        failure_rate=format(item.failure_rate, "f"),
        first_transaction_utc=_datetime_text(item.first_transaction_timestamp) or "",
        latest_transaction_utc=_datetime_text(item.latest_transaction_timestamp) or "",
        daily_approved_metrics=tuple(
            _time_point(point) for point in item.daily_successful_metrics
        ),
    )


def present_merchants(
    merchants: tuple[MerchantMetrics, ...],
    *,
    page: int,
    page_size: int,
    sort: MerchantSort,
) -> MerchantPage:
    if sort == "successful_revenue":
        ordered = tuple(
            sorted(
                merchants,
                key=lambda item: (
                    -item.successful_revenue_cents,
                    -item.successful_transaction_count,
                    item.merchant_location,
                ),
            )
        )
    else:
        ordered = tuple(sorted(merchants, key=lambda item: item.merchant_location))
    selected, metadata = _page(ordered, page, page_size)
    return MerchantPage(items=tuple(_merchant(item) for item in selected), page=metadata)


def _distribution(item: DistributionPoint) -> DistributionResponse:
    return DistributionResponse(
        key=item.key,
        transaction_count=item.transaction_count,
        approved_transaction_count=item.successful_transaction_count,
        approved_amount_cents=item.successful_amount_cents,
    )


def present_time_series(report: AnalyticsReport) -> TimeSeriesResponse:
    metrics = report.time_metrics
    return TimeSeriesResponse(
        daily=tuple(_time_point(item) for item in metrics.daily),
        weekly=tuple(_time_point(item) for item in metrics.weekly),
        monthly=tuple(_time_point(item) for item in metrics.monthly),
        rolling=tuple(
            RollingPointResponse(
                day=item.day.isoformat(),
                approved_count_7d=item.successful_count_7d,
                approved_amount_cents_7d=item.successful_amount_cents_7d,
                approved_count_30d=item.successful_count_30d,
                approved_amount_cents_30d=item.successful_amount_cents_30d,
            )
            for item in metrics.rolling
        ),
        by_hour_utc=tuple(_distribution(item) for item in metrics.by_hour_utc),
        by_day_of_week_utc=tuple(
            _distribution(item) for item in metrics.by_day_of_week_utc
        ),
        weekday_weekend=tuple(
            _distribution(item) for item in metrics.weekday_weekend
        ),
    )


def _anomaly(item: Anomaly) -> AnomalyResponse:
    return AnomalyResponse(
        anomaly_id=item.anomaly_id,
        anomaly_type=item.anomaly_type,
        severity=item.severity,
        reason=item.reason,
        account_id=item.account_id,
        transaction_id=item.transaction_id,
        merchant_location=(
            item.merchant_location.label if item.merchant_location is not None else None
        ),
        occurred_at_utc=_datetime_text(item.occurred_at_utc),
        window_start_utc=_datetime_text(item.window_start_utc),
        window_end_utc=_datetime_text(item.window_end_utc),
        evidence={evidence.key: evidence.value for evidence in item.evidence},
        rule_id=item.rule_id,
    )


def present_anomalies(
    report: AnalyticsReport, *, page: int, page_size: int
) -> AnomalyPage:
    selected, metadata = _page(report.anomalies, page, page_size)
    return AnomalyPage(
        items=tuple(_anomaly(item) for item in selected),
        page=metadata,
        counts_by_type=tuple(
            CountResponse(key=item.key, count=item.count)
            for item in report.anomaly_counts_by_type
        ),
        counts_by_severity=tuple(
            CountResponse(key=item.key, count=item.count)
            for item in report.anomaly_counts_by_severity
        ),
    )


def present_anomaly(item: Anomaly) -> AnomalyResponse:
    return _anomaly(item)
