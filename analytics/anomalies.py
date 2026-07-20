"""Explainable, configurable, deterministic rule-based anomaly detection.

Anomalies are review signals, never claims of fraud.
"""

from __future__ import annotations

import math
import uuid
from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from analytics.config import AnalyticsConfig
from analytics.merchant_analytics import merchant_metrics
from analytics.models import Anomaly, EvidenceItem, MerchantLocationKey, Severity, Transaction


CITY_COORDINATES = {
    "Vancouver": (49.2827, -123.1207),
    "Victoria": (48.4284, -123.3656),
    "Calgary": (51.0447, -114.0719),
    "Edmonton": (53.5461, -113.4938),
    "Regina": (50.4452, -104.6189),
    "Saskatoon": (52.1332, -106.6700),
    "Winnipeg": (49.8951, -97.1384),
    "Toronto": (43.6532, -79.3832),
    "Ottawa": (45.4215, -75.6972),
    "Montreal": (45.5019, -73.5674),
    "Quebec City": (46.8139, -71.2080),
    "Fredericton": (45.9636, -66.6431),
    "Halifax": (44.6488, -63.5752),
    "Charlottetown": (46.2382, -63.1311),
    "St. John's": (47.5615, -52.7126),
    "Whitehorse": (60.7212, -135.0568),
    "Yellowknife": (62.4540, -114.3718),
    "Iqaluit": (63.7467, -68.5170),
}


def _evidence(**values: str | int) -> tuple[EvidenceItem, ...]:
    return tuple(EvidenceItem(key, values[key]) for key in sorted(values))


def _anomaly_id(rule_id: str, *identity_parts: object) -> str:
    identity = "|".join(str(part) for part in identity_parts)
    fingerprint = uuid.uuid5(uuid.NAMESPACE_URL, f"analytics:{rule_id}:{identity}").hex
    return f"ANO-{fingerprint[:20].upper()}"


def severity_from_ratio(actual: Decimal, threshold: Decimal) -> Severity:
    """Map measurable threshold multiples to low/medium/high severity."""

    if threshold <= 0:
        raise ValueError("severity threshold must be positive")
    ratio = actual / threshold
    if ratio >= Decimal("2"):
        return "high"
    if ratio >= Decimal("1.5"):
        return "medium"
    return "low"


def _decimal_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def _median_decimal(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / Decimal(2)


def _ordered(transactions: Iterable[Transaction]) -> tuple[Transaction, ...]:
    return tuple(sorted(transactions, key=lambda item: (item.occurred_at_utc, item.transaction_id)))


def detect_large_transactions(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    output: list[Anomaly] = []
    threshold = config.large_transaction_threshold_cents
    for transaction in _ordered(transactions):
        if not transaction.is_successful or transaction.amount_cents < threshold:
            continue
        output.append(
            Anomaly(
                anomaly_id=_anomaly_id(config.large_transaction_rule_id, transaction.transaction_id),
                anomaly_type="large_transaction",
                severity=severity_from_ratio(
                    Decimal(transaction.amount_cents), Decimal(threshold)
                ),
                reason="Successful transaction is at or above the configured large-amount threshold and requires review.",
                account_id=transaction.account_id,
                transaction_id=transaction.transaction_id,
                merchant_location=transaction.merchant_location,
                occurred_at_utc=transaction.occurred_at_utc,
                window_start_utc=None,
                window_end_utc=None,
                evidence=_evidence(
                    amount_cents=transaction.amount_cents,
                    threshold_cents=threshold,
                ),
                rule_id=config.large_transaction_rule_id,
            )
        )
    return tuple(output)


def detect_account_spending_spikes(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    """Use only strictly earlier approved transactions for median/MAD baselines."""

    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        if transaction.is_successful:
            groups[transaction.account_id].append(transaction)

    output: list[Anomaly] = []
    for account_id in sorted(groups):
        records = _ordered(groups[account_id])
        history: list[Decimal] = []
        index = 0
        while index < len(records):
            timestamp = records[index].occurred_at_utc
            simultaneous: list[Transaction] = []
            while index < len(records) and records[index].occurred_at_utc == timestamp:
                simultaneous.append(records[index])
                index += 1

            if len(history) >= config.spending_spike_min_history:
                baseline_median = _median_decimal(history)
                deviations = tuple(abs(value - baseline_median) for value in history)
                mad = _median_decimal(deviations)
                if mad == 0:
                    threshold = max(
                        baseline_median * config.spending_spike_zero_mad_multiplier,
                        baseline_median + Decimal(config.spending_spike_minimum_delta_cents),
                    )
                else:
                    threshold = baseline_median + (
                        config.spending_spike_mad_multiplier * mad
                    )

                for transaction in simultaneous:
                    amount = Decimal(transaction.amount_cents)
                    if amount < threshold:
                        continue
                    output.append(
                        Anomaly(
                            anomaly_id=_anomaly_id(
                                config.spending_spike_rule_id,
                                transaction.transaction_id,
                                len(history),
                            ),
                            anomaly_type="account_spending_spike",
                            severity=severity_from_ratio(amount, threshold),
                            reason="Successful transaction is unusually high relative to this account's prior-only robust spending baseline.",
                            account_id=account_id,
                            transaction_id=transaction.transaction_id,
                            merchant_location=transaction.merchant_location,
                            occurred_at_utc=transaction.occurred_at_utc,
                            window_start_utc=None,
                            window_end_utc=None,
                            evidence=_evidence(
                                amount_cents=transaction.amount_cents,
                                baseline_mad_cents=_decimal_text(mad),
                                baseline_median_cents=_decimal_text(baseline_median),
                                prior_successful_count=len(history),
                                threshold_cents=_decimal_text(threshold),
                            ),
                            rule_id=config.spending_spike_rule_id,
                        )
                    )

            history.extend(Decimal(item.amount_cents) for item in simultaneous)
    return tuple(output)


def detect_decline_bursts(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        if transaction.is_declined:
            groups[transaction.account_id].append(transaction)

    output: list[Anomaly] = []
    window_delta = timedelta(minutes=config.decline_window_minutes)
    for account_id in sorted(groups):
        window: deque[Transaction] = deque()
        active_burst = False
        for transaction in _ordered(groups[account_id]):
            while window and transaction.occurred_at_utc - window[0].occurred_at_utc > window_delta:
                window.popleft()
            if len(window) < config.decline_burst_count:
                active_burst = False
            window.append(transaction)
            if len(window) >= config.decline_burst_count and not active_burst:
                active_burst = True
                output.append(
                    Anomaly(
                        anomaly_id=_anomaly_id(
                            config.decline_burst_rule_id,
                            account_id,
                            window[0].transaction_id,
                            transaction.transaction_id,
                        ),
                        anomaly_type="multiple_declines",
                        severity=severity_from_ratio(
                            Decimal(len(window)), Decimal(config.decline_burst_count)
                        ),
                        reason="Account reached the configured declined-transaction count inside a rolling time window.",
                        account_id=account_id,
                        transaction_id=transaction.transaction_id,
                        merchant_location=transaction.merchant_location,
                        occurred_at_utc=None,
                        window_start_utc=window[0].occurred_at_utc,
                        window_end_utc=transaction.occurred_at_utc,
                        evidence=_evidence(
                            decline_count=len(window),
                            threshold_count=config.decline_burst_count,
                            window_minutes=config.decline_window_minutes,
                        ),
                        rule_id=config.decline_burst_rule_id,
                    )
                )
    return tuple(output)


def _refund_frequency_anomaly(
    records: tuple[Transaction, ...],
    config: AnalyticsConfig,
    *,
    account_id: str | None,
    merchant_location: MerchantLocationKey | None,
) -> Anomaly | None:
    refunds = tuple(item for item in records if item.is_refund)
    if len(records) < config.refund_minimum_transactions:
        return None
    if len(refunds) < config.refund_minimum_count:
        return None
    refund_rate = Decimal(len(refunds)) / Decimal(len(records))
    if refund_rate < config.refund_rate_threshold:
        return None
    entity_type = "account" if account_id is not None else "merchant"
    entity_key = account_id or (merchant_location.label if merchant_location else "unknown")
    rule_id = f"{config.refund_frequency_rule_id}:{entity_type}"
    return Anomaly(
        anomaly_id=_anomaly_id(rule_id, entity_key, records[0].occurred_at_utc, records[-1].occurred_at_utc),
        anomaly_type=f"high_refund_frequency_{entity_type}",
        severity=severity_from_ratio(refund_rate, config.refund_rate_threshold),
        reason=f"{entity_type.title()} reversal/refund frequency exceeds configured count and rate thresholds and requires review.",
        account_id=account_id,
        transaction_id=None,
        merchant_location=merchant_location,
        occurred_at_utc=None,
        window_start_utc=records[0].occurred_at_utc,
        window_end_utc=records[-1].occurred_at_utc,
        evidence=_evidence(
            minimum_refund_count=config.refund_minimum_count,
            minimum_transaction_count=config.refund_minimum_transactions,
            refund_count=len(refunds),
            refund_rate=_decimal_text(refund_rate),
            refund_rate_threshold=_decimal_text(config.refund_rate_threshold),
            transaction_count=len(records),
        ),
        rule_id=rule_id,
    )


def detect_high_refund_frequency(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    account_groups: dict[str, list[Transaction]] = defaultdict(list)
    merchant_groups: dict[MerchantLocationKey, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        account_groups[transaction.account_id].append(transaction)
        merchant_groups[transaction.merchant_location].append(transaction)

    output: list[Anomaly] = []
    for account_id in sorted(account_groups):
        records = _ordered(account_groups[account_id])
        anomaly = _refund_frequency_anomaly(
            records,
            config,
            account_id=account_id,
            merchant_location=None,
        )
        if anomaly:
            output.append(anomaly)
    for location in sorted(merchant_groups):
        records = _ordered(merchant_groups[location])
        anomaly = _refund_frequency_anomaly(
            records,
            config,
            account_id=None,
            merchant_location=location,
        )
        if anomaly:
            output.append(anomaly)
    return tuple(output)


def detect_rapid_purchases(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        if transaction.is_successful:
            groups[transaction.account_id].append(transaction)

    output: list[Anomaly] = []
    window_delta = timedelta(seconds=config.rapid_purchase_window_seconds)
    for account_id in sorted(groups):
        window: deque[Transaction] = deque()
        active_burst = False
        for transaction in _ordered(groups[account_id]):
            while window and transaction.occurred_at_utc - window[0].occurred_at_utc > window_delta:
                window.popleft()
            if len(window) < config.rapid_purchase_count:
                active_burst = False
            window.append(transaction)
            if len(window) >= config.rapid_purchase_count and not active_burst:
                active_burst = True
                transaction_ids = ",".join(item.transaction_id for item in window)
                output.append(
                    Anomaly(
                        anomaly_id=_anomaly_id(
                            config.rapid_purchase_rule_id,
                            account_id,
                            transaction_ids,
                        ),
                        anomaly_type="rapid_purchases",
                        severity=severity_from_ratio(
                            Decimal(len(window)), Decimal(config.rapid_purchase_count)
                        ),
                        reason="Account reached the configured successful-purchase count inside a short rolling interval.",
                        account_id=account_id,
                        transaction_id=transaction.transaction_id,
                        merchant_location=transaction.merchant_location,
                        occurred_at_utc=None,
                        window_start_utc=window[0].occurred_at_utc,
                        window_end_utc=transaction.occurred_at_utc,
                        evidence=_evidence(
                            successful_count=len(window),
                            threshold_count=config.rapid_purchase_count,
                            transaction_ids=transaction_ids,
                            window_seconds=config.rapid_purchase_window_seconds,
                        ),
                        rule_id=config.rapid_purchase_rule_id,
                    )
                )
    return tuple(output)


def city_distance_km(first_city: str, second_city: str) -> Decimal:
    """Approximate great-circle distance from the documented fixed coordinates."""

    try:
        first_lat, first_lon = CITY_COORDINATES[first_city]
        second_lat, second_lon = CITY_COORDINATES[second_city]
    except KeyError as error:
        raise ValueError(f"unsupported city for distance lookup: {error.args[0]}") from error
    lat1, lon1, lat2, lon2 = map(
        math.radians,
        (first_lat, first_lon, second_lat, second_lon),
    )
    latitude_delta = lat2 - lat1
    longitude_delta = lon2 - lon1
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(longitude_delta / 2) ** 2
    )
    distance = 6_371.0088 * 2 * math.asin(math.sqrt(haversine))
    return Decimal(f"{distance:.1f}")


def detect_improbable_location_movement(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        if transaction.is_successful:
            groups[transaction.account_id].append(transaction)

    output: list[Anomaly] = []
    for account_id in sorted(groups):
        records = _ordered(groups[account_id])
        for previous, current in zip(records, records[1:]):
            first_city = previous.merchant_location.city
            second_city = current.merchant_location.city
            if first_city == second_city:
                continue
            elapsed_seconds = Decimal(
                str((current.occurred_at_utc - previous.occurred_at_utc).total_seconds())
            )
            distance = city_distance_km(first_city, second_city)
            speed: Decimal | None
            if elapsed_seconds <= 0:
                speed = None
                flagged = True
                severity: Severity = "high"
            else:
                speed = (distance * Decimal(3600) / elapsed_seconds).quantize(
                    Decimal("0.1"), rounding=ROUND_HALF_UP
                )
                flagged = speed > config.improbable_travel_speed_kmh
                severity = severity_from_ratio(speed, config.improbable_travel_speed_kmh)
            if not flagged:
                continue
            output.append(
                Anomaly(
                    anomaly_id=_anomaly_id(
                        config.improbable_travel_rule_id,
                        previous.transaction_id,
                        current.transaction_id,
                    ),
                    anomaly_type="improbable_location_movement",
                    severity=severity,
                    reason="Consecutive successful transactions imply travel faster than the configured review threshold.",
                    account_id=account_id,
                    transaction_id=current.transaction_id,
                    merchant_location=current.merchant_location,
                    occurred_at_utc=None,
                    window_start_utc=previous.occurred_at_utc,
                    window_end_utc=current.occurred_at_utc,
                    evidence=_evidence(
                        distance_km=_decimal_text(distance),
                        elapsed_minutes=_decimal_text(elapsed_seconds / Decimal(60)),
                        from_city=first_city,
                        implied_speed_kmh="unbounded" if speed is None else _decimal_text(speed),
                        previous_transaction_id=previous.transaction_id,
                        speed_threshold_kmh=_decimal_text(config.improbable_travel_speed_kmh),
                        to_city=second_city,
                    ),
                    rule_id=config.improbable_travel_rule_id,
                )
            )
    return tuple(output)


def _robust_upper_threshold(
    values: Sequence[Decimal], multiplier: Decimal, minimum_delta: Decimal
) -> tuple[Decimal, Decimal, Decimal]:
    median = _median_decimal(values)
    mad = _median_decimal(tuple(abs(value - median) for value in values))
    if mad == 0:
        threshold = max(median * Decimal(2), median + minimum_delta)
    else:
        threshold = median + multiplier * mad
    return median, mad, threshold


def detect_merchant_outliers(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    metrics = merchant_metrics(transactions)
    by_category: dict[str, list] = defaultdict(list)
    for metric in metrics:
        if metric.successful_transaction_count >= config.merchant_outlier_minimum_successful_count:
            by_category[metric.merchant_category].append(metric)

    output: list[Anomaly] = []
    for category in sorted(by_category):
        category_metrics = sorted(
            by_category[category], key=lambda item: item.merchant_location
        )
        for candidate in category_metrics:
            peers = [item for item in category_metrics if item.merchant_location != candidate.merchant_location]
            if len(peers) < config.merchant_outlier_minimum_peer_count:
                continue
            peer_averages = tuple(
                item.average_successful_purchase_cents
                for item in peers
                if item.average_successful_purchase_cents is not None
            )
            peer_counts = tuple(Decimal(item.successful_transaction_count) for item in peers)
            if not peer_averages or candidate.average_successful_purchase_cents is None:
                continue
            average_median, average_mad, average_threshold = _robust_upper_threshold(
                peer_averages,
                config.merchant_outlier_mad_multiplier,
                Decimal(1_000),
            )
            count_median, count_mad, count_threshold = _robust_upper_threshold(
                peer_counts,
                config.merchant_outlier_mad_multiplier,
                Decimal(1),
            )
            average_flag = candidate.average_successful_purchase_cents > average_threshold
            volume_value = Decimal(candidate.successful_transaction_count)
            volume_flag = volume_value > count_threshold
            if not average_flag and not volume_flag:
                continue
            severity_ratio = max(
                candidate.average_successful_purchase_cents / average_threshold,
                volume_value / count_threshold,
            )
            indicators = ",".join(
                indicator
                for indicator, flagged in (
                    ("average_successful_amount", average_flag),
                    ("successful_transaction_volume", volume_flag),
                )
                if flagged
            )
            output.append(
                Anomaly(
                    anomaly_id=_anomaly_id(
                        config.merchant_outlier_rule_id,
                        candidate.merchant_location.label,
                        indicators,
                    ),
                    anomaly_type="merchant_outlier",
                    severity=severity_from_ratio(severity_ratio, Decimal(1)),
                    reason="Merchant location is a robust high-side outlier versus sufficiently sampled locations in the same category.",
                    account_id=None,
                    transaction_id=None,
                    merchant_location=candidate.merchant_location,
                    occurred_at_utc=None,
                    window_start_utc=candidate.first_transaction_timestamp,
                    window_end_utc=candidate.latest_transaction_timestamp,
                    evidence=_evidence(
                        average_mad_cents=_decimal_text(average_mad),
                        average_median_cents=_decimal_text(average_median),
                        average_threshold_cents=_decimal_text(average_threshold),
                        candidate_average_cents=_decimal_text(
                            candidate.average_successful_purchase_cents
                        ),
                        candidate_successful_count=candidate.successful_transaction_count,
                        category=category,
                        count_mad=_decimal_text(count_mad),
                        count_median=_decimal_text(count_median),
                        count_threshold=_decimal_text(count_threshold),
                        indicators=indicators,
                        peer_count=len(peers),
                    ),
                    rule_id=config.merchant_outlier_rule_id,
                )
            )
    return tuple(output)


def _duplicate_cluster_anomaly(
    cluster: list[Transaction], config: AnalyticsConfig
) -> Anomaly | None:
    unique_by_id = {transaction.transaction_id: transaction for transaction in cluster}
    records = _ordered(unique_by_id.values())
    if len(records) < 2:
        return None
    first, last = records[0], records[-1]
    transaction_ids = ",".join(item.transaction_id for item in records)
    return Anomaly(
        anomaly_id=_anomaly_id(config.duplicate_lookalike_rule_id, transaction_ids),
        anomaly_type="duplicate_looking_transactions",
        severity=severity_from_ratio(Decimal(len(records)), Decimal(2)),
        reason="Different transaction IDs share account, merchant location, amount, status, and close timestamps.",
        account_id=first.account_id,
        transaction_id=last.transaction_id,
        merchant_location=first.merchant_location,
        occurred_at_utc=None,
        window_start_utc=first.occurred_at_utc,
        window_end_utc=last.occurred_at_utc,
        evidence=_evidence(
            amount_cents=first.amount_cents,
            matching_transaction_count=len(records),
            status=first.status,
            transaction_ids=transaction_ids,
            window_seconds=config.duplicate_lookalike_window_seconds,
        ),
        rule_id=config.duplicate_lookalike_rule_id,
    )


def detect_duplicate_looking_transactions(
    transactions: Iterable[Transaction], config: AnalyticsConfig
) -> tuple[Anomaly, ...]:
    groups: dict[tuple[str, MerchantLocationKey, int, str], list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        groups[
            (
                transaction.account_id,
                transaction.merchant_location,
                transaction.amount_cents,
                transaction.status,
            )
        ].append(transaction)

    output: list[Anomaly] = []
    maximum_gap = timedelta(seconds=config.duplicate_lookalike_window_seconds)
    for key in sorted(groups):
        records = _ordered(groups[key])
        cluster: list[Transaction] = []
        for transaction in records:
            if cluster and transaction.occurred_at_utc - cluster[0].occurred_at_utc > maximum_gap:
                anomaly = _duplicate_cluster_anomaly(cluster, config)
                if anomaly:
                    output.append(anomaly)
                cluster = []
            cluster.append(transaction)
        anomaly = _duplicate_cluster_anomaly(cluster, config)
        if anomaly:
            output.append(anomaly)
    return tuple(output)


def _anomaly_sort_key(anomaly: Anomaly) -> tuple[object, ...]:
    effective_time = (
        anomaly.occurred_at_utc
        or anomaly.window_end_utc
        or anomaly.window_start_utc
        or datetime.min.replace(tzinfo=UTC)
    )
    location = anomaly.merchant_location.label if anomaly.merchant_location else ""
    return (
        effective_time,
        anomaly.anomaly_type,
        anomaly.account_id or "",
        location,
        anomaly.transaction_id or "",
        anomaly.anomaly_id,
    )


def detect_anomalies(
    transactions: Iterable[Transaction],
    config: AnalyticsConfig | None = None,
) -> tuple[Anomaly, ...]:
    """Run every rule and return one stable globally sorted anomaly sequence."""

    configuration = config or AnalyticsConfig()
    records = tuple(transactions)
    anomalies = (
        *detect_large_transactions(records, configuration),
        *detect_account_spending_spikes(records, configuration),
        *detect_decline_bursts(records, configuration),
        *detect_high_refund_frequency(records, configuration),
        *detect_rapid_purchases(records, configuration),
        *detect_improbable_location_movement(records, configuration),
        *detect_merchant_outliers(records, configuration),
        *detect_duplicate_looking_transactions(records, configuration),
    )
    return tuple(sorted(anomalies, key=_anomaly_sort_key))
