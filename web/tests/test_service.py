"""Snapshot caching, source loading, and parity tests."""

from __future__ import annotations

from datetime import date
from datetime import datetime
from pathlib import Path

import pytest

from analytics.database_repository import AnalyticsRepositoryError
from analytics.metrics import summary_metrics
from backend.app.transaction_generator import write_transactions_csv
from database.config import DatabaseConfigurationError
from web.config import WebSettings
from web.filters import TransactionFilters
from web.service import AnalyticsService, WebDataError


def test_service_report_matches_direct_analytics_call(
    analytics_service, sample_transactions
) -> None:
    report = analytics_service.report()
    assert report.summary == summary_metrics(sample_transactions)


def test_filtering_preserves_approved_financial_semantics(analytics_service) -> None:
    report = analytics_service.report(TransactionFilters(status="declined"))
    assert report.summary.transaction_count == 1
    assert report.summary.all_amount_cents == 9_000
    assert report.summary.successful_transaction_count == 0
    assert report.summary.successful_amount_cents == 0


def test_cache_reuses_equal_filters_and_separates_different_filters(
    analytics_service,
) -> None:
    first = analytics_service.report(TransactionFilters(status="approved"))
    second = analytics_service.report(TransactionFilters(status="approved"))
    third = analytics_service.report(TransactionFilters(start_date=date(2025, 1, 2)))
    assert first is second
    assert third is not first
    assert analytics_service.cache_entries == 2


def test_service_preserves_composite_merchant_identity(analytics_service) -> None:
    locations = {
        metric.merchant_location.label
        for metric in analytics_service.report().merchant_metrics
        if metric.merchant_location.merchant_id == "MER-0001"
    }
    assert locations == {"MER-0001|Toronto|ON", "MER-0001|Vancouver|BC"}


def test_csv_settings_load_existing_generator_output(tmp_path) -> None:
    path = write_transactions_csv(tmp_path / "source.csv", count=20, seed=42)
    settings = WebSettings.from_environment({}, csv_path=path)
    service = AnalyticsService.from_settings(settings)
    assert service.source_type == "csv"
    assert service.source_identifier.endswith("source.csv")
    assert not Path(service.source_identifier).is_absolute()
    assert service.transaction_count == 20


def test_postgresql_selection_never_silently_falls_back_to_csv() -> None:
    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL"):
        WebSettings.from_environment({"TIP_DATA_SOURCE": "postgresql"})


def test_database_repository_error_does_not_expose_credentials(monkeypatch) -> None:
    secret = "DO_NOT_EXPOSE_THIS_PASSWORD"

    class BrokenRepository:
        source_type = "postgresql"
        source_identifier = "postgresql://***@localhost/test"

        def load_transactions(self):
            raise AnalyticsRepositoryError(secret)

    monkeypatch.setattr(WebSettings, "build_repository", lambda self: BrokenRepository())
    settings = WebSettings(
        source_type="postgresql",
        database_url=f"postgresql://user:{secret}@localhost/test",  # HYGIENE_TEST_FIXTURE
    )
    with pytest.raises(WebDataError) as error_info:
        AnalyticsService.from_settings(settings)
    assert secret not in str(error_info.value)


def test_missing_csv_has_clear_error(tmp_path) -> None:
    settings = WebSettings(source_type="csv", csv_path=tmp_path / "missing.csv")
    with pytest.raises(WebDataError, match="CSV analytics source"):
        AnalyticsService.from_settings(settings)


def test_service_requires_timezone_aware_snapshot_time(sample_transactions) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        AnalyticsService(
            sample_transactions,
            source_type="fixture",
            source_identifier="fixture://naive-time",
            generated_at_utc=datetime(2026, 1, 1),
        )
