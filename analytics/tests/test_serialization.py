"""Deterministic JSON and safe CSV export tests."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import analytics.serialization as serialization
from analytics.reports import build_report
from analytics.serialization import (
    ExportError,
    export_report,
    report_export_contents,
    report_to_json,
)
from analytics.tests.factories import make_transaction


FIXED_TIME = datetime(2026, 7, 20, tzinfo=UTC)


def sample_report():
    return build_report(
        (
            make_transaction(1, amount_cents=101),
            make_transaction(2, amount_cents=202, status="declined"),
        ),
        source_type="fixture",
        source_identifier="deterministic",
        generated_at_utc=FIXED_TIME,
    )


def test_json_is_deterministic_with_fixed_metadata() -> None:
    first = report_to_json(sample_report())
    second = report_to_json(sample_report())
    assert first == second
    assert first.endswith("\n")


def test_json_parses_and_decimal_values_are_strings() -> None:
    data = json.loads(report_to_json(sample_report()))
    assert data["metadata"]["generated_at_utc"] == "2026-07-20T00:00:00Z"
    assert data["summary"]["all_amount_cents"] == 303
    assert data["summary"]["average_amount_cents"] == "151.50"


def test_export_contents_are_available_without_filesystem_writes() -> None:
    contents = report_export_contents(sample_report())
    assert tuple(sorted(contents)) == (
        "anomalies.csv",
        "customers.csv",
        "daily_metrics.csv",
        "merchants.csv",
        "report.json",
        "summary.csv",
    )


def test_export_writes_all_named_parseable_files(tmp_path) -> None:
    output = tmp_path / "report"
    paths = export_report(sample_report(), output)
    assert [path.name for path in paths] == [
        "anomalies.csv",
        "customers.csv",
        "daily_metrics.csv",
        "merchants.csv",
        "report.json",
        "summary.csv",
    ]
    json.loads((output / "report.json").read_text(encoding="utf-8"))
    for filename in ("summary.csv", "customers.csv", "merchants.csv", "daily_metrics.csv", "anomalies.csv"):
        with (output / filename).open(encoding="utf-8", newline="") as csv_file:
            assert csv.DictReader(csv_file).fieldnames is not None


def test_export_retries_one_transient_permission_error(tmp_path, monkeypatch) -> None:
    output = tmp_path / "report"
    original_replace = serialization.os.replace
    call_count = 0

    def intermittently_locked(source, destination):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise PermissionError("simulated transient Windows lock")
        return original_replace(source, destination)

    monkeypatch.setattr(serialization.os, "replace", intermittently_locked)
    export_report(sample_report(), output)
    assert call_count >= 2
    assert (output / "report.json").is_file()


def test_export_refuses_existing_directory_without_overwrite(tmp_path) -> None:
    output = tmp_path / "report"
    export_report(sample_report(), output)
    with pytest.raises(ExportError, match="--overwrite"):
        export_report(sample_report(), output)


def test_overwrite_replaces_known_files_and_preserves_unrelated_file(tmp_path) -> None:
    output = tmp_path / "report"
    export_report(sample_report(), output)
    unrelated = output / "learner-notes.txt"
    unrelated.write_text("keep me", encoding="utf-8")
    (output / "summary.csv").write_text("broken", encoding="utf-8")

    export_report(sample_report(), output, overwrite=True)
    assert unrelated.read_text(encoding="utf-8") == "keep me"
    assert (output / "summary.csv").read_text(encoding="utf-8").startswith("metric,value")


def test_failed_new_export_does_not_publish_partial_final_directory(tmp_path, monkeypatch) -> None:
    output = tmp_path / "report"
    original_write_text = Path.write_text
    call_count = 0

    def failing_write_text(self, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise OSError("simulated interruption")
        return original_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", failing_write_text)
    with pytest.raises(ExportError, match="before completion"):
        export_report(sample_report(), output)
    assert not output.exists()
    assert not list(tmp_path.glob(".report-staging-*"))
