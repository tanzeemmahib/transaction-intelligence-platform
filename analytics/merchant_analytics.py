"""Per-location merchant metrics that never collapse distinct cities."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from analytics.metrics import average_cents, median_cents, rate
from analytics.models import MerchantMetrics, MerchantLocationKey, Transaction
from analytics.time_analytics import daily_series


def merchant_metrics(transactions: Iterable[Transaction]) -> tuple[MerchantMetrics, ...]:
    groups: dict[MerchantLocationKey, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[transaction.merchant_location].append(transaction)

    output: list[MerchantMetrics] = []
    for location in sorted(groups):
        records = tuple(sorted(groups[location], key=lambda item: (item.occurred_at_utc, item.transaction_id)))
        names = {item.merchant_name for item in records}
        categories = {item.merchant_category for item in records}
        if len(names) != 1 or len(categories) != 1:
            raise ValueError(f"merchant location {location.label} has conflicting identity values")

        successful = tuple(item for item in records if item.is_successful)
        successful_amounts = tuple(item.amount_cents for item in successful)
        refunds = tuple(item for item in records if item.is_refund)
        declines = tuple(item for item in records if item.is_declined)

        output.append(
            MerchantMetrics(
                merchant_location=location,
                merchant_name=next(iter(names)),
                merchant_category=next(iter(categories)),
                transaction_count=len(records),
                successful_transaction_count=len(successful),
                successful_revenue_cents=sum(successful_amounts),
                average_successful_purchase_cents=average_cents(successful_amounts),
                median_successful_purchase_cents=median_cents(successful_amounts),
                unique_customer_count=len({item.account_id for item in records}),
                refund_count=len(refunds),
                refunded_amount_cents=sum(item.amount_cents for item in refunds),
                refund_rate=rate(len(refunds), len(records)),
                decline_count=len(declines),
                decline_rate=rate(len(declines), len(records)),
                failure_count=len(declines),
                failure_rate=rate(len(declines), len(records)),
                first_transaction_timestamp=records[0].occurred_at_utc,
                latest_transaction_timestamp=records[-1].occurred_at_utc,
                daily_successful_metrics=daily_series(records, fill_missing=False),
            )
        )
    return tuple(output)
