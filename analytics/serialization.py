"""Deterministic JSON and atomic multi-file CSV report export."""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import tempfile
import time
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from analytics.models import AnalyticsReport


class ExportError(RuntimeError):
    """Raised when a report export would be unsafe or incomplete."""


def _atomic_replace(source: str | Path, destination: str | Path) -> None:
    """Retry transient Windows file locks without changing atomic replace semantics."""

    attempts = 6
    for attempt in range(attempts):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.02 * (2**attempt))


def _iso_datetime(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def to_serializable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: to_serializable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, datetime):
        return _iso_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {str(key): to_serializable(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (tuple, list)):
        return [to_serializable(item) for item in value]
    return value


def report_to_json(report: AnalyticsReport) -> str:
    return json.dumps(
        to_serializable(report),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
    ) + "\n"


def _csv_text(headers: tuple[str, ...], rows: list[dict[str, object]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _summary_csv(report: AnalyticsReport) -> str:
    summary = report.summary
    rows = [
        {"metric": "transaction_count", "value": summary.transaction_count},
        {"metric": "all_amount_cents", "value": summary.all_amount_cents},
        {"metric": "successful_transaction_count", "value": summary.successful_transaction_count},
        {"metric": "successful_amount_cents", "value": summary.successful_amount_cents},
        {"metric": "average_amount_cents", "value": summary.average_amount_cents or ""},
        {"metric": "median_amount_cents", "value": summary.median_amount_cents or ""},
        {"metric": "minimum_amount_cents", "value": summary.minimum_amount_cents or ""},
        {"metric": "maximum_amount_cents", "value": summary.maximum_amount_cents or ""},
        {"metric": "unique_account_count", "value": summary.unique_account_count},
        {"metric": "unique_merchant_location_count", "value": summary.unique_merchant_location_count},
    ]
    return _csv_text(("metric", "value"), rows)


def _customers_csv(report: AnalyticsReport) -> str:
    headers = (
        "account_id",
        "transaction_count",
        "successful_transaction_count",
        "total_successful_spend_cents",
        "average_successful_purchase_cents",
        "median_successful_purchase_cents",
        "favorite_merchant_location",
        "favorite_merchant_category",
        "online_share",
        "successful_transaction_rate",
        "decline_rate",
        "refund_count",
        "refunded_amount_cents",
    )
    rows = [
        {
            "account_id": item.account_id,
            "transaction_count": item.transaction_count,
            "successful_transaction_count": item.successful_transaction_count,
            "total_successful_spend_cents": item.total_successful_spend_cents,
            "average_successful_purchase_cents": item.average_successful_purchase_cents or "",
            "median_successful_purchase_cents": item.median_successful_purchase_cents or "",
            "favorite_merchant_location": item.favorite_merchant_location.label if item.favorite_merchant_location else "",
            "favorite_merchant_category": item.favorite_merchant_category or "",
            "online_share": item.online_share,
            "successful_transaction_rate": item.successful_transaction_rate,
            "decline_rate": item.decline_rate,
            "refund_count": item.refund_count,
            "refunded_amount_cents": item.refunded_amount_cents,
        }
        for item in report.customer_metrics
    ]
    return _csv_text(headers, rows)


def _merchants_csv(report: AnalyticsReport) -> str:
    headers = (
        "merchant_id",
        "city",
        "province",
        "merchant_name",
        "merchant_category",
        "transaction_count",
        "successful_transaction_count",
        "successful_revenue_cents",
        "average_successful_purchase_cents",
        "median_successful_purchase_cents",
        "unique_customer_count",
        "refund_count",
        "refunded_amount_cents",
        "refund_rate",
        "decline_count",
        "decline_rate",
    )
    rows = [
        {
            "merchant_id": item.merchant_location.merchant_id,
            "city": item.merchant_location.city,
            "province": item.merchant_location.province,
            "merchant_name": item.merchant_name,
            "merchant_category": item.merchant_category,
            "transaction_count": item.transaction_count,
            "successful_transaction_count": item.successful_transaction_count,
            "successful_revenue_cents": item.successful_revenue_cents,
            "average_successful_purchase_cents": item.average_successful_purchase_cents or "",
            "median_successful_purchase_cents": item.median_successful_purchase_cents or "",
            "unique_customer_count": item.unique_customer_count,
            "refund_count": item.refund_count,
            "refunded_amount_cents": item.refunded_amount_cents,
            "refund_rate": item.refund_rate,
            "decline_count": item.decline_count,
            "decline_rate": item.decline_rate,
        }
        for item in report.merchant_metrics
    ]
    return _csv_text(headers, rows)


def _daily_csv(report: AnalyticsReport) -> str:
    headers = (
        "date_utc",
        "transaction_count",
        "all_amount_cents",
        "successful_transaction_count",
        "successful_amount_cents",
        "rolling_7d_successful_count",
        "rolling_7d_successful_amount_cents",
        "rolling_30d_successful_count",
        "rolling_30d_successful_amount_cents",
    )
    rolling = {item.day: item for item in report.time_metrics.rolling}
    rows = [
        {
            "date_utc": item.period_start,
            "transaction_count": item.transaction_count,
            "all_amount_cents": item.all_amount_cents,
            "successful_transaction_count": item.successful_transaction_count,
            "successful_amount_cents": item.successful_amount_cents,
            "rolling_7d_successful_count": rolling[item.period_start].successful_count_7d,
            "rolling_7d_successful_amount_cents": rolling[item.period_start].successful_amount_cents_7d,
            "rolling_30d_successful_count": rolling[item.period_start].successful_count_30d,
            "rolling_30d_successful_amount_cents": rolling[item.period_start].successful_amount_cents_30d,
        }
        for item in report.time_metrics.daily
    ]
    return _csv_text(headers, rows)


def _anomalies_csv(report: AnalyticsReport) -> str:
    headers = (
        "anomaly_id",
        "type",
        "severity",
        "reason",
        "account_id",
        "transaction_id",
        "merchant_location",
        "occurred_at_utc",
        "window_start_utc",
        "window_end_utc",
        "rule_id",
        "evidence_json",
    )
    rows = [
        {
            "anomaly_id": item.anomaly_id,
            "type": item.anomaly_type,
            "severity": item.severity,
            "reason": item.reason,
            "account_id": item.account_id or "",
            "transaction_id": item.transaction_id or "",
            "merchant_location": item.merchant_location.label if item.merchant_location else "",
            "occurred_at_utc": _iso_datetime(item.occurred_at_utc) if item.occurred_at_utc else "",
            "window_start_utc": _iso_datetime(item.window_start_utc) if item.window_start_utc else "",
            "window_end_utc": _iso_datetime(item.window_end_utc) if item.window_end_utc else "",
            "rule_id": item.rule_id,
            "evidence_json": json.dumps(
                {evidence.key: evidence.value for evidence in item.evidence},
                sort_keys=True,
                separators=(",", ":"),
            ),
        }
        for item in report.anomalies
    ]
    return _csv_text(headers, rows)


def report_export_contents(report: AnalyticsReport) -> dict[str, str]:
    """Return every deterministic report file without touching the filesystem."""

    return {
        "anomalies.csv": _anomalies_csv(report),
        "customers.csv": _customers_csv(report),
        "daily_metrics.csv": _daily_csv(report),
        "merchants.csv": _merchants_csv(report),
        "report.json": report_to_json(report),
        "summary.csv": _summary_csv(report),
    }


def export_report(
    report: AnalyticsReport,
    output_directory: str | Path,
    *,
    overwrite: bool = False,
) -> tuple[Path, ...]:
    """Write a report through a sibling staging directory and atomic replacements."""

    output = Path(output_directory)
    if output.exists() and not overwrite:
        raise ExportError(
            f"output directory already exists: {output}; use --overwrite to replace report files"
        )
    if output.exists() and not output.is_dir():
        raise ExportError(f"output path exists and is not a directory: {output}")

    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}-staging-", dir=output.parent))
    contents = report_export_contents(report)
    try:
        for filename, text in contents.items():
            (staging / filename).write_text(text, encoding="utf-8", newline="")

        if not output.exists():
            _atomic_replace(staging, output)
        else:
            for filename in sorted(contents):
                _atomic_replace(staging / filename, output / filename)
            staging.rmdir()
    except Exception as error:
        raise ExportError(f"report export failed before completion: {error}") from error
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)

    return tuple(output / filename for filename in sorted(contents))
