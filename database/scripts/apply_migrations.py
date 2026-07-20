"""Apply the idempotent PostgreSQL migrations in filename order."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from database.config import (
    DatabaseConfigurationError,
    MissingDatabaseDependencyError,
    require_psycopg,
    resolve_database_url,
)


DEFAULT_MIGRATIONS_DIRECTORY = Path(__file__).resolve().parents[1] / "migrations"


class MigrationError(RuntimeError):
    """Raised when migrations cannot be discovered or applied."""


def discover_migrations(directory: Path = DEFAULT_MIGRATIONS_DIRECTORY) -> tuple[Path, ...]:
    """Return SQL migration files in deterministic filename order."""

    migrations = tuple(sorted(directory.glob("[0-9][0-9][0-9]_*.sql")))
    if not migrations:
        raise MigrationError(f"no SQL migrations found in {directory}")
    return migrations


def apply_migrations(connection: Any, migrations: tuple[Path, ...]) -> tuple[str, ...]:
    """Apply each migration; every file controls its own SQL transaction."""

    applied: list[str] = []
    for migration in migrations:
        sql = migration.read_text(encoding="utf-8")
        if not sql.strip():
            raise MigrationError(f"migration is empty: {migration.name}")
        connection.execute(sql)
        applied.append(migration.name)
    return tuple(applied)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Apply the transaction platform PostgreSQL migrations."
    )
    parser.add_argument(
        "--database-url",
        help="PostgreSQL URL; defaults to the DATABASE_URL environment variable",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        database_url = resolve_database_url(args.database_url)
        psycopg = require_psycopg()
        migrations = discover_migrations()
        with psycopg.connect(database_url, autocommit=True) as connection:
            applied = apply_migrations(connection, migrations)
    except (DatabaseConfigurationError, MissingDatabaseDependencyError, MigrationError) as error:
        print(f"Migration failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        if getattr(error, "sqlstate", None) is not None or error.__class__.__module__.startswith(
            "psycopg"
        ):
            print(
                "Migration failed: PostgreSQL rejected a migration. "
                "No database credentials were logged; inspect the server logs and SQL files.",
                file=sys.stderr,
            )
            return 1
        raise

    print(f"Applied {len(applied)} migration(s): {', '.join(applied)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
