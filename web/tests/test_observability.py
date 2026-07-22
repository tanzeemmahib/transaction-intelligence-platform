"""Structured logging and sanitized unexpected-error tests."""

from __future__ import annotations

import json
import logging

from fastapi.testclient import TestClient

from web.app import create_app
from web.config import WebSettings


def request_events(caplog) -> list[dict]:
    return [
        json.loads(record.message)
        for record in caplog.records
        if record.name == "transaction_intelligence.requests"
    ]


def test_request_logs_are_structured_redacted_and_report_cache_outcome(
    analytics_service, caplog
) -> None:
    secret = "DO_NOT_LOG_AUTHORIZATION_VALUE"
    app = create_app(settings=WebSettings(environment="test"), service=analytics_service)
    caplog.set_level(logging.INFO, logger="transaction_intelligence.requests")
    with TestClient(app) as client:
        first = client.get(
            "/api/summary",
            headers={
                "authorization": f"Bearer {secret}",
                "x-request-id": "structured-request-001",
            },
        )
        second = client.get("/api/summary")

    events = request_events(caplog)
    assert first.status_code == second.status_code == 200
    assert events[-2]["request_id"] == "structured-request-001"
    assert events[-2]["method"] == "GET"
    assert events[-2]["route"] == "/api/summary"
    assert events[-2]["status"] == 200
    assert events[-2]["source_type"] == "fixture"
    assert events[-2]["cache"] == "miss"
    assert events[-1]["cache"] == "hit"
    assert secret not in caplog.text
    assert "authorization" not in caplog.text.lower()
    assert "fixture://web-tests" not in caplog.text


def test_unexpected_errors_return_generic_message_and_request_id(
    analytics_service, caplog
) -> None:
    secret = "DO_NOT_EXPOSE_INTERNAL_EXCEPTION"
    app = create_app(settings=WebSettings(environment="test"), service=analytics_service)

    @app.get("/api/test-unexpected-error")
    def fail() -> None:
        raise RuntimeError(secret)

    caplog.set_level(logging.INFO, logger="transaction_intelligence.requests")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/test-unexpected-error")

    assert response.status_code == 500
    assert response.json()["detail"] == "unexpected server error"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert secret not in response.text
    assert secret not in caplog.text
    assert request_events(caplog)[-1]["error_category"] == "unexpected_error"


def test_unmatched_request_path_is_not_copied_into_logs(analytics_service, caplog) -> None:
    untrusted_path = "DO_NOT_LOG_UNTRUSTED_PATH_VALUE"
    app = create_app(settings=WebSettings(environment="test"), service=analytics_service)
    caplog.set_level(logging.INFO, logger="transaction_intelligence.requests")
    with TestClient(app) as client:
        response = client.get(f"/{untrusted_path}")

    assert response.status_code == 404
    assert request_events(caplog)[-1]["route"] == "<unmatched>"
    assert untrusted_path not in caplog.text


def test_unavailable_readiness_does_not_expose_configuration(monkeypatch, caplog) -> None:
    monkeypatch.setenv("TIP_DATA_SOURCE", "postgresql")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    caplog.set_level(logging.INFO, logger="transaction_intelligence.requests")
    with TestClient(create_app()) as client:
        live = client.get("/health/live")
        ready = client.get("/health/ready")
    assert live.status_code == 200
    assert ready.status_code == 503
    assert ready.json()["status"] == "unavailable"
    assert ready.json()["request_id"] == ready.headers["x-request-id"]
    assert "DATABASE_URL" not in ready.text
    assert "postgresql://" not in ready.text
    assert request_events(caplog)[-1]["error_category"] == "data_source_unavailable"
