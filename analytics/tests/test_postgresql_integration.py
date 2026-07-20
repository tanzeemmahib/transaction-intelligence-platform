"""Optional isolated PostgreSQL parity tests for analytics repositories."""

from __future__ import annotations

import os
import uuid

import pytest

from analytics.anomalies import detect_anomalies
from analytics.config import AnalyticsConfig
from analytics.csv_repository import CsvTransactionRepository
from analytics.database_repository import PostgresTransactionRepository
from backend.app.transaction_generator import write_transactions_csv
from database.csv_import import read_csv_dataset
from database.scripts.apply_migrations import apply_migrations, discover_migrations
from database.scripts.load_transactions import import_dataset


pytestmark = pytest.mark.integration


@pytest.fixture()
def isolated_analytics_database():
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not set; analytics PostgreSQL parity was not run")

    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict

    database_name = conninfo_to_dict(database_url).get("dbname", "")
    if "test" not in database_name.lower():
        pytest.fail("TEST_DATABASE_URL database name must contain 'test'")

    schema_name = f"tip_analytics_test_{uuid.uuid4().hex}"
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema_name)))
        connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema_name)))
        apply_migrations(connection, discover_migrations())
        try:
            yield connection
        finally:
            connection.execute("SET search_path TO public")
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema_name))
            )


def test_csv_database_metric_and_anomaly_parity(tmp_path, isolated_analytics_database) -> None:
    csv_path = write_transactions_csv(tmp_path / "parity.csv", count=30, seed=42)
    import_dataset(isolated_analytics_database, read_csv_dataset(csv_path))

    csv_transactions = CsvTransactionRepository(csv_path).load_transactions()
    database_transactions = PostgresTransactionRepository().load_from_connection(
        isolated_analytics_database
    )
    assert database_transactions == csv_transactions

    config = AnalyticsConfig(large_transaction_threshold_cents=1_000)
    assert detect_anomalies(database_transactions, config) == detect_anomalies(
        csv_transactions, config
    )
