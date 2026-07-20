"""UTC calendar aggregation and rolling-window tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from analytics.tests.factories import make_transaction
from analytics.time_analytics import (
    build_time_analytics,
    daily_series,
    monthly_series,
    rolling_series,
    weekly_series,
)


def test_empty_time_analytics() -> None:
    analytics = build_time_analytics(())
    assert analytics.daily == ()
    assert analytics.rolling == ()
    assert len(analytics.by_hour_utc) == 24
    assert sum(item.transaction_count for item in analytics.by_hour_utc) == 0


def test_daily_series_fills_missing_dates_with_zeros() -> None:
    first = make_transaction(1, occurred_at_utc=datetime(2025, 1, 1, tzinfo=UTC))
    third = make_transaction(2, occurred_at_utc=datetime(2025, 1, 3, tzinfo=UTC))
    daily = daily_series((third, first))
    assert [point.period_start.isoformat() for point in daily] == [
        "2025-01-01",
        "2025-01-02",
        "2025-01-03",
    ]
    assert daily[1].transaction_count == 0


def test_utc_date_boundary_uses_normalized_utc() -> None:
    records = (
        make_transaction(1, occurred_at_utc=datetime(2025, 1, 1, 23, 59, tzinfo=UTC)),
        make_transaction(2, occurred_at_utc=datetime(2025, 1, 2, 0, 0, tzinfo=UTC)),
    )
    assert [point.transaction_count for point in daily_series(records)] == [1, 1]


def test_week_starts_on_monday_and_crosses_year_boundary() -> None:
    records = (
        make_transaction(1, occurred_at_utc=datetime(2024, 12, 29, tzinfo=UTC)),  # Sunday
        make_transaction(2, occurred_at_utc=datetime(2024, 12, 30, tzinfo=UTC)),  # Monday
    )
    weekly = weekly_series(records)
    assert [point.period_start.isoformat() for point in weekly] == ["2024-12-23", "2024-12-30"]


def test_monthly_series_uses_first_day_and_orders_months() -> None:
    records = (
        make_transaction(1, occurred_at_utc=datetime(2025, 2, 1, tzinfo=UTC)),
        make_transaction(2, occurred_at_utc=datetime(2025, 1, 31, tzinfo=UTC)),
    )
    monthly = monthly_series(records)
    assert [point.period_start.isoformat() for point in monthly] == ["2025-01-01", "2025-02-01"]


def test_hour_day_and_weekend_distributions_are_complete() -> None:
    saturday = datetime(2025, 1, 4, 17, tzinfo=UTC)
    analytics = build_time_analytics((make_transaction(1, occurred_at_utc=saturday),))
    assert analytics.by_hour_utc[17].transaction_count == 1
    assert analytics.by_day_of_week_utc[5].key == "Saturday"
    assert analytics.by_day_of_week_utc[5].transaction_count == 1
    assert analytics.weekday_weekend[1].successful_amount_cents == 1_000


def test_rolling_seven_day_window_includes_current_day() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = tuple(
        make_transaction(index, occurred_at_utc=start + timedelta(days=index - 1), amount_cents=100)
        for index in range(1, 9)
    )
    rolling = rolling_series(daily_series(records))
    assert rolling[5].successful_count_7d == 6
    assert rolling[6].successful_count_7d == 7
    assert rolling[7].successful_count_7d == 7
    assert rolling[7].successful_amount_cents_7d == 700


def test_rolling_thirty_day_window_drops_day_thirty_one() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = tuple(
        make_transaction(index, occurred_at_utc=start + timedelta(days=index - 1), amount_cents=index)
        for index in range(1, 32)
    )
    rolling = rolling_series(daily_series(records))
    assert rolling[29].successful_count_30d == 30
    assert rolling[30].successful_count_30d == 30
    assert rolling[30].successful_amount_cents_30d == sum(range(2, 32))


def test_unsuccessful_transactions_contribute_activity_but_not_rolling_success() -> None:
    record = make_transaction(1, status="declined", amount_cents=999)
    daily = daily_series((record,))
    rolling = rolling_series(daily)
    assert daily[0].all_amount_cents == 999
    assert daily[0].successful_amount_cents == 0
    assert rolling[0].successful_count_7d == 0
