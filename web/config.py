"""Environment and CLI configuration for the local web application."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from analytics.csv_repository import CsvTransactionRepository
from analytics.database_repository import PostgresTransactionRepository
from analytics.repository import TransactionRepository
from database.config import resolve_database_url


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "generated" / "transactions_1000.csv"
SourceType = Literal["csv", "postgresql"]


class WebConfigurationError(ValueError):
    """Raised when the web data-source configuration is invalid."""


def _project_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _cache_size(value: str | int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise WebConfigurationError("TIP_REPORT_CACHE_SIZE must be an integer") from error
    if not 1 <= parsed <= 1_024:
        raise WebConfigurationError("TIP_REPORT_CACHE_SIZE must be between 1 and 1024")
    return parsed


@dataclass(frozen=True)
class WebSettings:
    """Validated source selection with no implicit PostgreSQL fallback."""

    source_type: SourceType = "csv"
    csv_path: Path = DEFAULT_CSV_PATH
    database_url: str | None = None
    report_cache_size: int = 128

    def __post_init__(self) -> None:
        if self.source_type not in {"csv", "postgresql"}:
            raise WebConfigurationError("TIP_DATA_SOURCE must be 'csv' or 'postgresql'")
        if not isinstance(self.csv_path, Path):
            object.__setattr__(self, "csv_path", _project_path(self.csv_path))
        object.__setattr__(self, "report_cache_size", _cache_size(self.report_cache_size))

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
        *,
        csv_path: str | Path | None = None,
        database_url: str | None = None,
    ) -> WebSettings:
        variables = os.environ if environment is None else environment
        if csv_path is not None and database_url is not None:
            raise WebConfigurationError("CSV and PostgreSQL overrides are mutually exclusive")

        configured_source = variables.get("TIP_DATA_SOURCE", "csv").strip().lower()
        source_type: SourceType
        if database_url is not None:
            source_type = "postgresql"
        elif csv_path is not None:
            source_type = "csv"
        elif configured_source in {"csv", "postgresql"}:
            source_type = cast(SourceType, configured_source)
        else:
            raise WebConfigurationError("TIP_DATA_SOURCE must be 'csv' or 'postgresql'")

        configured_csv = csv_path or variables.get("TIP_CSV_PATH") or DEFAULT_CSV_PATH
        resolved_database_url = None
        if source_type == "postgresql":
            resolved_database_url = resolve_database_url(database_url, variables)

        return cls(
            source_type=source_type,
            csv_path=_project_path(configured_csv),
            database_url=resolved_database_url,
            report_cache_size=_cache_size(variables.get("TIP_REPORT_CACHE_SIZE", "128")),
        )

    def build_repository(self) -> TransactionRepository:
        if self.source_type == "csv":
            return CsvTransactionRepository(self.csv_path)
        return PostgresTransactionRepository(self.database_url)
