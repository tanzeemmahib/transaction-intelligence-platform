"""Offline transaction repository backed by a Milestone 1 CSV file."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from analytics.models import MerchantLocationKey, Transaction
from database.csv_import import read_csv_dataset


@dataclass(frozen=True)
class CsvTransactionRepository:
    input_path: Path

    @property
    def source_type(self) -> str:
        return "csv"

    @property
    def source_identifier(self) -> str:
        return str(self.input_path.resolve())

    def load_transactions(self) -> tuple[Transaction, ...]:
        dataset = read_csv_dataset(self.input_path)
        merchants = {merchant.key: merchant for merchant in dataset.merchants}
        transactions: list[Transaction] = []
        for record in dataset.transactions:
            merchant = merchants[(record.merchant_id, record.city, record.province)]
            transactions.append(
                Transaction(
                    transaction_id=record.transaction_id,
                    occurred_at_utc=record.occurred_at_utc,
                    account_id=record.account_id,
                    merchant_location=MerchantLocationKey(
                        record.merchant_id,
                        record.city,
                        record.province,
                    ),
                    merchant_name=merchant.merchant_name,
                    merchant_category=merchant.merchant_category,
                    amount_cents=record.amount_cents,
                    currency=record.currency,
                    payment_method=record.payment_method,
                    channel=record.channel,
                    status=record.status,
                )
            )
        return tuple(sorted(transactions, key=lambda item: (item.occurred_at_utc, item.transaction_id)))
