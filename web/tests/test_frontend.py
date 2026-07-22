"""Static dashboard and degraded-state smoke coverage."""

from __future__ import annotations

from fastapi.testclient import TestClient

from web.app import create_app
from web.config import WebSettings
from web.service import AnalyticsService, WebDataError


def test_dashboard_route_renders_required_sections(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Portfolio pulse" in response.text
    assert "Approved activity over time" in response.text
    assert "Explainable anomaly signals" in response.text
    assert "not fraud conclusions" in response.text.lower()


def test_dashboard_contains_accessible_filter_labels_and_landmarks(client) -> None:
    html = client.get("/").text
    for label in (
        'label for="start-date"',
        'label for="end-date"',
        'label for="status-filter"',
        'label for="province-filter"',
        'label for="anomaly-filter"',
        'label for="severity-filter"',
    ):
        assert label in html
    assert '<main id="dashboard-main"' in html
    assert 'role="status"' in html
    assert 'role="alert"' in html
    assert html.count('role="region"') == 2
    assert html.count('tabindex="0"') == 2


def test_dashboard_contains_loading_empty_and_error_states(client) -> None:
    html = client.get("/").text
    assert 'id="app-status"' in html
    assert 'id="empty-state"' in html
    assert 'id="error-state"' in html
    assert 'id="retry-button"' in html


def test_static_assets_are_served(client) -> None:
    css = client.get("/static/styles.css")
    javascript = client.get("/static/app.js")
    assert css.status_code == 200
    assert "@media (max-width: 470px)" in css.text
    assert javascript.status_code == 200
    assert "loadDashboard" in javascript.text


def test_dashboard_still_renders_when_source_is_unavailable(monkeypatch) -> None:
    def fail_to_load(_settings):
        raise WebDataError("configured source is unavailable")

    monkeypatch.setattr(AnalyticsService, "from_settings", fail_to_load)
    with TestClient(create_app(settings=WebSettings())) as degraded_client:
        assert degraded_client.get("/").status_code == 200
        health = degraded_client.get("/api/health")
        assert health.status_code == 503
        assert health.json()["status"] == "unavailable"
        assert "configured source" not in health.text


def test_openapi_documents_every_required_endpoint(client) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/health",
        "/health/live",
        "/health/ready",
        "/api/summary",
        "/api/customers",
        "/api/merchants",
        "/api/time-series",
        "/api/anomalies",
        "/api/anomalies/{anomaly_id}",
        "/api/filters",
        "/api/export/report.json",
        "/api/export/{report_name}.csv",
    ):
        assert path in paths
