"""Strict production configuration and safe default tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from web.config import DEFAULT_CSV_PATH, WebConfigurationError, WebSettings


def production_environment(**overrides: str) -> dict[str, str]:
    environment = {
        "TIP_ENVIRONMENT": "production",
        "TIP_DATA_SOURCE": "csv",
        "TIP_CSV_PATH": "data/generated/transactions_1000.csv",
        "TIP_ALLOWED_HOSTS": "transaction-intelligence-platform.onrender.com",
        "TIP_DEBUG": "false",
        "TIP_HOST": "0.0.0.0",
        "PORT": "10000",
        "TIP_BUILD_VERSION": "release-test",
    }
    environment.update(overrides)
    return environment


def test_production_environment_is_parsed_without_secret_defaults() -> None:
    settings = WebSettings.from_environment(production_environment())
    assert settings.environment == "production"
    assert settings.csv_path == DEFAULT_CSV_PATH
    assert settings.allowed_hosts == (
        "transaction-intelligence-platform.onrender.com",
    )
    assert settings.debug is False
    assert settings.host == "0.0.0.0"
    assert settings.port == 10_000
    assert settings.build_version == "release-test"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"TIP_ALLOWED_HOSTS": ""}, "TIP_ALLOWED_HOSTS"),
        ({"TIP_ALLOWED_HOSTS": "*"}, "unrestricted wildcard"),
        ({"TIP_DEBUG": "true"}, "TIP_DEBUG"),
        ({"TIP_CORS_ORIGINS": "http://portfolio.example"}, "HTTPS"),
        ({"TIP_CORS_ORIGINS": "https://*.example"}, "complete HTTP origins"),
        ({"TIP_CORS_ORIGINS": "https://portfolio.example:bad"}, "complete HTTP origins"),
        ({"TIP_ALLOWED_HOSTS": "bad..example"}, "hostnames only"),
        ({"TIP_EXPORT_RATE_LIMIT_REQUESTS": "300"}, "must not exceed"),
        ({"TIP_BUILD_VERSION": "contains spaces"}, "TIP_BUILD_VERSION"),
    ],
)
def test_unsafe_production_configuration_is_rejected(
    overrides: dict[str, str], message: str
) -> None:
    with pytest.raises(WebConfigurationError, match=message):
        WebSettings.from_environment(production_environment(**overrides))


def test_production_rejects_arbitrary_csv_path() -> None:
    with pytest.raises(WebConfigurationError, match="fixed seed-42"):
        WebSettings.from_environment(
            production_environment(TIP_CSV_PATH="data/generated/other.csv")
        )


def test_production_rejects_cli_source_overrides() -> None:
    with pytest.raises(WebConfigurationError, match="server-side"):
        WebSettings.from_environment(
            production_environment(),
            csv_path=Path("data/generated/transactions_1000.csv"),
        )


def test_development_defaults_remain_local_and_explicit() -> None:
    settings = WebSettings.from_environment({})
    assert settings.environment == "development"
    assert settings.allowed_hosts == ("127.0.0.1", "localhost", "testserver")
    assert settings.cors_origins == ()
    assert settings.debug is False
    assert settings.trust_proxy_headers is False
