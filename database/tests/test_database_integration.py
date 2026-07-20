"""Optional live PostgreSQL tests using a unique schema in a test database."""

from __future__ import annotations

import os
import uuid
from dataclasses import replace
from datetime import datetime

import pytest

from backend.app.transaction_generator import generate_transactions
from database.csv_import import CsvDataset, MerchantRecord, TransactionRecord
from database.scripts.apply_migrations import apply_migrations, discover_migrations
from database.scripts.load_transactions import ImportDatabaseError, import_dataset
from database.scripts.validate_database import fetch_validation_report, find_invariant_failures


pytestmark = pytest.mark.integration


@pytest.fixture()
def isolated_database():
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not set; live PostgreSQL tests were not run")

    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict

    database_name = conninfo_to_dict(database_url).get("dbname", "")
    if "test" not in database_name.lower():
        pytest.fail("TEST_DATABASE_URL database name must contain 'test'")

    schema_name = f"tip_test_{uuid.uuid4().hex}"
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


def generated_dataset(count: int = 25, seed: int = 42) -> CsvDataset:
    merchant_records: dict[tuple[str, str, str], MerchantRecord] = {}
    transaction_records: list[TransactionRecord] = []
    for row in generate_transactions(count=count, seed=seed):
        merchant = MerchantRecord(
            str(row["merchant_id"]),
            str(row["merchant_name"]),
            str(row["category"]),
            str(row["city"]),
            str(row["province"]),
        )
        merchant_records[merchant.key] = merchant
        transaction_records.append(
            TransactionRecord(
                str(row["transaction_id"]),
                datetime.fromisoformat(str(row["occurred_at_utc"]).replace("Z", "+00:00")),
                str(row["account_id"]),
                merchant.merchant_id,
                merchant.city,
                merchant.province,
                int(row["amount_cents"]),
                str(row["currency"]),
                str(row["payment_method"]),
                str(row["channel"]),
                str(row["status"]),
            )
        )
    return CsvDataset(tuple(transaction_records), tuple(merchant_records.values()))


def test_migrations_import_validation_and_duplicate_rejection(isolated_database) -> None:
    dataset = generated_dataset()
    summary = import_dataset(isolated_database, dataset)
    assert summary.transaction_count == 25

    report = fetch_validation_report(isolated_database)
    assert find_invariant_failures(report, expected_count=25) == ()

    with pytest.raises(ImportDatabaseError, match="duplicate"):
        import_dataset(isolated_database, dataset)
    assert fetch_validation_report(isolated_database).transaction_count == 25


def test_foreign_key_and_amount_constraints_are_enforced(isolated_database) -> None:
    psycopg = pytest.importorskip("psycopg")
    values = (
        "TXN-CONSTRAINT-TEST",
        "2025-01-01T00:00:00+00:00",
        "ACC-TEST",
        "MER-MISSING",
        "Vancouver",
        "BC",
        100,
        "CAD",
        "credit_card",
        "online",
        "approved",
    )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with isolated_database.transaction():
            isolated_database.execute(
                """
                INSERT INTO transactions (
                    transaction_id, occurred_at_utc, account_id, merchant_id, city, province,
                    amount_cents, currency, payment_method, channel, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                values,
            )

    with isolated_database.transaction():
        isolated_database.execute(
            """
            INSERT INTO merchants (merchant_id, merchant_name, merchant_category, city, province)
            VALUES ('MER-CHECK', 'Fictional Check Shop', 'retail', 'Vancouver', 'BC')
            """
        )
    negative_values = list(values)
    negative_values[3] = "MER-CHECK"
    negative_values[6] = -1
    with pytest.raises(psycopg.errors.CheckViolation):
        with isolated_database.transaction():
            isolated_database.execute(
                """
                INSERT INTO transactions (
                    transaction_id, occurred_at_utc, account_id, merchant_id, city, province,
                    amount_cents, currency, payment_method, channel, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                negative_values,
            )


def test_failed_import_rolls_back_new_merchants_and_transactions(isolated_database) -> None:
    original = generated_dataset(count=1)
    import_dataset(isolated_database, original)

    new_merchant = MerchantRecord(
        "MER-ROLLBACK",
        "Rollback Test Market",
        "groceries",
        "Vancouver",
        "BC",
    )
    unique_transaction = replace(
        original.transactions[0],
        transaction_id="TXN-UNIQUE-BEFORE-ROLLBACK",
        merchant_id=new_merchant.merchant_id,
        city=new_merchant.city,
        province=new_merchant.province,
    )
    failing_dataset = CsvDataset(
        transactions=(unique_transaction, original.transactions[0]),
        merchants=(new_merchant, original.merchants[0]),
    )

    with pytest.raises(ImportDatabaseError, match="duplicate"):
        import_dataset(isolated_database, failing_dataset)

    assert isolated_database.execute(
        "SELECT COUNT(*) FROM merchants WHERE merchant_id = 'MER-ROLLBACK'"
    ).fetchone()[0] == 0
    assert isolated_database.execute(
        "SELECT COUNT(*) FROM transactions WHERE transaction_id = 'TXN-UNIQUE-BEFORE-ROLLBACK'"
    ).fetchone()[0] == 0
    assert fetch_validation_report(isolated_database).transaction_count == 1
