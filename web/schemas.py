"""Explicit HTTP response contracts for the analytics API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LivenessResponse(ApiModel):
    status: Literal["alive"]
    version: str
    build: str


class ReadinessResponse(ApiModel):
    status: Literal["ready"]
    version: str
    build: str
    source_type: str


class ErrorResponse(ApiModel):
    detail: str


class AggregateResponse(ApiModel):
    key: str
    transaction_count: int
    all_amount_cents: int
    approved_transaction_count: int
    approved_amount_cents: int


class SummaryResponse(ApiModel):
    source_type: str
    source_identifier: str
    transaction_count: int
    all_amount_cents: int
    approved_transaction_count: int
    approved_amount_cents: int
    approval_rate: str
    reversal_count: int
    reversed_amount_cents: int
    average_amount_cents: str | None
    median_amount_cents: str | None
    minimum_amount_cents: int | None
    maximum_amount_cents: int | None
    unique_customer_count: int
    merchant_location_count: int
    period_start_utc: str | None
    period_end_utc: str | None
    anomaly_count: int
    status_distribution: tuple[AggregateResponse, ...]
    province_distribution: tuple[AggregateResponse, ...]


class PageMeta(ApiModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class CustomerResponse(ApiModel):
    account_id: str
    transaction_count: int
    approved_transaction_count: int
    approved_spend_cents: int
    average_approved_purchase_cents: str | None
    median_approved_purchase_cents: str | None
    largest_approved_purchase_cents: int | None
    smallest_approved_purchase_cents: int | None
    first_transaction_utc: str
    latest_transaction_utc: str
    unique_merchant_location_count: int
    favorite_merchant_location: str | None
    favorite_merchant_category: str | None
    online_transaction_count: int
    in_person_transaction_count: int
    online_share: str
    approval_rate: str
    decline_count: int
    decline_rate: str
    failure_count: int
    reversal_count: int
    reversed_amount_cents: int


class CustomerPage(ApiModel):
    items: tuple[CustomerResponse, ...]
    page: PageMeta


class TimePointResponse(ApiModel):
    period_start: str
    transaction_count: int
    all_amount_cents: int
    approved_transaction_count: int
    approved_amount_cents: int


class MerchantResponse(ApiModel):
    merchant_location: str
    merchant_id: str
    merchant_name: str
    category: str
    city: str
    province: str
    transaction_count: int
    approved_transaction_count: int
    approved_revenue_cents: int
    average_approved_purchase_cents: str | None
    median_approved_purchase_cents: str | None
    unique_customer_count: int
    reversal_count: int
    reversed_amount_cents: int
    reversal_rate: str
    decline_count: int
    decline_rate: str
    failure_count: int
    failure_rate: str
    first_transaction_utc: str
    latest_transaction_utc: str
    daily_approved_metrics: tuple[TimePointResponse, ...]


class MerchantPage(ApiModel):
    items: tuple[MerchantResponse, ...]
    page: PageMeta


class RollingPointResponse(ApiModel):
    day: str
    approved_count_7d: int
    approved_amount_cents_7d: int
    approved_count_30d: int
    approved_amount_cents_30d: int


class DistributionResponse(ApiModel):
    key: str
    transaction_count: int
    approved_transaction_count: int
    approved_amount_cents: int


class TimeSeriesResponse(ApiModel):
    reporting_timezone: Literal["UTC"] = "UTC"
    daily: tuple[TimePointResponse, ...]
    weekly: tuple[TimePointResponse, ...]
    monthly: tuple[TimePointResponse, ...]
    rolling: tuple[RollingPointResponse, ...]
    by_hour_utc: tuple[DistributionResponse, ...]
    by_day_of_week_utc: tuple[DistributionResponse, ...]
    weekday_weekend: tuple[DistributionResponse, ...]


class AnomalyResponse(ApiModel):
    anomaly_id: str
    anomaly_type: str
    severity: Literal["low", "medium", "high"]
    reason: str
    account_id: str | None
    transaction_id: str | None
    merchant_location: str | None
    occurred_at_utc: str | None
    window_start_utc: str | None
    window_end_utc: str | None
    evidence: dict[str, str | int]
    rule_id: str


class CountResponse(ApiModel):
    key: str
    count: int


class AnomalyPage(ApiModel):
    items: tuple[AnomalyResponse, ...]
    page: PageMeta
    counts_by_type: tuple[CountResponse, ...]
    counts_by_severity: tuple[CountResponse, ...]


class FilterOptionsResponse(ApiModel):
    source_type: str
    statuses: tuple[str, ...]
    account_ids: tuple[str, ...]
    account_ids_truncated: bool
    merchant_ids: tuple[str, ...]
    cities: tuple[str, ...]
    provinces: tuple[str, ...]
    categories: tuple[str, ...]
    anomaly_types: tuple[str, ...]
    severities: tuple[str, ...]
    minimum_date: str | None
    maximum_date: str | None
