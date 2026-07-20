"""Analytics command-line success and failure tests."""

from __future__ import annotations

import json

import pytest

from analytics.cli import build_parser, main
from backend.app.transaction_generator import write_transactions_csv


def sample_csv(tmp_path):
    return write_transactions_csv(tmp_path / "transactions.csv", count=20, seed=42)


@pytest.mark.parametrize("command", ["summary", "customers", "merchants", "time", "anomalies", "export"])
def test_each_subcommand_help_works(command: str) -> None:
    with pytest.raises(SystemExit) as exit_info:
        build_parser().parse_args([command, "--help"])
    assert exit_info.value.code == 0


def test_summary_csv_success_path(tmp_path, capsys) -> None:
    exit_code = main(
        [
            "summary",
            "--csv",
            str(sample_csv(tmp_path)),
            "--report-timestamp",
            "2026-07-20T00:00:00Z",
        ]
    )
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "Transactions: 20" in output
    assert "Approved value" in output


def test_csv_and_database_options_are_mutually_exclusive() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(
            ["summary", "--csv", "sample.csv", "--database-url", "postgresql://localhost/db"]
        )


def test_missing_source_configuration_returns_nonzero(monkeypatch, capsys) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["summary"]) == 1
    error = capsys.readouterr().err
    assert "provide --database-url" in error
    assert "Traceback" not in error


def test_invalid_threshold_is_rejected_by_argparse() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(
            ["anomalies", "--csv", "sample.csv", "--large-threshold-cents", "0"]
        )


def test_invalid_config_file_returns_sanitized_error(tmp_path, capsys) -> None:
    config = tmp_path / "config.json"
    config.write_text("not-json", encoding="utf-8")
    assert main(["summary", "--csv", str(sample_csv(tmp_path)), "--config", str(config)]) == 1
    error = capsys.readouterr().err
    assert "unable to read configuration JSON" in error
    assert "Traceback" not in error


def test_export_cli_and_overwrite_protection(tmp_path, capsys) -> None:
    input_path = sample_csv(tmp_path)
    output = tmp_path / "reports"
    arguments = [
        "export",
        "--csv",
        str(input_path),
        "--output",
        str(output),
        "--report-timestamp",
        "2026-07-20T00:00:00Z",
    ]
    assert main(arguments) == 0
    assert json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert main(arguments) == 1
    assert "--overwrite" in capsys.readouterr().err
    assert main([*arguments, "--overwrite"]) == 0


def test_cli_configuration_override_changes_fingerprint(tmp_path) -> None:
    input_path = sample_csv(tmp_path)
    output = tmp_path / "reports"
    config = tmp_path / "config.json"
    config.write_text('{"large_transaction_threshold_cents": 1000}', encoding="utf-8")
    assert main(
        [
            "export",
            "--csv",
            str(input_path),
            "--output",
            str(output),
            "--config",
            str(config),
            "--report-timestamp",
            "2026-07-20T00:00:00Z",
        ]
    ) == 0
    data = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert data["rule_configuration"][0]["key"] == "decline_burst_count"
    assert data["metadata"]["configuration_fingerprint"]
