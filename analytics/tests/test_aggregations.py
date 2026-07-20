"""Grouped metrics tests."""

from __future__ import annotations

from analytics.aggregations import (
    all_grouped_metrics,
    group_by_channel,
    group_by_merchant_location,
    group_by_status,
)
from analytics.tests.factories import make_transaction


def test_grouping_output_is_deterministically_sorted() -> None:
    records = (
        make_transaction(1, status="reversed"),
        make_transaction(2, status="approved"),
        make_transaction(3, status="declined"),
    )
    assert [item.key for item in group_by_status(reversed(records))] == [
        "approved",
        "declined",
        "reversed",
    ]


def test_grouped_metrics_separate_activity_from_approved_value() -> None:
    metrics = group_by_status(
        (make_transaction(1, amount_cents=100), make_transaction(2, amount_cents=900, status="declined"))
    )
    approved, declined = metrics
    assert approved.successful_amount_cents == 100
    assert declined.all_amount_cents == 900
    assert declined.successful_amount_cents == 0


def test_merchant_grouping_preserves_distinct_locations() -> None:
    records = (
        make_transaction(1, merchant_id="MER-0001", city="Vancouver"),
        make_transaction(2, merchant_id="MER-0001", city="Toronto"),
    )
    metrics = group_by_merchant_location(records)
    assert len(metrics) == 2
    assert {item.key for item in metrics} == {
        "MER-0001|Vancouver|BC",
        "MER-0001|Toronto|ON",
    }


def test_channel_grouping_includes_mobile_online_and_in_store() -> None:
    records = (
        make_transaction(1, channel="online"),
        make_transaction(2, channel="mobile", payment_method="digital_wallet"),
        make_transaction(3, channel="in_store"),
    )
    assert [item.key for item in group_by_channel(records)] == ["in_store", "mobile", "online"]


def test_all_grouped_metrics_has_stable_group_order() -> None:
    groups = all_grouped_metrics((make_transaction(1),))
    assert [group.name for group in groups] == [
        "status",
        "payment_method",
        "channel",
        "merchant_location",
        "merchant_category",
        "province",
        "city",
    ]
