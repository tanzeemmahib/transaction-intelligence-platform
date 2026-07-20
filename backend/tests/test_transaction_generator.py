"""Tests for the synthetic transaction generator."""

from __future__ import annotations

import csv
from datetime import UTC, datetime

import pytest

from backend.app.transaction_generator import (
    CHANNELS,
    CITIES,
    CSV_HEADERS,
    CURRENCY,
    MAX_COUNT,
    MERCHANTS,
    PAYMENT_METHODS,
    PAYMENT_METHODS_BY_CHANNEL,
    STATUSES,
    generate_transactions,
    validate_count,
    write_transactions_csv,
)


def test_requested_number_of_transactions_is_generated() -> None:
    assert len(list(generate_transactions(count=137, seed=42))) == 137


def test_transaction_ids_are_unique() -> None:
    transactions = list(generate_transactions(count=2_000, seed=42))
    transaction_ids = [row["transaction_id"] for row in transactions]
    assert len(transaction_ids) == len(set(transaction_ids))


def test_same_seed_produces_identical_output(tmp_path) -> None:
    first_path = write_transactions_csv(tmp_path / "first.csv", count=250, seed=17)
    second_path = write_transactions_csv(tmp_path / "second.csv", count=250, seed=17)
    assert first_path.read_bytes() == second_path.read_bytes()


def test_different_seeds_produce_different_output() -> None:
    first = list(generate_transactions(count=25, seed=1))
    second = list(generate_transactions(count=25, seed=2))
    assert first != second


def test_amounts_are_positive_integer_cents() -> None:
    transactions = generate_transactions(count=500, seed=7)
    assert all(
        isinstance(row["amount_cents"], int) and row["amount_cents"] > 0
        for row in transactions
    )


def test_timestamps_are_valid_utc_iso_8601() -> None:
    for row in generate_transactions(count=500, seed=8):
        timestamp = row["occurred_at_utc"]
        assert isinstance(timestamp, str)
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        assert timestamp.endswith("Z")
        assert parsed.tzinfo == UTC


def test_currencies_and_enum_like_values_are_valid() -> None:
    valid_locations = set(CITIES)
    for row in generate_transactions(count=1_000, seed=9):
        assert row["currency"] == CURRENCY
        assert row["status"] in STATUSES
        assert row["channel"] in CHANNELS
        assert row["payment_method"] in PAYMENT_METHODS
        assert row["payment_method"] in PAYMENT_METHODS_BY_CHANNEL[row["channel"]]
        assert (row["city"], row["province"]) in valid_locations


def test_merchant_fields_remain_internally_consistent() -> None:
    merchants_by_id = {merchant.merchant_id: merchant for merchant in MERCHANTS}
    for row in generate_transactions(count=1_000, seed=10):
        merchant = merchants_by_id[row["merchant_id"]]
        assert row["merchant_name"] == merchant.name
        assert row["category"] == merchant.category
        assert row["channel"] in merchant.channels
        assert merchant.minimum_amount_cents <= row["amount_cents"] <= merchant.maximum_amount_cents


def test_csv_headers_match_documented_schema(tmp_path) -> None:
    output_path = write_transactions_csv(tmp_path / "headers.csv", count=1, seed=3)
    with output_path.open(encoding="utf-8", newline="") as csv_file:
        reader = csv.reader(csv_file)
        assert tuple(next(reader)) == CSV_HEADERS


@pytest.mark.parametrize("invalid_count", [0, -1, MAX_COUNT + 1])
def test_invalid_counts_are_rejected(invalid_count: int) -> None:
    with pytest.raises(ValueError):
        validate_count(invalid_count)


@pytest.mark.parametrize("invalid_count", [1.5, "10", True, None])
def test_non_integer_counts_are_rejected(invalid_count) -> None:
    with pytest.raises(TypeError):
        validate_count(invalid_count)


def test_nested_output_directories_are_created(tmp_path) -> None:
    output_path = tmp_path / "several" / "nested" / "folders" / "transactions.csv"
    returned_path = write_transactions_csv(output_path, count=5, seed=4)
    assert returned_path == output_path
    assert output_path.is_file()


def test_schema_contains_no_obvious_personal_financial_fields() -> None:
    forbidden_fields = {
        "name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "address",
        "card_number",
        "bank_account_number",
        "password",
        "sin",
    }
    assert forbidden_fields.isdisjoint(CSV_HEADERS)
    assert CSV_HEADERS == (
        "transaction_id",
        "occurred_at_utc",
        "account_id",
        "merchant_id",
        "merchant_name",
        "category",
        "amount_cents",
        "currency",
        "payment_method",
        "channel",
        "city",
        "province",
        "status",
    )


def test_moderately_large_generation_run_completes(tmp_path) -> None:
    output_path = write_transactions_csv(tmp_path / "large.csv", count=10_000, seed=99)
    with output_path.open(encoding="utf-8", newline="") as csv_file:
        assert sum(1 for _ in csv.DictReader(csv_file)) == 10_000
