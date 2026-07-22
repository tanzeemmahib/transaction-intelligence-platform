"""API contracts, pagination, filtering, and deterministic exports."""

from __future__ import annotations

import csv
import io
import json

from fastapi.testclient import TestClient

from backend.app.transaction_generator import write_transactions_csv
from web.app import create_app
from web.config import WebSettings


def test_health_endpoint_reports_loaded_snapshot(client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "version": "1.1.0",
        "build": "local",
        "source_type": "fixture",
    }


def test_summary_matches_expected_domain_values(client) -> None:
    payload = client.get("/api/summary").json()
    assert payload["transaction_count"] == 5
    assert payload["all_amount_cents"] == 72_500
    assert payload["approved_transaction_count"] == 3
    assert payload["approved_amount_cents"] == 63_000
    assert payload["approval_rate"] == "0.6000"
    assert payload["reversal_count"] == 1
    assert payload["reversed_amount_cents"] == 500


def test_summary_filter_excludes_nonapproved_value(client) -> None:
    payload = client.get("/api/summary", params={"status": "approved"}).json()
    assert payload["transaction_count"] == 3
    assert payload["all_amount_cents"] == 63_000
    assert payload["approved_amount_cents"] == 63_000
    assert payload["approval_rate"] == "1.0000"


def test_date_and_category_filters(client) -> None:
    response = client.get(
        "/api/summary",
        params={"start_date": "2025-01-02", "end_date": "2025-01-03", "category": "groceries"},
    )
    assert response.status_code == 200
    assert response.json()["transaction_count"] == 2


def test_invalid_date_range_is_sanitized(client) -> None:
    response = client.get(
        "/api/summary",
        params={"start_date": "2025-02-01", "end_date": "2025-01-01"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "start_date must be on or before end_date"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert "Traceback" not in response.text


def test_malformed_date_has_sanitized_validation_response(client) -> None:
    response = client.get("/api/summary", params={"start_date": "not-a-date"})
    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid request parameters"
    assert "not-a-date" not in response.text


def test_invalid_status_category_and_severity_are_rejected(client) -> None:
    assert client.get("/api/summary", params={"status": "failed"}).status_code == 400
    assert client.get("/api/summary", params={"category": "crypto"}).status_code == 400
    assert (
        client.get("/api/anomalies", params={"minimum_severity": "critical"}).status_code
        == 400
    )


def test_customer_pagination_and_sort_are_deterministic(client) -> None:
    first = client.get(
        "/api/customers",
        params={"page": 1, "page_size": 1, "sort": "successful_spend"},
    ).json()
    second = client.get(
        "/api/customers",
        params={"page": 2, "page_size": 1, "sort": "successful_spend"},
    ).json()
    assert first["items"][0]["account_id"] == "ACC-B"
    assert second["items"][0]["account_id"] == "ACC-A"
    assert first["page"] == {"page": 1, "page_size": 1, "total_items": 2, "total_pages": 2}


def test_page_size_maximum_is_enforced(client) -> None:
    response = client.get("/api/customers", params={"page_size": 101})
    assert response.status_code == 422


def test_merchants_preserve_composite_location(client) -> None:
    payload = client.get("/api/merchants", params={"page_size": 100}).json()
    locations = {
        item["merchant_location"]
        for item in payload["items"]
        if item["merchant_id"] == "MER-0001"
    }
    assert locations == {"MER-0001|Toronto|ON", "MER-0001|Vancouver|BC"}


def test_decimal_values_serialize_as_strings(client) -> None:
    customer = client.get("/api/customers", params={"page_size": 1}).json()["items"][0]
    assert isinstance(customer["approval_rate"], str)
    assert isinstance(customer["average_approved_purchase_cents"], str)


def test_anomalies_are_deterministic_and_detail_is_available(client) -> None:
    first = client.get("/api/anomalies", params={"page_size": 100})
    second = client.get("/api/anomalies", params={"page_size": 100})
    assert first.content == second.content
    anomaly_id = first.json()["items"][0]["anomaly_id"]
    detail = client.get(f"/api/anomalies/{anomaly_id}")
    assert detail.status_code == 200
    assert detail.json()["anomaly_id"] == anomaly_id


def test_unknown_anomaly_and_export_return_404(client) -> None:
    assert client.get("/api/anomalies/ANO-NOT-PRESENT").status_code == 404
    assert client.get("/api/export/not_a_report.csv").status_code == 404


def test_time_series_is_zero_filled_and_utc(client) -> None:
    payload = client.get("/api/time-series").json()
    assert payload["reporting_timezone"] == "UTC"
    assert len(payload["daily"]) == 5
    assert payload["daily"][0]["period_start"] == "2025-01-01"


def test_filter_options_are_sorted_and_bounded(client) -> None:
    payload = client.get("/api/filters").json()
    assert payload["statuses"] == sorted(payload["statuses"])
    assert payload["cities"] == sorted(payload["cities"])
    assert payload["minimum_date"] == "2025-01-01"
    assert payload["maximum_date"] == "2025-01-05"


def test_json_export_is_byte_deterministic(client) -> None:
    first = client.get("/api/export/report.json", params={"status": "approved"})
    second = client.get("/api/export/report.json", params={"status": "approved"})
    assert first.status_code == 200
    assert first.content == second.content
    assert json.loads(first.text)["summary"]["successful_amount_cents"] == 63_000
    assert "attachment" in first.headers["content-disposition"]


def test_csv_export_is_parseable_and_filtered(client) -> None:
    response = client.get("/api/export/anomalies.csv", params={"minimum_severity": "high"})
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert all(row["severity"] == "high" for row in rows)


def test_api_runs_in_csv_repository_mode(tmp_path) -> None:
    csv_path = write_transactions_csv(tmp_path / "api-source.csv", count=25, seed=42)
    settings = WebSettings.from_environment({}, csv_path=csv_path)
    with TestClient(create_app(settings=settings)) as csv_client:
        response = csv_client.get("/api/summary")
        assert response.status_code == 200
        assert response.json()["transaction_count"] == 25
        assert response.json()["source_type"] == "csv"


def test_postgresql_configuration_error_is_exposed_without_csv_fallback(
    monkeypatch,
) -> None:
    monkeypatch.setenv("TIP_DATA_SOURCE", "postgresql")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(create_app()) as unavailable_client:
        response = unavailable_client.get("/api/health")
        assert response.status_code == 503
        assert response.json()["status"] == "unavailable"
        assert "DATABASE_URL" not in response.text
        assert "csv" not in response.text.lower()
