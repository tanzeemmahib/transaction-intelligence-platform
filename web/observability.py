"""Structured, credential-safe logging for the public demo."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any


REQUEST_LOGGER = logging.getLogger("transaction_intelligence.requests")
APPLICATION_LOGGER = logging.getLogger("transaction_intelligence.application")


def configure_logging(level: str) -> None:
    """Configure one-line logs suitable for local terminals and hosting providers."""

    logging.basicConfig(level=getattr(logging, level), format="%(message)s")
    REQUEST_LOGGER.setLevel(level)
    APPLICATION_LOGGER.setLevel(level)


def _emit(logger: logging.Logger, event: str, fields: dict[str, Any]) -> None:
    payload = {
        "timestamp_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "event": event,
        **fields,
    }
    logger.info(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def log_request(
    *,
    request_id: str,
    method: str,
    route: str,
    status: int,
    duration_ms: float,
    source_type: str,
    cache_outcome: str | None,
    error_category: str | None,
) -> None:
    """Log allow-listed request metadata without headers, URLs, or record bodies."""

    fields: dict[str, Any] = {
        "request_id": request_id,
        "method": method,
        "route": route,
        "status": status,
        "duration_ms": round(duration_ms, 3),
        "source_type": source_type,
    }
    if cache_outcome is not None:
        fields["cache"] = cache_outcome
    if error_category is not None:
        fields["error_category"] = error_category
    _emit(REQUEST_LOGGER, "http_request", fields)


def log_application_event(event: str, **fields: Any) -> None:
    """Log startup metadata selected by the caller; never pass credentials here."""

    _emit(APPLICATION_LOGGER, event, fields)
