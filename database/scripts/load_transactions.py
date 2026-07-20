"""Atomically import a validated Milestone 1 CSV into PostgreSQL."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from database.config import (
    DatabaseConfigurationError,
    MissingDatabaseDependencyError,
    require_psycopg,
    resolve_database_url,
)
from database.csv_import import CsvDataset, CsvValidationError, MerchantRecord, read_csv_dataset


MERCHANT_INSERT_SQL = """
    INSERT INTO merchants (
        merchant_id,
        merchant_name,
        merchant_category,
        city,
        province
    )
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (merchant_id, city, province) DO NOTHING
    RETURNING merchant_id
"""

MERCHANT_SELECT_SQL = """
    SELECT merchant_name, merchant_category
    FROM merchants
    WHERE merchant_id = %s AND city = %s AND province = %s
"""

MERCHANT_IDENTITY_SELECT_SQL = """
    SELECT merchant_name, merchant_category
    FROM merchants
    WHERE merchant_id = %s
    LIMIT 1
"""

TRANSACTION_INSERT_SQL = """
    INSERT INTO transactions (
        transaction_id,
        occurred_at_utc,
        account_id,
        merchant_id,
        city,
        province,
        amount_cents,
        currency,
        payment_method,
        channel,
        status
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


class ImportDatabaseError(RuntimeError):
    """Raised when PostgreSQL safely rejects an import."""


@dataclass(frozen=True)
class ImportSummary:
    transaction_count: int
    merchant_locations_in_file: int
    merchant_locations_inserted: int


def _verify_existing_merchant(cursor: Any, merchant: MerchantRecord) -> None:
    cursor.execute(
        MERCHANT_SELECT_SQL,
        (merchant.merchant_id, merchant.city, merchant.province),
    )
    existing = cursor.fetchone()
    if existing is None:
        raise ImportDatabaseError("a merchant row could not be inserted or resolved")
    if tuple(existing) != (merchant.merchant_name, merchant.merchant_category):
        raise ImportDatabaseError(
            "an existing merchant location has a conflicting name or category; import rolled back"
        )


def _verify_merchant_identity(cursor: Any, merchant: MerchantRecord) -> None:
    cursor.execute(MERCHANT_IDENTITY_SELECT_SQL, (merchant.merchant_id,))
    existing = cursor.fetchone()
    if existing is not None and tuple(existing) != (
        merchant.merchant_name,
        merchant.merchant_category,
    ):
        raise ImportDatabaseError(
            "an existing merchant ID has a conflicting name or category; import rolled back"
        )


def import_dataset(connection: Any, dataset: CsvDataset, batch_size: int = 1_000) -> ImportSummary:
    """Import a validated dataset in one transaction.

    Any database error aborts the transaction, including all merchant inserts.
    Transaction primary-key conflicts are errors rather than silent skips.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    inserted_merchants = 0
    try:
        with connection.transaction():
            with connection.cursor() as cursor:
                for merchant in dataset.merchants:
                    _verify_merchant_identity(cursor, merchant)
                    cursor.execute(MERCHANT_INSERT_SQL, merchant.as_database_values())
                    if cursor.fetchone() is not None:
                        inserted_merchants += 1
                    _verify_existing_merchant(cursor, merchant)

                for start in range(0, len(dataset.transactions), batch_size):
                    batch = dataset.transactions[start : start + batch_size]
                    cursor.executemany(
                        TRANSACTION_INSERT_SQL,
                        (transaction.as_database_values() for transaction in batch),
                    )
    except ImportDatabaseError:
        raise
    except Exception as error:
        sqlstate = getattr(error, "sqlstate", None)
        if sqlstate == "23505":
            message = "a duplicate transaction or merchant identity was rejected; import rolled back"
        elif sqlstate == "23503":
            message = "a foreign-key reference was rejected; import rolled back"
        elif sqlstate == "23514":
            message = "a database check constraint was rejected; import rolled back"
        elif sqlstate is not None or error.__class__.__module__.startswith("psycopg"):
            message = "PostgreSQL rejected the import; all rows were rolled back"
        else:
            raise
        raise ImportDatabaseError(message) from error

    return ImportSummary(
        transaction_count=len(dataset.transactions),
        merchant_locations_in_file=len(dataset.merchants),
        merchant_locations_inserted=inserted_merchants,
    )


def _positive_batch_size(value: str) -> int:
    try:
        batch_size = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("batch size must be an integer") from error
    if batch_size < 1:
        raise argparse.ArgumentTypeError("batch size must be at least 1")
    return batch_size


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate and atomically import a synthetic transaction CSV."
    )
    parser.add_argument("--input", type=Path, required=True, help="Milestone 1 CSV file")
    parser.add_argument(
        "--database-url",
        help="PostgreSQL URL; defaults to the DATABASE_URL environment variable",
    )
    parser.add_argument(
        "--batch-size",
        type=_positive_batch_size,
        default=1_000,
        help="transactions sent per database batch (default: 1000)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        database_url = resolve_database_url(args.database_url)
        dataset = read_csv_dataset(args.input)
        psycopg = require_psycopg()
        with psycopg.connect(database_url) as connection:
            summary = import_dataset(connection, dataset, args.batch_size)
    except (
        CsvValidationError,
        DatabaseConfigurationError,
        MissingDatabaseDependencyError,
        ImportDatabaseError,
    ) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        if getattr(error, "sqlstate", None) is not None or error.__class__.__module__.startswith(
            "psycopg"
        ):
            print(
                "Import failed: unable to connect to PostgreSQL. "
                "Check DATABASE_URL and confirm the server is running.",
                file=sys.stderr,
            )
            return 1
        raise

    print(
        f"Imported {summary.transaction_count:,} transactions from {args.input}. "
        f"Merchant locations: {summary.merchant_locations_in_file:,} in file, "
        f"{summary.merchant_locations_inserted:,} newly inserted."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
