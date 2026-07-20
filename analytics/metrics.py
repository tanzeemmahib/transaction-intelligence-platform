"""Exact summary calculations for integer-cent transactions."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from analytics.models import SummaryMetrics, Transaction


CENT_AVERAGE_QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal("0.0001")


def average_cents(values: Iterable[int]) -> Decimal | None:
    """Return an exact Decimal average, rounded to 0.01 cent using half-up."""

    items = tuple(values)
    if not items:
        return None
    return (Decimal(sum(items)) / Decimal(len(items))).quantize(
        CENT_AVERAGE_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def median_cents(values: Iterable[int]) -> Decimal | None:
    """Return the exact middle value, or mean of two middle integer cents."""

    items = sorted(values)
    if not items:
        return None
    middle = len(items) // 2
    if len(items) % 2:
        result = Decimal(items[middle])
    else:
        result = Decimal(items[middle - 1] + items[middle]) / Decimal(2)
    return result.quantize(CENT_AVERAGE_QUANTUM, rounding=ROUND_HALF_UP)


def rate(numerator: int, denominator: int) -> Decimal:
    """Return a deterministic 0-to-1 rate rounded to four decimal places."""

    if denominator == 0:
        return Decimal("0.0000")
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        RATE_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def summary_metrics(transactions: Iterable[Transaction]) -> SummaryMetrics:
    """Calculate all-record activity and approved/completed value separately."""

    records = tuple(transactions)
    all_amounts = tuple(item.amount_cents for item in records)
    successful = tuple(item for item in records if item.is_successful)
    successful_amounts = tuple(item.amount_cents for item in successful)
    timestamps = tuple(item.occurred_at_utc for item in records)

    return SummaryMetrics(
        transaction_count=len(records),
        all_amount_cents=sum(all_amounts),
        successful_transaction_count=len(successful),
        successful_amount_cents=sum(successful_amounts),
        average_amount_cents=average_cents(all_amounts),
        median_amount_cents=median_cents(all_amounts),
        average_successful_amount_cents=average_cents(successful_amounts),
        median_successful_amount_cents=median_cents(successful_amounts),
        minimum_amount_cents=min(all_amounts, default=None),
        maximum_amount_cents=max(all_amounts, default=None),
        earliest_timestamp=min(timestamps, default=None),
        latest_timestamp=max(timestamps, default=None),
        unique_account_count=len({item.account_id for item in records}),
        unique_merchant_location_count=len({item.merchant_location for item in records}),
    )
