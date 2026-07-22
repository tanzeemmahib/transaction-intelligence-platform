"""Beginner-friendly local startup command for the API and dashboard."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from database.config import DatabaseConfigurationError
from web.app import APP_VERSION, create_app
from web.config import WebConfigurationError, WebSettings
from web.observability import configure_logging, log_application_event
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
    parser.add_argument("--host", default=None, help="bind host; defaults to TIP_HOST")
    parser.add_argument("--port", type=_port, default=None, help="bind port; defaults to PORT")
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
        detail = (
            "production configuration or analytics source is invalid"
            if os.environ.get("TIP_ENVIRONMENT", "development").strip().lower()
            == "production"
            else str(error)
        )
        print(f"Web startup failed: {detail}", file=sys.stderr)
        return 1

    import uvicorn

    host = args.host or settings.host
    port = args.port or settings.port
    configure_logging(settings.log_level)
    log_application_event(
        "application_start",
        environment=settings.environment,
        version=APP_VERSION,
        build=settings.build_version,
        source_type=service.source_type,
        transaction_count=service.transaction_count,
        host=host,
        port=port,
    )
    if settings.environment != "production":
        print(
            f"Starting Transaction Intelligence at http://{host}:{port} "
            f"using {service.source_type} data ({service.transaction_count:,} transactions)."
        )
    uvicorn.run(
        create_app(settings=settings, service=service),
        host=host,
        port=port,
        log_level=settings.log_level.lower(),
        access_log=False,
        proxy_headers=settings.trust_proxy_headers,
        forwarded_allow_ips=(
            settings.forwarded_allow_ips if settings.trust_proxy_headers else ""
        ),
        server_header=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
