"""Offline contract checks for SQL files when PostgreSQL is unavailable."""

from __future__ import annotations

import re

from database.scripts.apply_migrations import discover_migrations


def test_migrations_are_discoverable_and_ordered() -> None:
    migrations = discover_migrations()
    assert [path.name for path in migrations] == [
        "001_create_schema.sql",
        "002_create_indexes.sql",
    ]


def test_schema_contract_uses_financially_safe_types_and_constraints() -> None:
    schema_sql = discover_migrations()[0].read_text(encoding="utf-8").upper()
    assert "AMOUNT_CENTS BIGINT NOT NULL" in schema_sql
    assert "OCCURRED_AT_UTC TIMESTAMPTZ NOT NULL" in schema_sql
    assert "PRIMARY KEY" in schema_sql
    assert "FOREIGN KEY" in schema_sql
    assert "CHECK (AMOUNT_CENTS > 0)" in schema_sql
    assert re.search(r"\bREAL\b", schema_sql) is None
    assert re.search(r"\bDOUBLE\s+PRECISION\b", schema_sql) is None


def test_migrations_are_transactional_and_idempotent() -> None:
    for migration in discover_migrations():
        sql = migration.read_text(encoding="utf-8").upper()
        assert sql.lstrip().startswith("BEGIN;")
        assert sql.rstrip().endswith("COMMIT;")
        assert "IF NOT EXISTS" in sql


def test_indexes_cover_expected_query_paths() -> None:
    index_sql = discover_migrations()[1].read_text(encoding="utf-8")
    assert "transactions_occurred_at_idx" in index_sql
    assert "transactions_merchant_time_idx" in index_sql
    assert "transactions_status_time_idx" in index_sql
    assert "merchants_category_idx" in index_sql
