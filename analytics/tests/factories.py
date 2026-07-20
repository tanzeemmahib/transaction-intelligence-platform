"""Small explicit synthetic fixtures used by analytics tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from analytics.models import MerchantLocationKey, Transaction


PROVINCE_BY_CITY = {
    "Vancouver": "BC",
    "Victoria": "BC",
    "Calgary": "AB",
    "Toronto": "ON",
    "Halifax": "NS",
    "Montreal": "QC",
}


def make_transaction(
    index: int,
    *,
    amount_cents: int = 1_000,
    status: str = "approved",
    account_id: str = "ACC-TEST",
    merchant_id: str = "MER-0001",
    merchant_name: str = "Maple Basket Market",
    category: str = "groceries",
    city: str = "Vancouver",
    province: str | None = None,
    occurred_at_utc: datetime | None = None,
    payment_method: str = "credit_card",
    channel: str = "online",
) -> Transaction:
    timestamp = occurred_at_utc or datetime(2025, 1, 1, tzinfo=UTC) + timedelta(minutes=index)
    return Transaction(
        transaction_id=f"TXN-TEST-{index:04d}",
        occurred_at_utc=timestamp,
        account_id=account_id,
        merchant_location=MerchantLocationKey(
            merchant_id,
            city,
            province or PROVINCE_BY_CITY[city],
        ),
        merchant_name=merchant_name,
        merchant_category=category,
        amount_cents=amount_cents,
        currency="CAD",
        payment_method=payment_method,
        channel=channel,
        status=status,
    )
