"""CSV and PostgreSQL repository boundary tests without a live server."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from analytics.csv_repository import CsvTransactionRepository
from analytics.database_repository import AnalyticsRepositoryError, PostgresTransactionRepository
from backend.app.transaction_generator import write_transactions_csv


class FakeCursor:
    def __init__(self, rows=None, error: Exception | None = None):
        self.rows = rows or []
        self.error = error
        self.query = None
        self.parameters = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, parameters):
        self.query = query
        self.parameters = parameters
        if self.error:
            raise self.error

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def cursor(self):
        return self.fake_cursor


def database_row():
    return (
        "TXN-DB-1",
        datetime(2025, 1, 1, tzinfo=UTC),
        "ACC-DB",
        "MER-0001",
        "Maple Basket Market",
        "groceries",
        1_234,
        "CAD",
        "credit_card",
        "online",
        "Vancouver",
        "BC",
        "approved",
    )


def test_csv_repository_reuses_validation_and_sorts_records(tmp_path) -> None:
    path = write_transactions_csv(tmp_path / "sample.csv", count=10, seed=42)
    repository = CsvTransactionRepository(path)
    records = repository.load_transactions()
    assert len(records) == 10
    assert list(records) == sorted(records, key=lambda item: (item.occurred_at_utc, item.transaction_id))
    assert repository.source_type == "csv"


def test_database_repository_maps_normalized_join_row() -> None:
    cursor = FakeCursor([database_row()])
    repository = PostgresTransactionRepository("postgresql://localhost/test")
    records = repository.load_from_connection(FakeConnection(cursor))
    assert len(records) == 1
    assert records[0].merchant_location.label == "MER-0001|Vancouver|BC"
    assert records[0].amount_cents == 1_234


def test_database_repository_uses_parameterized_date_filters() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    end = datetime(2025, 2, 1, tzinfo=UTC)
    cursor = FakeCursor([])
    repository = PostgresTransactionRepository(
        "postgresql://localhost/test", start_utc=start, end_utc=end
    )
    repository.load_from_connection(FakeConnection(cursor))
    assert "%s" in cursor.query
    assert cursor.parameters == (start, end)
    assert str(start) not in cursor.query


def test_database_repository_sanitizes_query_errors() -> None:
    secret = "SUPER_SECRET_PASSWORD"
    repository = PostgresTransactionRepository(
        f"postgresql://EXAMPLE_USER:{secret}@localhost/test"
    )
    with pytest.raises(AnalyticsRepositoryError) as error_info:
        repository.load_from_connection(FakeConnection(FakeCursor(error=RuntimeError(secret))))
    assert secret not in str(error_info.value)
    assert "credentials were logged" in str(error_info.value)


def test_database_source_identifier_masks_credentials() -> None:
    repository = PostgresTransactionRepository(
        "postgresql://EXAMPLE_USER:EXAMPLE_PASSWORD@localhost:5432/test_database"
    )
    assert repository.source_identifier == "postgresql://***@localhost:5432/test_database"
