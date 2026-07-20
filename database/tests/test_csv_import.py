"""Offline tests for CSV validation and normalization."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from backend.app.transaction_generator import CSV_HEADERS, generate_transactions
from database.csv_import import (
    MAX_BIGINT,
    CsvValidationError,
    parse_row,
    read_csv_dataset,
    validate_headers,
)


def valid_row(seed: int = 42) -> dict[str, str]:
    generated = next(generate_transactions(count=1, seed=seed))
    return {field: str(generated[field]) for field in CSV_HEADERS}


def write_rows(path: Path, rows: list[dict[str, str]], headers=CSV_HEADERS) -> Path:
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_valid_csv_is_normalized(tmp_path) -> None:
    rows = [valid_row(seed) for seed in (1, 2, 3)]
    for index, row in enumerate(rows, start=1):
        row["transaction_id"] = f"TXN-TEST-{index}"
    dataset = read_csv_dataset(write_rows(tmp_path / "valid.csv", rows))

    assert len(dataset.transactions) == 3
    assert len(dataset.merchants) >= 1
    assert dataset.transactions[0].amount_cents == int(rows[0]["amount_cents"])
    assert dataset.transactions[0].occurred_at_utc.utcoffset().total_seconds() == 0


def test_headers_may_be_in_a_different_order(tmp_path) -> None:
    headers = tuple(reversed(CSV_HEADERS))
    dataset = read_csv_dataset(write_rows(tmp_path / "reordered.csv", [valid_row()], headers))
    assert len(dataset.transactions) == 1


@pytest.mark.parametrize(
    ("headers", "message"),
    [
        (None, "empty"),
        (list(CSV_HEADERS[:-1]), "missing headers"),
        (list(CSV_HEADERS) + ["email"], "unexpected headers"),
        (list(CSV_HEADERS) + ["status"], "duplicate headers"),
    ],
)
def test_invalid_headers_are_rejected(headers, message: str) -> None:
    with pytest.raises(CsvValidationError, match=message):
        validate_headers(headers)


@pytest.mark.parametrize(
    ("field", "invalid_value", "message"),
    [
        ("amount_cents", "12.34", "whole number"),
        ("amount_cents", "0", "greater than zero"),
        ("amount_cents", "-1", "whole number"),
        ("amount_cents", str(MAX_BIGINT + 1), "BIGINT"),
        ("occurred_at_utc", "2025-01-01T00:00:00", "ending in Z"),
        ("occurred_at_utc", "not-a-timeZ", "not a valid"),
        ("currency", "USD", "unsupported currency"),
        ("status", "failed", "unsupported status"),
        ("payment_method", "cash", "unsupported payment_method"),
        ("channel", "telephone", "unsupported channel"),
        ("category", "travel", "unsupported category"),
        ("province", "XX", "unsupported province"),
        ("account_id", "   ", "must not be blank"),
    ],
)
def test_malformed_row_values_are_rejected(field: str, invalid_value: str, message: str) -> None:
    row = valid_row()
    row[field] = invalid_value
    with pytest.raises(CsvValidationError, match=message):
        parse_row(row, row_number=2)


def test_payment_method_must_match_channel() -> None:
    row = valid_row()
    row["payment_method"] = "bank_transfer"
    row["channel"] = "in_store"
    with pytest.raises(CsvValidationError, match="not valid for channel"):
        parse_row(row, row_number=2)


def test_extra_values_and_null_bytes_are_rejected() -> None:
    extra_value_row = valid_row()
    extra_value_row[None] = "unexpected"  # type: ignore[index]
    with pytest.raises(CsvValidationError, match="more values"):
        parse_row(extra_value_row, row_number=2)  # type: ignore[arg-type]

    null_byte_row = valid_row()
    null_byte_row["account_id"] = "ACC\x00BROKEN"
    with pytest.raises(CsvValidationError, match="null byte"):
        parse_row(null_byte_row, row_number=2)


def test_city_must_match_province() -> None:
    row = valid_row()
    row["city"] = "Toronto"
    row["province"] = "BC"
    with pytest.raises(CsvValidationError, match="does not match"):
        parse_row(row, row_number=2)


def test_duplicate_transaction_ids_are_rejected(tmp_path) -> None:
    row = valid_row()
    with pytest.raises(CsvValidationError, match="duplicate transaction_id"):
        read_csv_dataset(write_rows(tmp_path / "duplicates.csv", [row, row.copy()]))


def test_conflicting_merchant_identity_is_rejected(tmp_path) -> None:
    first = valid_row()
    second = first.copy()
    second["transaction_id"] = "TXN-DIFFERENT"
    second["city"] = "Toronto" if first["city"] != "Toronto" else "Vancouver"
    second["province"] = "ON" if second["city"] == "Toronto" else "BC"
    second["merchant_name"] = "Conflicting Fictional Merchant"

    with pytest.raises(CsvValidationError, match="conflicting name or category"):
        read_csv_dataset(write_rows(tmp_path / "conflict.csv", [first, second]))


def test_missing_file_and_header_only_file_are_rejected(tmp_path) -> None:
    with pytest.raises(CsvValidationError, match="does not exist"):
        read_csv_dataset(tmp_path / "missing.csv")

    header_only = write_rows(tmp_path / "header_only.csv", [])
    with pytest.raises(CsvValidationError, match="no transaction rows"):
        read_csv_dataset(header_only)
