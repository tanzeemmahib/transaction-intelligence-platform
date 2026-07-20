"""Per-account metric and tie-breaking tests."""

from __future__ import annotations

from decimal import Decimal

from analytics.customer_analytics import customer_metrics
from analytics.tests.factories import make_transaction


def test_customer_with_no_successful_purchases_has_absent_purchase_statistics() -> None:
    metrics = customer_metrics(
        (
            make_transaction(1, status="declined"),
            make_transaction(2, status="pending"),
        )
    )[0]
    assert metrics.successful_transaction_count == 0
    assert metrics.average_successful_purchase_cents is None
    assert metrics.median_successful_purchase_cents is None
    assert metrics.favorite_merchant_location is None
    assert metrics.favorite_merchant_category is None


def test_customer_successful_spend_and_purchase_range() -> None:
    metrics = customer_metrics(
        (
            make_transaction(1, amount_cents=100),
            make_transaction(2, amount_cents=300),
            make_transaction(3, amount_cents=900, status="declined"),
        )
    )[0]
    assert metrics.total_successful_spend_cents == 400
    assert metrics.average_successful_purchase_cents == Decimal("200.00")
    assert metrics.median_successful_purchase_cents == Decimal("200.00")
    assert metrics.smallest_successful_purchase_cents == 100
    assert metrics.largest_successful_purchase_cents == 300


def test_favorite_merchant_prefers_highest_successful_count() -> None:
    records = (
        make_transaction(1, merchant_id="MER-0001", city="Vancouver", amount_cents=100),
        make_transaction(2, merchant_id="MER-0001", city="Vancouver", amount_cents=100),
        make_transaction(3, merchant_id="MER-0002", city="Toronto", amount_cents=10_000),
    )
    favorite = customer_metrics(records)[0].favorite_merchant_location
    assert favorite is not None
    assert favorite.label == "MER-0001|Vancouver|BC"


def test_favorite_merchant_uses_amount_then_lexical_tie_breaking() -> None:
    amount_winner = customer_metrics(
        (
            make_transaction(1, merchant_id="MER-0001", city="Vancouver", amount_cents=100),
            make_transaction(2, merchant_id="MER-0002", city="Toronto", amount_cents=200),
        )
    )[0]
    assert amount_winner.favorite_merchant_location.label == "MER-0002|Toronto|ON"

    lexical_winner = customer_metrics(
        (
            make_transaction(3, merchant_id="MER-0002", city="Toronto", amount_cents=100),
            make_transaction(4, merchant_id="MER-0001", city="Vancouver", amount_cents=100),
        )
    )[0]
    assert lexical_winner.favorite_merchant_location.label == "MER-0001|Vancouver|BC"


def test_favorite_category_uses_same_count_amount_lexical_rule() -> None:
    records = (
        make_transaction(1, category="retail", amount_cents=100),
        make_transaction(2, category="groceries", amount_cents=100),
    )
    assert customer_metrics(records)[0].favorite_merchant_category == "groceries"


def test_online_share_includes_mobile_and_in_person_is_in_store() -> None:
    metrics = customer_metrics(
        (
            make_transaction(1, channel="online"),
            make_transaction(2, channel="mobile", payment_method="digital_wallet"),
            make_transaction(3, channel="in_store"),
            make_transaction(4, channel="in_store"),
        )
    )[0]
    assert metrics.online_transaction_count == 2
    assert metrics.in_person_transaction_count == 2
    assert metrics.online_share == Decimal("0.5000")


def test_declines_failures_and_refunds_follow_current_status_model() -> None:
    metrics = customer_metrics(
        (
            make_transaction(1),
            make_transaction(2, status="declined"),
            make_transaction(3, status="reversed", amount_cents=750),
            make_transaction(4, status="pending"),
        )
    )[0]
    assert metrics.successful_transaction_rate == Decimal("0.2500")
    assert metrics.decline_count == 1
    assert metrics.failed_count == 1
    assert metrics.decline_rate == Decimal("0.2500")
    assert metrics.refund_count == 1
    assert metrics.refunded_amount_cents == 750


def test_customers_are_sorted_and_period_covers_all_statuses() -> None:
    later = make_transaction(2, account_id="ACC-Z", status="declined")
    earlier = make_transaction(1, account_id="ACC-A")
    metrics = customer_metrics((later, earlier))
    assert [item.account_id for item in metrics] == ["ACC-A", "ACC-Z"]
    assert metrics[1].first_transaction_timestamp == later.occurred_at_utc
