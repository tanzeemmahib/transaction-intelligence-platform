"""Command-line interface for offline and PostgreSQL transaction analytics."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from analytics.config import AnalyticsConfig, AnalyticsConfigurationError
from analytics.csv_repository import CsvTransactionRepository
from analytics.database_repository import AnalyticsRepositoryError, PostgresTransactionRepository
from analytics.reports import (
    build_report_from_repository,
    render_anomalies,
    render_customers,
    render_daily,
    render_merchants,
    render_summary,
)
from analytics.serialization import ExportError, export_report
from database.config import DatabaseConfigurationError, MissingDatabaseDependencyError
from database.csv_import import CsvValidationError


COMMANDS = ("summary", "customers", "merchants", "time", "anomalies", "export")


def _positive_integer(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("value must be an integer") from error
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be at least 1")
    return parsed


def _add_common_arguments(parser: argparse.ArgumentParser) -> None:
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--csv", type=Path, help="validated Milestone 1 transaction CSV")
    source.add_argument(
        "--database-url",
        help="PostgreSQL URL; if omitted, DATABASE_URL is used when --csv is absent",
    )
    parser.add_argument("--config", type=Path, help="JSON file containing anomaly overrides")
    parser.add_argument(
        "--large-threshold-cents",
        type=_positive_integer,
        help="override the large successful transaction threshold",
    )
    parser.add_argument(
        "--report-timestamp",
        help="fixed timezone-aware ISO-8601 report timestamp for reproducible output",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deterministic transaction analytics and explainable review flags."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in COMMANDS:
        subparser = subparsers.add_parser(name, help=f"run the {name} report")
        _add_common_arguments(subparser)
        if name in {"customers", "merchants", "time", "anomalies"}:
            subparser.add_argument(
                "--limit",
                type=_positive_integer,
                default=20,
                help="maximum rows displayed in the terminal (default: 20)",
            )
        if name == "export":
            subparser.add_argument("--output", type=Path, required=True)
            subparser.add_argument(
                "--overwrite",
                action="store_true",
                help="replace known report files in an existing output directory",
            )
    return parser


def _load_config(path: Path | None, large_threshold: int | None) -> AnalyticsConfig:
    config = AnalyticsConfig()
    if path is not None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise AnalyticsConfigurationError(f"unable to read configuration JSON: {path}") from error
        if not isinstance(data, dict):
            raise AnalyticsConfigurationError("configuration JSON must contain an object")
        config = AnalyticsConfig.from_mapping(data)
    if large_threshold is not None:
        config = replace(config, large_transaction_threshold_cents=large_threshold)
    return config


def _report_timestamp(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise AnalyticsConfigurationError(
            "--report-timestamp must be a valid timezone-aware ISO-8601 timestamp"
        ) from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise AnalyticsConfigurationError("--report-timestamp must include a timezone")
    return parsed.astimezone(UTC)


def _repository(args: argparse.Namespace):
    if args.csv is not None:
        return CsvTransactionRepository(args.csv)
    return PostgresTransactionRepository(args.database_url)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = _load_config(args.config, args.large_threshold_cents)
        generated_at = _report_timestamp(args.report_timestamp)
        report = build_report_from_repository(
            _repository(args),
            config=config,
            generated_at_utc=generated_at,
        )

        if args.command == "summary":
            print(render_summary(report))
        elif args.command == "customers":
            print(render_customers(report.customer_metrics, args.limit))
        elif args.command == "merchants":
            print(render_merchants(report.merchant_metrics, args.limit))
        elif args.command == "time":
            print(render_daily(report.time_metrics.daily, args.limit))
        elif args.command == "anomalies":
            print(render_anomalies(report, args.limit))
        elif args.command == "export":
            paths = export_report(report, args.output, overwrite=args.overwrite)
            print(f"Exported {len(paths)} report files to {args.output}.")
        else:
            parser.error(f"unknown command: {args.command}")
    except (
        AnalyticsConfigurationError,
        AnalyticsRepositoryError,
        CsvValidationError,
        DatabaseConfigurationError,
        MissingDatabaseDependencyError,
        ExportError,
        OSError,
        ValueError,
    ) as error:
        print(f"Analytics failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
