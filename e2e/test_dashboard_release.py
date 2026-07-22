"""Recruiter-facing browser flow against a real local server and seed-42 CSV."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.e2e


def test_dashboard_metrics_filter_reset_and_empty_state(page, live_demo_url) -> None:
    page.goto(live_demo_url)
    page.get_by_role("heading", name="See the signal. Inspect the evidence.").wait_for()
    page.locator("#metric-approved-value").filter(has_text="$119,326.11 CAD").wait_for()
    assert page.locator("#metric-approved-value").inner_text() == "$119,326.11 CAD"
    assert page.locator("#metric-total").inner_text() == "1,000"
    assert page.locator("#metric-approved").inner_text() == "886"

    page.get_by_label("Transaction status").select_option("approved")
    page.get_by_role("button", name="Apply filters").click()
    page.locator("#app-status").filter(has_text="886 transactions").wait_for()
    assert page.locator("#metric-total").inner_text() == "886"
    assert "100.00%" in page.locator("#metric-approval-rate").inner_text()

    page.get_by_role("button", name="Reset filters").click()
    page.locator("#app-status").filter(has_text="1,000 transactions").wait_for()
    assert page.locator("#metric-total").inner_text() == "1,000"
    assert page.url == f"{live_demo_url}/"

    page.get_by_label("Start date").fill("2024-01-02")
    page.get_by_label("End date").fill("2024-01-02")
    page.get_by_role("button", name="Apply filters").click()
    page.locator("#empty-state").wait_for(state="visible")
    assert page.locator("#dashboard-content").is_hidden()
    assert "No records match" in page.locator("#app-status").inner_text()


def test_anomaly_evidence_expands_and_report_downloads(page, live_demo_url) -> None:
    page.goto(live_demo_url)
    page.locator(".anomaly-card").first.wait_for()
    details = page.locator(".anomaly-card details").first
    assert not details.get_attribute("open")
    details.locator("summary").click()
    assert details.get_attribute("open") is not None
    assert details.locator(".evidence-grid").is_visible()

    with page.expect_download() as download_info:
        page.locator("#export-json").click()
    download = download_info.value
    assert download.suggested_filename == "report.json"
    assert download.path().stat().st_size > 1_000


@pytest.mark.parametrize("width", [320, 375, 768])
def test_dashboard_has_no_page_level_mobile_overflow(page, live_demo_url, width) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(live_demo_url)
    page.locator("#dashboard-content").wait_for(state="visible")
    dimensions = page.evaluate(
        "() => ({ viewport: window.innerWidth, content: document.documentElement.scrollWidth })"
    )
    assert dimensions["content"] <= dimensions["viewport"]


def test_frontend_presents_api_failure_without_internal_details(page, live_demo_url) -> None:
    page.route(
        "**/api/summary**",
        lambda route: route.fulfill(
            status=503,
            content_type="application/json",
            body='{"detail":"analytics source is unavailable"}',
        ),
    )
    page.goto(live_demo_url)
    page.locator("#error-state").wait_for(state="visible")
    error_text = page.locator("#error-state").inner_text()
    assert "analytics source is unavailable" in error_text
    assert "Traceback" not in error_text
    assert page.locator("#dashboard-content").is_hidden()
