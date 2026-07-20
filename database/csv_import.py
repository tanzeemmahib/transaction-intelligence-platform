"""Validate and model Milestone 1 transaction CSV files before import."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from backend.app.transaction_generator import (
    CITIES,
    CSV_HEADERS,
    CURRENCY,
    MERCHANTS,
    PAYMENT_METHODS,
    PAYMENT_METHODS_BY_CHANNEL,
    STATUSES,
)


MAX_BIGINT = 9_223_372_036_854_775_807
SUPPORTED_CATEGORIES = frozenset(merchant.category for merchant in MERCHANTS)
SUPPORTED_PROVINCES = frozenset(province for _, province in CITIES)
SUPPORTED_LOCATIONS = frozenset(CITIES)
_INTEGER_PATTERN = re.compile(r"[0-9]+")


class CsvValidationError(ValueError):
    """Raised when a CSV file cannot be imported safely."""


@dataclass(frozen=True)
class MerchantRecord:
    """One fictional merchant at one Canadian city/province location."""

    merchant_id: str
    merchant_name: str
    merchant_category: str
    city: str
    province: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.merchant_id, self.city, self.province)

    def as_database_values(self) -> tuple[str, str, str, str, str]:
        return (
            self.merchant_id,
            self.merchant_name,
            self.merchant_category,
            self.city,
            self.province,
        )


@dataclass(frozen=True)
class TransactionRecord:
    """A validated transaction ready to be sent to PostgreSQL."""

    transaction_id: str
    occurred_at_utc: datetime
    account_id: str
    merchant_id: str
    city: str
    province: str
    amount_cents: int
    currency: str
    payment_method: str
    channel: str
    status: str

    def as_database_values(self) -> tuple[object, ...]:
        return (
            self.transaction_id,
            self.occurred_at_utc,
            self.account_id,
            self.merchant_id,
            self.city,
            self.province,
            self.amount_cents,
            self.currency,
            self.payment_method,
            self.channel,
            self.status,
        )


@dataclass(frozen=True)
class CsvDataset:
    """All validated records from one CSV import request."""

    transactions: tuple[TransactionRecord, ...]
    merchants: tuple[MerchantRecord, ...]


def validate_headers(fieldnames: list[str] | None) -> None:
    """Require exactly the Milestone 1 fields, in any order."""

    if not fieldnames:
        raise CsvValidationError("CSV is empty or does not contain a header row")

    duplicates = sorted({name for name in fieldnames if fieldnames.count(name) > 1})
    missing = sorted(set(CSV_HEADERS) - set(fieldnames))
    unexpected = sorted(set(fieldnames) - set(CSV_HEADERS))

    problems: list[str] = []
    if duplicates:
        problems.append(f"duplicate headers: {', '.join(duplicates)}")
    if missing:
        problems.append(f"missing headers: {', '.join(missing)}")
    if unexpected:
        problems.append(f"unexpected headers: {', '.join(unexpected)}")
    if problems:
        raise CsvValidationError("invalid CSV header; " + "; ".join(problems))


def _required_text(row: dict[str, str | None], field: str, row_number: int) -> str:
    value = row.get(field)
    if value is None or not value.strip():
        raise CsvValidationError(f"row {row_number}: {field} must not be blank")
    if "\x00" in value:
        raise CsvValidationError(f"row {row_number}: {field} contains a forbidden null byte")
    return value.strip()


def _supported_value(
    value: str,
    field: str,
    supported_values: frozenset[str] | tuple[str, ...],
    row_number: int,
) -> str:
    if value not in supported_values:
        allowed = ", ".join(sorted(supported_values))
        raise CsvValidationError(
            f"row {row_number}: unsupported {field} {value!r}; expected one of: {allowed}"
        )
    return value


def _parse_amount_cents(value: str, row_number: int) -> int:
    if _INTEGER_PATTERN.fullmatch(value) is None:
        raise CsvValidationError(
            f"row {row_number}: amount_cents must be a whole number of cents"
        )
    amount_cents = int(value)
    if amount_cents <= 0:
        raise CsvValidationError(f"row {row_number}: amount_cents must be greater than zero")
    if amount_cents > MAX_BIGINT:
        raise CsvValidationError(
            f"row {row_number}: amount_cents exceeds PostgreSQL BIGINT capacity"
        )
    return amount_cents


def _parse_utc_timestamp(value: str, row_number: int) -> datetime:
    if not value.endswith("Z"):
        raise CsvValidationError(
            f"row {row_number}: occurred_at_utc must be an ISO-8601 UTC timestamp ending in Z"
        )
    try:
        timestamp = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as error:
        raise CsvValidationError(
            f"row {row_number}: occurred_at_utc is not a valid ISO-8601 timestamp"
        ) from error
    if timestamp.utcoffset() != UTC.utcoffset(timestamp):
        raise CsvValidationError(f"row {row_number}: occurred_at_utc must use UTC")
    return timestamp


def parse_row(row: dict[str, str | None], row_number: int) -> tuple[TransactionRecord, MerchantRecord]:
    """Validate one CSV row and return normalized transaction/merchant models."""

    if None in row:
        raise CsvValidationError(f"row {row_number}: row contains more values than the CSV header")

    transaction_id = _required_text(row, "transaction_id", row_number)
    occurred_at = _parse_utc_timestamp(
        _required_text(row, "occurred_at_utc", row_number), row_number
    )
    account_id = _required_text(row, "account_id", row_number)
    merchant_id = _required_text(row, "merchant_id", row_number)
    merchant_name = _required_text(row, "merchant_name", row_number)
    category = _supported_value(
        _required_text(row, "category", row_number),
        "category",
        SUPPORTED_CATEGORIES,
        row_number,
    )
    amount_cents = _parse_amount_cents(
        _required_text(row, "amount_cents", row_number), row_number
    )
    currency = _supported_value(
        _required_text(row, "currency", row_number),
        "currency",
        frozenset({CURRENCY}),
        row_number,
    )
    payment_method = _supported_value(
        _required_text(row, "payment_method", row_number),
        "payment_method",
        PAYMENT_METHODS,
        row_number,
    )
    channel = _supported_value(
        _required_text(row, "channel", row_number),
        "channel",
        tuple(PAYMENT_METHODS_BY_CHANNEL),
        row_number,
    )
    if payment_method not in PAYMENT_METHODS_BY_CHANNEL[channel]:
        raise CsvValidationError(
            f"row {row_number}: payment_method {payment_method!r} is not valid for channel {channel!r}"
        )
    city = _required_text(row, "city", row_number)
    province = _supported_value(
        _required_text(row, "province", row_number),
        "province",
        SUPPORTED_PROVINCES,
        row_number,
    )
    if (city, province) not in SUPPORTED_LOCATIONS:
        raise CsvValidationError(
            f"row {row_number}: city {city!r} does not match supported province {province!r}"
        )
    status = _supported_value(
        _required_text(row, "status", row_number),
        "status",
        STATUSES,
        row_number,
    )

    merchant = MerchantRecord(merchant_id, merchant_name, category, city, province)
    transaction = TransactionRecord(
        transaction_id,
        occurred_at,
        account_id,
        merchant_id,
        city,
        province,
        amount_cents,
        currency,
        payment_method,
        channel,
        status,
    )
    return transaction, merchant


def read_csv_dataset(input_path: str | Path) -> CsvDataset:
    """Read and fully validate a CSV before any database connection is opened."""

    path = Path(input_path)
    if not path.is_file():
        raise CsvValidationError(f"input CSV does not exist or is not a file: {path}")

    transactions: list[TransactionRecord] = []
    merchants_by_key: dict[tuple[str, str, str], MerchantRecord] = {}
    merchant_identity_by_id: dict[str, tuple[str, str]] = {}
    transaction_rows_by_id: dict[str, int] = {}

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            validate_headers(reader.fieldnames)

            for row in reader:
                row_number = reader.line_num
                transaction, merchant = parse_row(row, row_number)

                previous_row = transaction_rows_by_id.get(transaction.transaction_id)
                if previous_row is not None:
                    raise CsvValidationError(
                        f"row {row_number}: duplicate transaction_id {transaction.transaction_id!r}; "
                        f"first seen on row {previous_row}"
                    )
                transaction_rows_by_id[transaction.transaction_id] = row_number

                prior_identity = merchant_identity_by_id.get(merchant.merchant_id)
                current_identity = (merchant.merchant_name, merchant.merchant_category)
                if prior_identity is not None and prior_identity != current_identity:
                    raise CsvValidationError(
                        f"row {row_number}: merchant_id {merchant.merchant_id!r} has conflicting "
                        "name or category values"
                    )
                merchant_identity_by_id[merchant.merchant_id] = current_identity

                existing_merchant = merchants_by_key.get(merchant.key)
                if existing_merchant is not None and existing_merchant != merchant:
                    raise CsvValidationError(
                        f"row {row_number}: merchant location {merchant.key!r} has conflicting values"
                    )
                merchants_by_key[merchant.key] = merchant
                transactions.append(transaction)
    except UnicodeDecodeError as error:
        raise CsvValidationError("input CSV must use UTF-8 encoding") from error
    except csv.Error as error:
        raise CsvValidationError(f"CSV parsing failed near line {error}") from error

    if not transactions:
        raise CsvValidationError("CSV contains a header but no transaction rows")

    return CsvDataset(tuple(transactions), tuple(merchants_by_key.values()))
