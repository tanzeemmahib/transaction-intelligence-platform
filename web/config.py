"""Validated configuration for local development and the public read-only demo."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast
from urllib.parse import urlsplit

from analytics.csv_repository import CsvTransactionRepository
from analytics.database_repository import PostgresTransactionRepository
from analytics.repository import TransactionRepository
from database.config import resolve_database_url


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "generated" / "transactions_1000.csv"
SourceType = Literal["csv", "postgresql"]
EnvironmentName = Literal["development", "test", "production"]
LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
HOST_LABEL_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
BUILD_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class WebConfigurationError(ValueError):
    """Raised when web configuration is missing, unsafe, or contradictory."""


def _project_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _integer(name: str, value: str | int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise WebConfigurationError(f"{name} must be an integer") from error
    if not minimum <= parsed <= maximum:
        raise WebConfigurationError(f"{name} must be between {minimum} and {maximum}")
    return parsed


def _boolean(name: str, value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise WebConfigurationError(f"{name} must be true or false")


def _values(value: str | tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(value, tuple):
        return tuple(item.strip() for item in value if item.strip())
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _valid_hostname(value: str, *, allow_subdomain_wildcard: bool) -> bool:
    hostname = value[2:] if allow_subdomain_wildcard and value.startswith("*.") else value
    if "*" in hostname or not 1 <= len(hostname) <= 253:
        return False
    return all(HOST_LABEL_PATTERN.fullmatch(label) for label in hostname.split("."))


def _validated_hosts(hosts: tuple[str, ...]) -> tuple[str, ...]:
    normalized = tuple(dict.fromkeys(host.lower() for host in hosts))
    if "*" in normalized:
        raise WebConfigurationError("TIP_ALLOWED_HOSTS must not contain an unrestricted wildcard")
    if any(not _valid_hostname(host, allow_subdomain_wildcard=True) for host in normalized):
        raise WebConfigurationError(
            "TIP_ALLOWED_HOSTS must contain hostnames only, separated by commas"
        )
    return normalized


def _validated_origins(
    origins: tuple[str, ...], environment: EnvironmentName
) -> tuple[str, ...]:
    normalized: list[str] = []
    for origin in origins:
        try:
            parsed = urlsplit(origin)
            port = parsed.port
        except ValueError as error:
            raise WebConfigurationError(
                "TIP_CORS_ORIGINS must contain complete HTTP origins without paths"
            ) from error
        hostname = parsed.hostname or ""
        expected_netloc = hostname.lower() + (f":{port}" if port is not None else "")
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or not _valid_hostname(hostname, allow_subdomain_wildcard=False)
            or parsed.netloc.lower() != expected_netloc
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise WebConfigurationError(
                "TIP_CORS_ORIGINS must contain complete HTTP origins without paths"
            )
        if environment == "production" and parsed.scheme != "https":
            raise WebConfigurationError("production CORS origins must use HTTPS")
        normalized.append(f"{parsed.scheme}://{parsed.netloc.lower()}")
    return tuple(dict.fromkeys(normalized))


@dataclass(frozen=True)
class WebSettings:
    """One validated source and a proportionate public-demo security policy."""

    source_type: SourceType = "csv"
    csv_path: Path = DEFAULT_CSV_PATH
    database_url: str | None = None
    report_cache_size: int = 128
    environment: EnvironmentName = "development"
    debug: bool = False
    allowed_hosts: tuple[str, ...] = ()
    cors_origins: tuple[str, ...] = ()
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 240
    export_rate_limit_requests: int = 30
    rate_limit_window_seconds: int = 60
    max_query_string_bytes: int = 2_048
    max_request_body_bytes: int = 16_384
    max_export_bytes: int = 5_000_000
    host: str = "127.0.0.1"
    port: int = 8_000
    trust_proxy_headers: bool = False
    forwarded_allow_ips: str = "127.0.0.1"
    build_version: str = "local"
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if self.source_type not in {"csv", "postgresql"}:
            raise WebConfigurationError("TIP_DATA_SOURCE must be 'csv' or 'postgresql'")
        if self.environment not in {"development", "test", "production"}:
            raise WebConfigurationError(
                "TIP_ENVIRONMENT must be 'development', 'test', or 'production'"
            )

        csv_path = _project_path(self.csv_path)
        object.__setattr__(self, "csv_path", csv_path)
        object.__setattr__(
            self,
            "report_cache_size",
            _integer("TIP_REPORT_CACHE_SIZE", self.report_cache_size, 1, 1_024),
        )
        object.__setattr__(
            self,
            "rate_limit_requests",
            _integer("TIP_RATE_LIMIT_REQUESTS", self.rate_limit_requests, 1, 100_000),
        )
        object.__setattr__(
            self,
            "export_rate_limit_requests",
            _integer(
                "TIP_EXPORT_RATE_LIMIT_REQUESTS",
                self.export_rate_limit_requests,
                1,
                10_000,
            ),
        )
        object.__setattr__(
            self,
            "rate_limit_window_seconds",
            _integer(
                "TIP_RATE_LIMIT_WINDOW_SECONDS",
                self.rate_limit_window_seconds,
                1,
                3_600,
            ),
        )
        object.__setattr__(
            self,
            "max_query_string_bytes",
            _integer(
                "TIP_MAX_QUERY_STRING_BYTES",
                self.max_query_string_bytes,
                256,
                16_384,
            ),
        )
        object.__setattr__(
            self,
            "max_request_body_bytes",
            _integer(
                "TIP_MAX_REQUEST_BODY_BYTES",
                self.max_request_body_bytes,
                0,
                1_048_576,
            ),
        )
        object.__setattr__(
            self,
            "max_export_bytes",
            _integer("TIP_MAX_EXPORT_BYTES", self.max_export_bytes, 1_024, 100_000_000),
        )
        object.__setattr__(self, "port", _integer("PORT", self.port, 1, 65_535))

        debug = _boolean("TIP_DEBUG", self.debug)
        rate_limit_enabled = _boolean("TIP_RATE_LIMIT_ENABLED", self.rate_limit_enabled)
        trust_proxy_headers = _boolean("TIP_TRUST_PROXY_HEADERS", self.trust_proxy_headers)
        object.__setattr__(self, "debug", debug)
        object.__setattr__(self, "rate_limit_enabled", rate_limit_enabled)
        object.__setattr__(self, "trust_proxy_headers", trust_proxy_headers)

        hosts = _validated_hosts(_values(self.allowed_hosts))
        if not hosts:
            if self.environment == "production":
                raise WebConfigurationError(
                    "TIP_ALLOWED_HOSTS is required in production and must be explicit"
                )
            hosts = ("127.0.0.1", "localhost", "testserver")
        object.__setattr__(self, "allowed_hosts", hosts)
        object.__setattr__(
            self,
            "cors_origins",
            _validated_origins(_values(self.cors_origins), self.environment),
        )

        if not self.host.strip():
            raise WebConfigurationError("TIP_HOST must not be blank")
        if not self.forwarded_allow_ips.strip():
            raise WebConfigurationError("FORWARDED_ALLOW_IPS must not be blank")

        build_version = self.build_version.strip()
        if not BUILD_PATTERN.fullmatch(build_version):
            raise WebConfigurationError(
                "TIP_BUILD_VERSION must use 1-64 letters, numbers, dots, underscores, or dashes"
            )
        object.__setattr__(self, "build_version", build_version)

        log_level = self.log_level.strip().upper()
        if log_level not in LOG_LEVELS:
            raise WebConfigurationError(
                "TIP_LOG_LEVEL must be CRITICAL, ERROR, WARNING, INFO, or DEBUG"
            )
        object.__setattr__(self, "log_level", log_level)

        if self.export_rate_limit_requests > self.rate_limit_requests:
            raise WebConfigurationError(
                "TIP_EXPORT_RATE_LIMIT_REQUESTS must not exceed TIP_RATE_LIMIT_REQUESTS"
            )

        if self.environment == "production":
            if debug:
                raise WebConfigurationError("TIP_DEBUG must be false in production")
            if self.source_type == "csv" and csv_path.resolve() != DEFAULT_CSV_PATH.resolve():
                raise WebConfigurationError(
                    "production CSV mode must use the fixed seed-42 demonstration path"
                )

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
        *,
        csv_path: str | Path | None = None,
        database_url: str | None = None,
    ) -> WebSettings:
        variables = os.environ if environment is None else environment
        environment_name = variables.get("TIP_ENVIRONMENT", "development").strip().lower()
        if environment_name not in {"development", "test", "production"}:
            raise WebConfigurationError(
                "TIP_ENVIRONMENT must be 'development', 'test', or 'production'"
            )
        selected_environment = cast(EnvironmentName, environment_name)

        if csv_path is not None and database_url is not None:
            raise WebConfigurationError("CSV and PostgreSQL overrides are mutually exclusive")
        if selected_environment == "production" and (
            csv_path is not None or database_url is not None
        ):
            raise WebConfigurationError(
                "production source configuration must come from server-side environment variables"
            )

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

        default_host = "0.0.0.0" if selected_environment == "production" else "127.0.0.1"
        return cls(
            source_type=source_type,
            csv_path=_project_path(configured_csv),
            database_url=resolved_database_url,
            report_cache_size=_integer(
                "TIP_REPORT_CACHE_SIZE",
                variables.get("TIP_REPORT_CACHE_SIZE", "128"),
                1,
                1_024,
            ),
            environment=selected_environment,
            debug=_boolean("TIP_DEBUG", variables.get("TIP_DEBUG", "false")),
            allowed_hosts=_values(variables.get("TIP_ALLOWED_HOSTS", "")),
            cors_origins=_values(variables.get("TIP_CORS_ORIGINS", "")),
            rate_limit_enabled=_boolean(
                "TIP_RATE_LIMIT_ENABLED",
                variables.get("TIP_RATE_LIMIT_ENABLED", "true"),
            ),
            rate_limit_requests=_integer(
                "TIP_RATE_LIMIT_REQUESTS",
                variables.get("TIP_RATE_LIMIT_REQUESTS", "240"),
                1,
                100_000,
            ),
            export_rate_limit_requests=_integer(
                "TIP_EXPORT_RATE_LIMIT_REQUESTS",
                variables.get("TIP_EXPORT_RATE_LIMIT_REQUESTS", "30"),
                1,
                10_000,
            ),
            rate_limit_window_seconds=_integer(
                "TIP_RATE_LIMIT_WINDOW_SECONDS",
                variables.get("TIP_RATE_LIMIT_WINDOW_SECONDS", "60"),
                1,
                3_600,
            ),
            max_query_string_bytes=_integer(
                "TIP_MAX_QUERY_STRING_BYTES",
                variables.get("TIP_MAX_QUERY_STRING_BYTES", "2048"),
                256,
                16_384,
            ),
            max_request_body_bytes=_integer(
                "TIP_MAX_REQUEST_BODY_BYTES",
                variables.get("TIP_MAX_REQUEST_BODY_BYTES", "16384"),
                0,
                1_048_576,
            ),
            max_export_bytes=_integer(
                "TIP_MAX_EXPORT_BYTES",
                variables.get("TIP_MAX_EXPORT_BYTES", "5000000"),
                1_024,
                100_000_000,
            ),
            host=variables.get("TIP_HOST", default_host),
            port=_integer(
                "PORT",
                variables.get("TIP_PORT") or variables.get("PORT") or "8000",
                1,
                65_535,
            ),
            trust_proxy_headers=_boolean(
                "TIP_TRUST_PROXY_HEADERS",
                variables.get("TIP_TRUST_PROXY_HEADERS", "false"),
            ),
            forwarded_allow_ips=variables.get("FORWARDED_ALLOW_IPS", "127.0.0.1"),
            build_version=variables.get("TIP_BUILD_VERSION", "local"),
            log_level=variables.get("TIP_LOG_LEVEL", "INFO"),
        )

    def build_repository(self) -> TransactionRepository:
        if self.source_type == "csv":
            return CsvTransactionRepository(self.csv_path)
        return PostgresTransactionRepository(self.database_url)
