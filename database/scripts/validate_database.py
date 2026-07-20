"""Validate PostgreSQL invariants and summarize an imported dataset."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from database.config import (
    DatabaseConfigurationError,
    MissingDatabaseDependencyError,
    require_psycopg,
    resolve_database_url,
)


@dataclass(frozen=True)
class ValidationReport:
    transaction_count: int
    unique_transaction_count: int
    non_positive_amount_count: int
    invalid_currency_count: int
    invalid_status_count: int
    invalid_payment_method_count: int
    invalid_channel_count: int
    missing_merchant_reference_count: int
    orphan_transaction_count: int
    total_amount_cents: int
    minimum_timestamp: datetime | None
    maximum_timestamp: datetime | None
    merchant_count: int
    transactions_by_status: Mapping[str, int]


SUMMARY_SQL = """
    SELECT
        COUNT(*)::BIGINT,
        COUNT(DISTINCT transaction_id)::BIGINT,
        COUNT(*) FILTER (WHERE amount_cents <= 0)::BIGINT,
        COUNT(*) FILTER (WHERE currency NOT IN ('CAD'))::BIGINT,
        COUNT(*) FILTER (WHERE status NOT IN ('approved', 'declined', 'pending', 'reversed'))::BIGINT,
        COUNT(*) FILTER (
            WHERE payment_method NOT IN ('bank_transfer', 'credit_card', 'debit_card', 'digital_wallet')
        )::BIGINT,
        COUNT(*) FILTER (WHERE channel NOT IN ('in_store', 'mobile', 'online'))::BIGINT,
        COUNT(*) FILTER (
            WHERE merchant_id IS NULL OR city IS NULL OR province IS NULL
        )::BIGINT,
        COALESCE(SUM(amount_cents), 0),
        MIN(occurred_at_utc),
        MAX(occurred_at_utc)
    FROM transactions
"""

ORPHAN_SQL = """
    SELECT COUNT(*)::BIGINT
    FROM transactions AS t
    LEFT JOIN merchants AS m
      ON m.merchant_id = t.merchant_id
     AND m.city = t.city
     AND m.province = t.province
    WHERE m.merchant_id IS NULL
"""


def fetch_validation_report(connection: Any) -> ValidationReport:
    """Run read-only validation queries and return their results."""

    with connection.cursor() as cursor:
        cursor.execute(SUMMARY_SQL)
        summary = cursor.fetchone()
        if summary is None:
            raise RuntimeError("database validation query returned no result")

        cursor.execute(ORPHAN_SQL)
        orphan_result = cursor.fetchone()
        cursor.execute("SELECT COUNT(*)::BIGINT FROM merchants")
        merchant_result = cursor.fetchone()
        cursor.execute(
            "SELECT status, COUNT(*)::BIGINT FROM transactions GROUP BY status ORDER BY status"
        )
        status_counts = {str(status): int(count) for status, count in cursor.fetchall()}

    if orphan_result is None or merchant_result is None:
        raise RuntimeError("database validation query returned incomplete results")

    return ValidationReport(
        transaction_count=int(summary[0]),
        unique_transaction_count=int(summary[1]),
        non_positive_amount_count=int(summary[2]),
        invalid_currency_count=int(summary[3]),
        invalid_status_count=int(summary[4]),
        invalid_payment_method_count=int(summary[5]),
        invalid_channel_count=int(summary[6]),
        missing_merchant_reference_count=int(summary[7]),
        total_amount_cents=int(summary[8]),
        minimum_timestamp=summary[9],
        maximum_timestamp=summary[10],
        orphan_transaction_count=int(orphan_result[0]),
        merchant_count=int(merchant_result[0]),
        transactions_by_status=status_counts,
    )


def find_invariant_failures(report: ValidationReport, expected_count: int) -> tuple[str, ...]:
    """Return human-readable invariant failures; an empty tuple means success."""

    failures: list[str] = []
    if report.transaction_count != expected_count:
        failures.append(
            f"expected {expected_count:,} transactions but found {report.transaction_count:,}"
        )
    if report.unique_transaction_count != report.transaction_count:
        failures.append("transaction IDs are not unique")

    zero_expected = {
        "non-positive amounts": report.non_positive_amount_count,
        "invalid currencies": report.invalid_currency_count,
        "invalid statuses": report.invalid_status_count,
        "invalid payment methods": report.invalid_payment_method_count,
        "invalid channels": report.invalid_channel_count,
        "missing merchant references": report.missing_merchant_reference_count,
        "orphan transactions": report.orphan_transaction_count,
    }
    for label, count in zero_expected.items():
        if count != 0:
            failures.append(f"found {count:,} {label}")

    grouped_count = sum(report.transactions_by_status.values())
    if grouped_count != report.transaction_count:
        failures.append("status groups do not add up to the transaction count")
    if report.transaction_count > 0 and report.merchant_count == 0:
        failures.append("transactions exist but no merchants were found")
    if report.transaction_count > 0 and report.total_amount_cents <= 0:
        failures.append("total amount must be positive when transactions exist")
    if report.transaction_count > 0 and (
        report.minimum_timestamp is None or report.maximum_timestamp is None
    ):
        failures.append("timestamp bounds are missing")

    return tuple(failures)


def _expected_count(value: str) -> int:
    try:
        count = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected count must be an integer") from error
    if count < 0:
        raise argparse.ArgumentTypeError("expected count must not be negative")
    return count


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate transaction and merchant invariants in PostgreSQL."
    )
    parser.add_argument(
        "--database-url",
        help="PostgreSQL URL; defaults to the DATABASE_URL environment variable",
    )
    parser.add_argument(
        "--expected-count",
        type=_expected_count,
        required=True,
        help="expected number of transaction rows",
    )
    return parser


def _print_report(report: ValidationReport) -> None:
    print(f"Transactions: {report.transaction_count:,}")
    print(f"Unique transaction IDs: {report.unique_transaction_count:,}")
    print(f"Merchant locations: {report.merchant_count:,}")
    print(f"Total amount (cents): {report.total_amount_cents:,}")
    print(f"Minimum timestamp: {report.minimum_timestamp}")
    print(f"Maximum timestamp: {report.maximum_timestamp}")
    print("Transactions by status:")
    for status, count in report.transactions_by_status.items():
        print(f"  {status}: {count:,}")


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        database_url = resolve_database_url(args.database_url)
        psycopg = require_psycopg()
        with psycopg.connect(database_url) as connection:
            report = fetch_validation_report(connection)
    except (DatabaseConfigurationError, MissingDatabaseDependencyError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        if getattr(error, "sqlstate", None) is not None or error.__class__.__module__.startswith(
            "psycopg"
        ):
            print(
                "Validation failed: unable to query PostgreSQL. "
                "Check DATABASE_URL, migrations, and server availability.",
                file=sys.stderr,
            )
            return 1
        raise

    _print_report(report)
    failures = find_invariant_failures(report, args.expected_count)
    if failures:
        print("Database validation FAILED:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    print("Database validation PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
