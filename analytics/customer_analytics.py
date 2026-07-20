"""Per-account analytical metrics with explicit deterministic tie-breaking."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from analytics.metrics import average_cents, median_cents, rate
from analytics.models import CustomerMetrics, MerchantLocationKey, Transaction


def _favorite_merchant(successful: tuple[Transaction, ...]) -> MerchantLocationKey | None:
    if not successful:
        return None
    groups: dict[MerchantLocationKey, list[Transaction]] = defaultdict(list)
    for transaction in successful:
        groups[transaction.merchant_location].append(transaction)
    return min(
        groups,
        key=lambda key: (
            -len(groups[key]),
            -sum(item.amount_cents for item in groups[key]),
            key,
        ),
    )


def _favorite_category(successful: tuple[Transaction, ...]) -> str | None:
    if not successful:
        return None
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in successful:
        groups[transaction.merchant_category].append(transaction)
    return min(
        groups,
        key=lambda key: (
            -len(groups[key]),
            -sum(item.amount_cents for item in groups[key]),
            key,
        ),
    )


def customer_metrics(transactions: Iterable[Transaction]) -> tuple[CustomerMetrics, ...]:
    """Calculate account metrics sorted lexically by account ID.

    Favorites use approved transactions only, then highest count, highest cents,
    and finally the lexical merchant/category key. Mobile is included in online.
    """

    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[transaction.account_id].append(transaction)

    output: list[CustomerMetrics] = []
    for account_id in sorted(groups):
        records = tuple(sorted(groups[account_id], key=lambda item: (item.occurred_at_utc, item.transaction_id)))
        successful = tuple(item for item in records if item.is_successful)
        successful_amounts = tuple(item.amount_cents for item in successful)
        declines = tuple(item for item in records if item.is_declined)
        refunds = tuple(item for item in records if item.is_refund)
        online_count = sum(item.is_online for item in records)

        output.append(
            CustomerMetrics(
                account_id=account_id,
                transaction_count=len(records),
                successful_transaction_count=len(successful),
                total_successful_spend_cents=sum(successful_amounts),
                average_successful_purchase_cents=average_cents(successful_amounts),
                median_successful_purchase_cents=median_cents(successful_amounts),
                largest_successful_purchase_cents=max(successful_amounts, default=None),
                smallest_successful_purchase_cents=min(successful_amounts, default=None),
                first_transaction_timestamp=records[0].occurred_at_utc,
                latest_transaction_timestamp=records[-1].occurred_at_utc,
                unique_merchant_location_count=len({item.merchant_location for item in records}),
                favorite_merchant_location=_favorite_merchant(successful),
                favorite_merchant_category=_favorite_category(successful),
                online_transaction_count=online_count,
                in_person_transaction_count=sum(item.channel == "in_store" for item in records),
                online_share=rate(online_count, len(records)),
                successful_transaction_rate=rate(len(successful), len(records)),
                decline_count=len(declines),
                decline_rate=rate(len(declines), len(records)),
                failed_count=len(declines),
                refund_count=len(refunds),
                refunded_amount_cents=sum(item.amount_cents for item in refunds),
            )
        )
    return tuple(output)
