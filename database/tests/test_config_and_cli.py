"""Offline tests for safe configuration and command-line parsing."""

from __future__ import annotations

import pytest

from database.config import DatabaseConfigurationError, mask_database_url, resolve_database_url
from database.scripts.apply_migrations import build_parser as build_migration_parser
from database.scripts.load_transactions import build_parser as build_import_parser
from database.scripts.validate_database import build_parser as build_validation_parser


def test_explicit_database_url_takes_precedence() -> None:
    explicit = "postgresql://EXAMPLE_USER:EXAMPLE_PASSWORD@localhost:5432/explicit_db"
    environment = {
        "DATABASE_URL": "postgresql://OTHER_EXAMPLE_USER:OTHER_EXAMPLE_PASSWORD@localhost/environment_db"
    }
    assert resolve_database_url(explicit, environment) == explicit


def test_database_url_falls_back_to_environment() -> None:
    expected = "postgres://EXAMPLE_USER:EXAMPLE_PASSWORD@localhost:5432/transactions"
    assert resolve_database_url(None, {"DATABASE_URL": expected}) == expected


@pytest.mark.parametrize(
    "database_url",
    [
        None,
        "",
        "mysql://user:password@localhost/database",
        "postgresql:///missing-host",
        "postgresql://localhost",
        "postgresql://localhost:99999/database",
    ],
)
def test_invalid_database_urls_are_rejected(database_url: str | None) -> None:
    with pytest.raises(DatabaseConfigurationError):
        resolve_database_url(database_url, {})


def test_mask_database_url_removes_credentials() -> None:
    original = "postgresql://EXAMPLE_USER:EXAMPLE_PASSWORD@db.example.test:5432/transactions"
    masked = mask_database_url(original)
    assert "EXAMPLE_USER" not in masked
    assert "EXAMPLE_PASSWORD" not in masked
    assert masked == "postgresql://***@db.example.test:5432/transactions"


def test_import_cli_arguments() -> None:
    args = build_import_parser().parse_args(
        ["--input", "sample.csv", "--database-url", "postgresql://localhost/db"]
    )
    assert args.input.name == "sample.csv"
    assert args.batch_size == 1_000


@pytest.mark.parametrize("value", ["0", "-1", "not-an-integer"])
def test_import_cli_rejects_invalid_batch_size(value: str) -> None:
    with pytest.raises(SystemExit):
        build_import_parser().parse_args(["--input", "sample.csv", "--batch-size", value])


def test_migration_cli_accepts_database_url() -> None:
    args = build_migration_parser().parse_args(["--database-url", "postgresql://localhost/db"])
    assert args.database_url == "postgresql://localhost/db"


def test_validation_cli_requires_nonnegative_expected_count() -> None:
    assert build_validation_parser().parse_args(["--expected-count", "1000"]).expected_count == 1_000
    with pytest.raises(SystemExit):
        build_validation_parser().parse_args(["--expected-count", "-1"])
