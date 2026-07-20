"""Positive, negative, boundary, leakage, and de-duplication rule tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from analytics.anomalies import (
    city_distance_km,
    detect_account_spending_spikes,
    detect_anomalies,
    detect_decline_bursts,
    detect_duplicate_looking_transactions,
    detect_high_refund_frequency,
    detect_improbable_location_movement,
    detect_large_transactions,
    detect_merchant_outliers,
    detect_rapid_purchases,
    severity_from_ratio,
)
from analytics.config import AnalyticsConfig
from analytics.tests.factories import make_transaction


def evidence_dict(anomaly) -> dict[str, str | int]:
    return {item.key: item.value for item in anomaly.evidence}


def test_severity_boundaries_are_measurable_and_deterministic() -> None:
    assert severity_from_ratio(Decimal("100"), Decimal("100")) == "low"
    assert severity_from_ratio(Decimal("149"), Decimal("100")) == "low"
    assert severity_from_ratio(Decimal("150"), Decimal("100")) == "medium"
    assert severity_from_ratio(Decimal("200"), Decimal("100")) == "high"


def test_large_transaction_positive_and_negative_cases() -> None:
    config = AnalyticsConfig(large_transaction_threshold_cents=5_000)
    anomalies = detect_large_transactions(
        (
            make_transaction(1, amount_cents=4_999),
            make_transaction(2, amount_cents=5_000),
            make_transaction(3, amount_cents=20_000, status="declined"),
        ),
        config,
    )
    assert len(anomalies) == 1
    assert anomalies[0].transaction_id == "TXN-TEST-0002"
    assert evidence_dict(anomalies[0])["threshold_cents"] == 5_000


def test_spending_spike_requires_minimum_prior_history() -> None:
    config = AnalyticsConfig(spending_spike_min_history=5)
    records = tuple(make_transaction(index, amount_cents=1_000) for index in range(1, 5)) + (
        make_transaction(5, amount_cents=50_000),
    )
    assert detect_account_spending_spikes(records, config) == ()


def test_spending_spike_handles_zero_variance_and_includes_baseline_evidence() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    history = tuple(
        make_transaction(index, amount_cents=1_000, occurred_at_utc=start + timedelta(hours=index))
        for index in range(1, 6)
    )
    spike = make_transaction(6, amount_cents=12_000, occurred_at_utc=start + timedelta(hours=6))
    anomalies = detect_account_spending_spikes((*history, spike), AnalyticsConfig())
    assert len(anomalies) == 1
    evidence = evidence_dict(anomalies[0])
    assert evidence["baseline_mad_cents"] == "0.00"
    assert evidence["prior_successful_count"] == 5
    assert evidence["threshold_cents"] == "11000.00"


def test_spending_spike_has_no_future_data_leakage() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    early_large = make_transaction(1, amount_cents=50_000, occurred_at_utc=start)
    later_history = tuple(
        make_transaction(index + 1, amount_cents=1_000, occurred_at_utc=start + timedelta(hours=index))
        for index in range(1, 7)
    )
    anomalies = detect_account_spending_spikes((early_large, *later_history), AnalyticsConfig())
    assert all(item.transaction_id != early_large.transaction_id for item in anomalies)


def test_simultaneous_transactions_do_not_baseline_each_other() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    history = tuple(
        make_transaction(index, amount_cents=1_000, occurred_at_utc=start + timedelta(hours=index))
        for index in range(1, 6)
    )
    same_time = start + timedelta(hours=6)
    records = (
        *history,
        make_transaction(6, amount_cents=12_000, occurred_at_utc=same_time),
        make_transaction(7, amount_cents=12_000, occurred_at_utc=same_time),
    )
    assert len(detect_account_spending_spikes(records, AnalyticsConfig())) == 2


def test_decline_burst_emits_once_per_active_rolling_burst() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = tuple(
        make_transaction(
            index,
            status="declined",
            occurred_at_utc=start + timedelta(minutes=index),
        )
        for index in range(1, 5)
    )
    anomalies = detect_decline_bursts(records, AnalyticsConfig())
    assert len(anomalies) == 1
    assert evidence_dict(anomalies[0])["decline_count"] == 3


def test_decline_burst_resets_after_window_and_negative_case() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = (
        make_transaction(1, status="declined", occurred_at_utc=start),
        make_transaction(2, status="declined", occurred_at_utc=start + timedelta(minutes=1)),
        make_transaction(3, status="declined", occurred_at_utc=start + timedelta(minutes=20)),
        make_transaction(4, status="declined", occurred_at_utc=start + timedelta(minutes=21)),
        make_transaction(5, status="declined", occurred_at_utc=start + timedelta(minutes=22)),
    )
    anomalies = detect_decline_bursts(records, AnalyticsConfig())
    assert len(anomalies) == 1
    assert anomalies[0].transaction_id == "TXN-TEST-0005"


def test_high_refund_frequency_flags_account_and_merchant_only_after_minimums() -> None:
    records = tuple(
        make_transaction(index, status="reversed" if index <= 3 else "approved")
        for index in range(1, 11)
    )
    anomalies = detect_high_refund_frequency(records, AnalyticsConfig())
    assert [item.anomaly_type for item in anomalies] == [
        "high_refund_frequency_account",
        "high_refund_frequency_merchant",
    ]
    assert all(evidence_dict(item)["refund_rate"] == "0.30" for item in anomalies)


def test_high_refund_frequency_does_not_flag_tiny_sample() -> None:
    records = (
        make_transaction(1, status="reversed"),
        make_transaction(2, status="approved"),
    )
    assert detect_high_refund_frequency(records, AnalyticsConfig()) == ()


def test_rapid_purchase_burst_is_grouped_not_pairwise() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = tuple(
        make_transaction(index, occurred_at_utc=start + timedelta(seconds=index * 30))
        for index in range(1, 6)
    )
    anomalies = detect_rapid_purchases(records, AnalyticsConfig())
    assert len(anomalies) == 1
    assert evidence_dict(anomalies[0])["successful_count"] == 3


def test_rapid_purchase_negative_case_outside_window() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = tuple(
        make_transaction(index, occurred_at_utc=start + timedelta(minutes=index * 10))
        for index in range(1, 4)
    )
    assert detect_rapid_purchases(records, AnalyticsConfig()) == ()


def test_city_distance_is_symmetric_and_zero_for_same_city() -> None:
    assert city_distance_km("Vancouver", "Vancouver") == Decimal("0.0")
    assert city_distance_km("Vancouver", "Toronto") == city_distance_km("Toronto", "Vancouver")
    assert city_distance_km("Vancouver", "Toronto") > Decimal("3_000")


def test_impossible_travel_positive_case_contains_explainable_evidence() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = (
        make_transaction(1, city="Vancouver", occurred_at_utc=start),
        make_transaction(2, city="Toronto", occurred_at_utc=start + timedelta(hours=1)),
    )
    anomalies = detect_improbable_location_movement(records, AnalyticsConfig())
    assert len(anomalies) == 1
    evidence = evidence_dict(anomalies[0])
    assert evidence["from_city"] == "Vancouver"
    assert evidence["to_city"] == "Toronto"
    assert Decimal(str(evidence["implied_speed_kmh"])) > Decimal("900")


def test_impossible_travel_skips_same_city_and_plausible_speed() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    same_city = (
        make_transaction(1, city="Vancouver", occurred_at_utc=start),
        make_transaction(2, city="Vancouver", occurred_at_utc=start + timedelta(minutes=1)),
    )
    slow_trip = (
        make_transaction(3, city="Vancouver", occurred_at_utc=start),
        make_transaction(4, city="Toronto", occurred_at_utc=start + timedelta(hours=10)),
    )
    assert detect_improbable_location_movement(same_city, AnalyticsConfig()) == ()
    assert detect_improbable_location_movement(slow_trip, AnalyticsConfig()) == ()


def merchant_outlier_fixture() -> tuple:
    cities = ("Vancouver", "Victoria", "Calgary", "Toronto", "Halifax", "Montreal", "Vancouver")
    records = []
    index = 1
    for merchant_number, city in enumerate(cities, start=1):
        amount = 10_000 if merchant_number == 7 else 1_000
        merchant_id = f"MER-OUT-{merchant_number}"
        for _ in range(5):
            records.append(
                make_transaction(index, merchant_id=merchant_id, city=city, amount_cents=amount)
            )
            index += 1
    return tuple(records)


def test_merchant_outlier_positive_case_uses_same_category_peers() -> None:
    config = AnalyticsConfig(
        merchant_outlier_minimum_successful_count=5,
        merchant_outlier_minimum_peer_count=5,
    )
    anomalies = detect_merchant_outliers(merchant_outlier_fixture(), config)
    assert len(anomalies) == 1
    assert anomalies[0].merchant_location.merchant_id == "MER-OUT-7"
    assert "average_successful_amount" in str(evidence_dict(anomalies[0])["indicators"])


def test_merchant_outlier_requires_sufficient_peer_population() -> None:
    records = tuple(make_transaction(index, amount_cents=50_000) for index in range(1, 6))
    assert detect_merchant_outliers(records, AnalyticsConfig()) == ()


def test_duplicate_looking_transactions_are_grouped_with_different_ids() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = (
        make_transaction(1, amount_cents=1_234, occurred_at_utc=start),
        make_transaction(2, amount_cents=1_234, occurred_at_utc=start + timedelta(seconds=60)),
        make_transaction(3, amount_cents=1_234, occurred_at_utc=start + timedelta(seconds=100)),
    )
    anomalies = detect_duplicate_looking_transactions(records, AnalyticsConfig())
    assert len(anomalies) == 1
    assert evidence_dict(anomalies[0])["matching_transaction_count"] == 3


def test_duplicate_looking_cluster_does_not_chain_beyond_full_interval() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = tuple(
        make_transaction(index, occurred_at_utc=start + timedelta(seconds=offset))
        for index, offset in ((1, 0), (2, 100), (3, 200))
    )
    anomalies = detect_duplicate_looking_transactions(records, AnalyticsConfig())
    assert len(anomalies) == 1
    assert evidence_dict(anomalies[0])["matching_transaction_count"] == 2


def test_exact_repeated_transaction_id_is_not_duplicate_looking_rule() -> None:
    record = make_transaction(1)
    assert detect_duplicate_looking_transactions((record, record), AnalyticsConfig()) == ()


def test_duplicate_negative_cases_differ_in_amount_or_time() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    records = (
        make_transaction(1, amount_cents=100, occurred_at_utc=start),
        make_transaction(2, amount_cents=200, occurred_at_utc=start + timedelta(seconds=1)),
        make_transaction(3, amount_cents=100, occurred_at_utc=start + timedelta(minutes=10)),
    )
    assert detect_duplicate_looking_transactions(records, AnalyticsConfig()) == ()


def test_full_anomaly_output_and_ids_are_stable_for_reordered_input() -> None:
    config = AnalyticsConfig(large_transaction_threshold_cents=5_000)
    records = (
        make_transaction(1, amount_cents=5_000),
        make_transaction(2, amount_cents=6_000),
    )
    first = detect_anomalies(records, config)
    second = detect_anomalies(reversed(records), config)
    assert first == second
    assert [item.anomaly_id for item in first] == [item.anomaly_id for item in second]
    assert all(item.reason.lower().find("fraud") == -1 for item in first)
