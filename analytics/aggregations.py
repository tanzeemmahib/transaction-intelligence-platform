"""Deterministically ordered grouped transaction metrics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Hashable, TypeVar

from analytics.models import AggregateMetric, GroupedMetrics, Transaction


GroupKey = TypeVar("GroupKey", bound=Hashable)


def grouped_metrics(
    transactions: Iterable[Transaction],
    key_function: Callable[[Transaction], GroupKey],
    label_function: Callable[[GroupKey], str] = str,
) -> tuple[AggregateMetric, ...]:
    groups: dict[GroupKey, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[key_function(transaction)].append(transaction)

    metrics: list[AggregateMetric] = []
    for key in sorted(groups):
        records = groups[key]
        successful = [item for item in records if item.is_successful]
        metrics.append(
            AggregateMetric(
                key=label_function(key),
                transaction_count=len(records),
                all_amount_cents=sum(item.amount_cents for item in records),
                successful_transaction_count=len(successful),
                successful_amount_cents=sum(item.amount_cents for item in successful),
            )
        )
    return tuple(metrics)


def group_by_status(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(transactions, lambda item: item.status)


def group_by_payment_method(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(transactions, lambda item: item.payment_method)


def group_by_channel(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(transactions, lambda item: item.channel)


def group_by_merchant_location(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(
        transactions,
        lambda item: item.merchant_location,
        lambda key: key.label,
    )


def group_by_merchant_category(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(transactions, lambda item: item.merchant_category)


def group_by_province(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(transactions, lambda item: item.merchant_location.province)


def group_by_city(transactions: Iterable[Transaction]) -> tuple[AggregateMetric, ...]:
    return grouped_metrics(transactions, lambda item: item.merchant_location.city)


def all_grouped_metrics(transactions: Iterable[Transaction]) -> tuple[GroupedMetrics, ...]:
    records = tuple(transactions)
    return (
        GroupedMetrics("status", group_by_status(records)),
        GroupedMetrics("payment_method", group_by_payment_method(records)),
        GroupedMetrics("channel", group_by_channel(records)),
        GroupedMetrics("merchant_location", group_by_merchant_location(records)),
        GroupedMetrics("merchant_category", group_by_merchant_category(records)),
        GroupedMetrics("province", group_by_province(records)),
        GroupedMetrics("city", group_by_city(records)),
    )
