"""Small deterministic web fixtures with no live database dependency."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from analytics.tests.factories import make_transaction
from web.app import create_app
from web.service import AnalyticsService


FIXED_WEB_TIME = datetime(2026, 7, 22, 12, tzinfo=UTC)


@pytest.fixture()
def sample_transactions():
    start = datetime(2025, 1, 1, 10, tzinfo=UTC)
    return (
        make_transaction(
            1,
            account_id="ACC-A",
            amount_cents=1_000,
            city="Vancouver",
            occurred_at_utc=start,
        ),
        make_transaction(
            2,
            account_id="ACC-A",
            amount_cents=9_000,
            status="declined",
            city="Toronto",
            occurred_at_utc=start + timedelta(days=1),
        ),
        make_transaction(
            3,
            account_id="ACC-A",
            amount_cents=500,
            status="reversed",
            city="Vancouver",
            occurred_at_utc=start + timedelta(days=2),
        ),
        make_transaction(
            4,
            account_id="ACC-B",
            amount_cents=60_000,
            merchant_id="MER-0001",
            city="Toronto",
            occurred_at_utc=start + timedelta(days=3),
        ),
        make_transaction(
            5,
            account_id="ACC-B",
            amount_cents=2_000,
            merchant_id="MER-0001",
            city="Vancouver",
            occurred_at_utc=start + timedelta(days=4),
        ),
    )


@pytest.fixture()
def analytics_service(sample_transactions):
    return AnalyticsService(
        sample_transactions,
        source_type="fixture",
        source_identifier="fixture://web-tests",
        generated_at_utc=FIXED_WEB_TIME,
        cache_size=4,
    )


@pytest.fixture()
def client(analytics_service):
    with TestClient(create_app(service=analytics_service)) as test_client:
        yield test_client
