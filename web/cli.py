"""Beginner-friendly local startup command for the API and dashboard."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from database.config import DatabaseConfigurationError
from web.app import create_app
from web.config import WebConfigurationError, WebSettings
from web.service import AnalyticsService, WebDataError


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port must be an integer") from error
    if not 1 <= port <= 65_535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Start the local Transaction Intelligence API and dashboard."
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--csv", type=Path, help="transaction CSV path")
    source.add_argument(
        "--database-url",
        help="PostgreSQL URL; prefer DATABASE_URL to keep credentials out of shell history",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=_port, default=8000)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = WebSettings.from_environment(
            csv_path=args.csv,
            database_url=args.database_url,
        )
        service = AnalyticsService.from_settings(settings)
    except (
        WebConfigurationError,
        DatabaseConfigurationError,
        WebDataError,
        OSError,
        ValueError,
    ) as error:
        print(f"Web startup failed: {error}", file=sys.stderr)
        return 1

    import uvicorn

    print(
        f"Starting Transaction Intelligence at http://{args.host}:{args.port} "
        f"using {service.source_type} data ({service.transaction_count:,} transactions)."
    )
    uvicorn.run(
        create_app(settings=settings, service=service),
        host=args.host,
        port=args.port,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
