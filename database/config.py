"""Database configuration helpers that avoid exposing connection credentials."""

from __future__ import annotations

import os
from collections.abc import Mapping
from types import ModuleType
from urllib.parse import urlsplit


SUPPORTED_DATABASE_SCHEMES = {"postgres", "postgresql"}


class DatabaseConfigurationError(ValueError):
    """Raised when database configuration is missing or unsafe."""


class MissingDatabaseDependencyError(RuntimeError):
    """Raised when the PostgreSQL driver has not been installed."""


def resolve_database_url(
    command_line_url: str | None,
    environment: Mapping[str, str] | None = None,
) -> str:
    """Resolve and minimally validate a PostgreSQL URL.

    An explicit command-line value takes precedence over ``DATABASE_URL``.
    The URL is returned for connection use but should never be printed.
    """

    variables = os.environ if environment is None else environment
    candidate = command_line_url or variables.get("DATABASE_URL")

    if candidate is None or not candidate.strip():
        raise DatabaseConfigurationError(
            "provide --database-url or set the DATABASE_URL environment variable"
        )

    database_url = candidate.strip()
    try:
        parsed = urlsplit(database_url)
        port = parsed.port
    except ValueError as error:
        raise DatabaseConfigurationError("DATABASE_URL is not a valid PostgreSQL URL") from error

    if parsed.scheme.lower() not in SUPPORTED_DATABASE_SCHEMES:
        raise DatabaseConfigurationError(
            "DATABASE_URL must start with postgresql:// or postgres://"
        )
    if not parsed.hostname:
        raise DatabaseConfigurationError("DATABASE_URL must include a database host")
    if not parsed.path or parsed.path == "/":
        raise DatabaseConfigurationError("DATABASE_URL must include a database name")
    if port is not None and not 1 <= port <= 65_535:
        raise DatabaseConfigurationError("DATABASE_URL contains an invalid port")

    return database_url


def mask_database_url(database_url: str) -> str:
    """Return a display-safe URL with user information and passwords removed."""

    try:
        parsed = urlsplit(database_url)
        host = parsed.hostname or "<host>"
        if ":" in host:
            host = f"[{host}]"
        port = f":{parsed.port}" if parsed.port is not None else ""
        database_name = parsed.path.lstrip("/") or "<database>"
        scheme = parsed.scheme or "postgresql"
        return f"{scheme}://***@{host}{port}/{database_name}"
    except (TypeError, ValueError):
        return "postgresql://***@<host>/<database>"


def require_psycopg() -> ModuleType:
    """Import psycopg lazily so offline validation tests remain lightweight."""

    try:
        import psycopg
    except ImportError as error:
        raise MissingDatabaseDependencyError(
            "psycopg is not installed; run "
            r".\.venv\Scripts\python.exe -m pip install -r requirements.txt"
        ) from error
    return psycopg
