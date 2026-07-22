"""Local web startup command tests."""

from __future__ import annotations

import uvicorn

from backend.app.transaction_generator import write_transactions_csv
from web.cli import build_parser, main
from web.service import AnalyticsService, WebDataError


def test_cli_source_arguments_are_mutually_exclusive() -> None:
    parser = build_parser()
    try:
        parser.parse_args(["--csv", "sample.csv", "--database-url", "postgresql://localhost/test"])
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError("mutually exclusive source arguments were accepted")


def test_cli_missing_csv_returns_clear_nonzero(tmp_path, capsys) -> None:
    assert main(["--csv", str(tmp_path / "missing.csv")]) == 1
    error = capsys.readouterr().err
    assert "Web startup failed" in error
    assert "Traceback" not in error


def test_production_startup_failure_is_sanitized(monkeypatch, capsys) -> None:
    monkeypatch.setenv("TIP_ENVIRONMENT", "production")
    monkeypatch.setenv("TIP_DATA_SOURCE", "csv")
    monkeypatch.setenv("TIP_CSV_PATH", "data/generated/transactions_1000.csv")
    monkeypatch.setenv("TIP_ALLOWED_HOSTS", "portfolio.example")
    internal_detail = "PRIVATE_STARTUP_DETAIL"

    def fail(_settings):
        raise WebDataError(internal_detail)

    monkeypatch.setattr(AnalyticsService, "from_settings", fail)
    assert main([]) == 1
    error = capsys.readouterr().err
    assert "production configuration or analytics source is invalid" in error
    assert internal_detail not in error
    assert "Traceback" not in error


def test_cli_starts_with_valid_csv_without_logging_credentials(
    tmp_path, monkeypatch, capsys
) -> None:
    path = write_transactions_csv(tmp_path / "source.csv", count=10, seed=42)
    captured = {}

    def fake_run(app, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    assert main(["--csv", str(path), "--port", "8123"]) == 0
    assert captured["port"] == 8123
    output = capsys.readouterr().out
    assert "10 transactions" in output
    assert "postgresql://" not in output
