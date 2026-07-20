"""UTC calendar series, distributions, and inclusive trailing windows."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date, timedelta

from analytics.models import (
    DistributionPoint,
    RollingPoint,
    TimeAnalytics,
    TimeSeriesPoint,
    Transaction,
)


def _point(period_start: date, records: list[Transaction]) -> TimeSeriesPoint:
    successful = [item for item in records if item.is_successful]
    return TimeSeriesPoint(
        period_start=period_start,
        transaction_count=len(records),
        all_amount_cents=sum(item.amount_cents for item in records),
        successful_transaction_count=len(successful),
        successful_amount_cents=sum(item.amount_cents for item in successful),
    )


def _empty_point(period_start: date) -> TimeSeriesPoint:
    return TimeSeriesPoint(period_start, 0, 0, 0, 0)


def _date_range(start: date, end: date) -> tuple[date, ...]:
    return tuple(start + timedelta(days=offset) for offset in range((end - start).days + 1))


def daily_series(
    transactions: Iterable[Transaction],
    *,
    fill_missing: bool = True,
) -> tuple[TimeSeriesPoint, ...]:
    groups: dict[date, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[transaction.occurred_at_utc.date()].append(transaction)
    if not groups:
        return ()
    days = _date_range(min(groups), max(groups)) if fill_missing else tuple(sorted(groups))
    return tuple(_point(day, groups[day]) if day in groups else _empty_point(day) for day in days)


def _aggregate_periods(
    transactions: Iterable[Transaction],
    period_function: Callable[[date], date],
) -> tuple[TimeSeriesPoint, ...]:
    groups: dict[date, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[period_function(transaction.occurred_at_utc.date())].append(transaction)
    return tuple(_point(period, groups[period]) for period in sorted(groups))


def weekly_series(transactions: Iterable[Transaction]) -> tuple[TimeSeriesPoint, ...]:
    return _aggregate_periods(
        transactions,
        lambda day: day - timedelta(days=day.weekday()),
    )


def monthly_series(transactions: Iterable[Transaction]) -> tuple[TimeSeriesPoint, ...]:
    return _aggregate_periods(transactions, lambda day: day.replace(day=1))


def rolling_series(daily: tuple[TimeSeriesPoint, ...]) -> tuple[RollingPoint, ...]:
    """Return inclusive trailing [day-6, day] and [day-29, day] windows."""

    output: list[RollingPoint] = []
    for index, point in enumerate(daily):
        seven = daily[max(0, index - 6) : index + 1]
        thirty = daily[max(0, index - 29) : index + 1]
        output.append(
            RollingPoint(
                day=point.period_start,
                successful_count_7d=sum(item.successful_transaction_count for item in seven),
                successful_amount_cents_7d=sum(item.successful_amount_cents for item in seven),
                successful_count_30d=sum(item.successful_transaction_count for item in thirty),
                successful_amount_cents_30d=sum(item.successful_amount_cents for item in thirty),
            )
        )
    return tuple(output)


def _distribution(
    transactions: tuple[Transaction, ...],
    keys: tuple[str, ...],
    key_function: Callable[[Transaction], str],
) -> tuple[DistributionPoint, ...]:
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[key_function(transaction)].append(transaction)
    output: list[DistributionPoint] = []
    for key in keys:
        records = groups[key]
        successful = [item for item in records if item.is_successful]
        output.append(
            DistributionPoint(
                key=key,
                transaction_count=len(records),
                successful_transaction_count=len(successful),
                successful_amount_cents=sum(item.amount_cents for item in successful),
            )
        )
    return tuple(output)


def build_time_analytics(transactions: Iterable[Transaction]) -> TimeAnalytics:
    records = tuple(transactions)
    daily = daily_series(records, fill_missing=True)
    hour_keys = tuple(f"{hour:02d}" for hour in range(24))
    weekday_keys = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    return TimeAnalytics(
        daily=daily,
        weekly=weekly_series(records),
        monthly=monthly_series(records),
        rolling=rolling_series(daily),
        by_hour_utc=_distribution(
            records,
            hour_keys,
            lambda item: f"{item.occurred_at_utc.hour:02d}",
        ),
        by_day_of_week_utc=_distribution(
            records,
            weekday_keys,
            lambda item: weekday_keys[item.occurred_at_utc.weekday()],
        ),
        weekday_weekend=_distribution(
            records,
            ("weekday", "weekend"),
            lambda item: "weekend" if item.occurred_at_utc.weekday() >= 5 else "weekday",
        ),
    )
