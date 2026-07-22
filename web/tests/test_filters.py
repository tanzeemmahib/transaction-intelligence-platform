"""Filter validation and financial-semantics tests."""

from __future__ import annotations

from datetime import date

import pytest

from web.filters import (
    AnomalyFilters,
    FilterValidationError,
    TransactionFilters,
    filter_anomalies,
    filter_transactions,
)


def test_date_filters_are_inclusive_utc_dates(sample_transactions) -> None:
    selected = filter_transactions(
        sample_transactions,
        TransactionFilters(start_date=date(2025, 1, 2), end_date=date(2025, 1, 4)),
    )
    assert [item.transaction_id for item in selected] == [
        "TXN-TEST-0002",
        "TXN-TEST-0003",
        "TXN-TEST-0004",
    ]


def test_status_and_location_filters_compose(sample_transactions) -> None:
    selected = filter_transactions(
        sample_transactions,
        TransactionFilters(status="approved", city="Vancouver", province="BC"),
    )
    assert [item.transaction_id for item in selected] == [
        "TXN-TEST-0001",
        "TXN-TEST-0005",
    ]


def test_account_and_merchant_filters_allow_empty_results(sample_transactions) -> None:
    selected = filter_transactions(
        sample_transactions,
        TransactionFilters(account_id="ACC-NOT-PRESENT", merchant_id="MER-0001"),
    )
    assert selected == ()


@pytest.mark.parametrize(
    ("filters", "message"),
    [
        (TransactionFilters(start_date=date(2025, 2, 1), end_date=date(2025, 1, 1)), "start_date"),
        (TransactionFilters(status="failed"), "status"),
        (TransactionFilters(category="crypto"), "category"),
        (TransactionFilters(city="Vancouver", province="ON"), "city and province"),
        (TransactionFilters(account_id=" "), "account_id"),
    ],
)
def test_invalid_transaction_filters_are_rejected(filters, message) -> None:
    with pytest.raises(FilterValidationError, match=message):
        filters.validate()


def test_anomaly_filters_use_minimum_severity(analytics_service) -> None:
    anomalies = analytics_service.report().anomalies
    high_only = filter_anomalies(anomalies, AnomalyFilters(minimum_severity="high"))
    assert all(item.severity == "high" for item in high_only)


@pytest.mark.parametrize(
    "filters",
    [
        AnomalyFilters(anomaly_type="unversioned_guess"),
        AnomalyFilters(minimum_severity="critical"),
    ],
)
def test_invalid_anomaly_filters_are_rejected(filters) -> None:
    with pytest.raises(FilterValidationError):
        filters.validate()
