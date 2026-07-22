"""HTTP security headers, bounds, origin, host, and rate-limit tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from web.app import create_app
from web.config import WebSettings


def secured_client(analytics_service, **overrides) -> TestClient:
    settings = WebSettings(
        environment="test",
        rate_limit_requests=overrides.pop("rate_limit_requests", 50),
        export_rate_limit_requests=overrides.pop("export_rate_limit_requests", 10),
        **overrides,
    )
    return TestClient(create_app(settings=settings, service=analytics_service))


def test_security_headers_are_present_on_html_api_and_errors(analytics_service) -> None:
    with secured_client(analytics_service) as client:
        for response in (
            client.get("/"),
            client.get("/api/summary"),
            client.get("/api/summary", params={"status": "invalid"}),
        ):
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["x-frame-options"] == "DENY"
            assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
            assert response.headers["referrer-policy"] == "no-referrer"
            assert response.headers["x-request-id"]


def test_production_adds_hsts_and_disables_interactive_docs(analytics_service) -> None:
    settings = WebSettings(
        environment="production",
        allowed_hosts=("portfolio.example",),
    )
    with TestClient(create_app(settings=settings, service=analytics_service)) as client:
        headers = {"host": "portfolio.example"}
        response = client.get("/health/live", headers=headers)
        assert response.status_code == 200
        assert "max-age=31536000" in response.headers["strict-transport-security"]
        assert client.get("/docs", headers=headers).status_code == 404
        assert client.get("/openapi.json", headers=headers).status_code == 404


def test_trusted_host_rejects_unknown_host(analytics_service) -> None:
    settings = WebSettings(environment="test", allowed_hosts=("portfolio.example",))
    with TestClient(create_app(settings=settings, service=analytics_service)) as client:
        response = client.get("/", headers={"host": "attacker.example"})
        assert response.status_code == 400
        assert response.headers["x-frame-options"] == "DENY"


def test_cors_allows_only_configured_origin(analytics_service) -> None:
    with secured_client(
        analytics_service,
        cors_origins=("https://portfolio.example",),
    ) as client:
        allowed = client.get(
            "/api/summary",
            headers={"origin": "https://portfolio.example"},
        )
        denied = client.get(
            "/api/summary",
            headers={"origin": "https://attacker.example"},
        )
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "https://portfolio.example"
        assert denied.status_code == 403
        assert "access-control-allow-origin" not in denied.headers


def test_production_rejects_insecure_or_malformed_same_host_origins(
    analytics_service,
) -> None:
    settings = WebSettings(
        environment="production",
        allowed_hosts=("portfolio.example",),
    )
    with TestClient(create_app(settings=settings, service=analytics_service)) as client:
        headers = {"host": "portfolio.example"}
        insecure = client.get(
            "/api/summary",
            headers={**headers, "origin": "http://portfolio.example"},
        )
        malformed = client.get(
            "/api/summary",
            headers={**headers, "origin": "https://portfolio.example/not-an-origin"},
        )
        assert insecure.status_code == 403
        assert malformed.status_code == 403


def test_rate_limits_general_and_export_requests_separately(analytics_service) -> None:
    with secured_client(
        analytics_service,
        rate_limit_requests=2,
        export_rate_limit_requests=1,
    ) as client:
        assert client.get("/api/summary").status_code == 200
        second = client.get("/api/summary")
        assert second.status_code == 200
        assert second.headers["x-ratelimit-remaining"] == "0"
        limited = client.get("/api/summary")
        assert limited.status_code == 429
        assert limited.headers["retry-after"]

        assert client.get("/api/export/summary.csv").status_code == 200
        assert client.get("/api/export/summary.csv").status_code == 429


def test_request_ids_are_validated_and_returned(analytics_service) -> None:
    with secured_client(analytics_service) as client:
        accepted = client.get(
            "/api/summary", headers={"x-request-id": "portfolio-request-123"}
        )
        replaced = client.get("/api/summary", headers={"x-request-id": "bad id"})
        assert accepted.headers["x-request-id"] == "portfolio-request-123"
        assert replaced.headers["x-request-id"] != "bad id"
        assert len(replaced.headers["x-request-id"]) == 32


def test_query_body_and_method_bounds_are_enforced(analytics_service) -> None:
    with secured_client(
        analytics_service,
        max_query_string_bytes=256,
        max_request_body_bytes=8,
    ) as client:
        assert client.get("/api/summary?account_id=" + "A" * 300).status_code == 414
        assert client.request("GET", "/api/summary", content=b"123456789").status_code == 413
        streamed = client.get(
            "/api/summary",
            headers={"transfer-encoding": "chunked"},
        )
        assert streamed.status_code == 400
        assert client.post("/api/summary").status_code == 405


def test_export_response_limit_fails_safely(analytics_service) -> None:
    with secured_client(analytics_service, max_export_bytes=1_024) as client:
        response = client.get("/api/export/report.json")
        assert response.status_code == 413
        assert response.json()["detail"] == "report exceeds the public demo export limit"
        assert "Traceback" not in response.text


def test_liveness_and_readiness_have_distinct_semantics(analytics_service) -> None:
    with secured_client(analytics_service) as client:
        assert client.get("/health/live").json()["status"] == "alive"
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json() == {
            "status": "ready",
            "version": "1.1.0",
            "build": "local",
            "source_type": "fixture",
        }
        assert "source_identifier" not in ready.text
        assert "cache" not in ready.text
