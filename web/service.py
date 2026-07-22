"""Immutable analytics snapshot and bounded filter-aware report cache."""

from __future__ import annotations

from collections import Counter, OrderedDict
from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock

from analytics.config import AnalyticsConfig
from analytics.database_repository import AnalyticsRepositoryError
from analytics.models import AnalyticsReport, CountMetric, Transaction
from analytics.reports import build_report
from database.config import DatabaseConfigurationError, MissingDatabaseDependencyError
from database.csv_import import CsvValidationError
from web.config import PROJECT_ROOT, WebSettings
from web.filters import AnomalyFilters, TransactionFilters, filter_anomalies, filter_transactions


class WebDataError(RuntimeError):
    """Sanitized source-loading failure safe for logs and HTTP responses."""


def _safe_csv_identifier(settings: WebSettings) -> str:
    """Describe a CSV without publishing the developer's absolute home path."""
    resolved = settings.csv_path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return resolved.name


class AnalyticsService:
    """Serve reports from one immutable source snapshot for consistent widgets."""

    def __init__(
        self,
        transactions: tuple[Transaction, ...],
        *,
        source_type: str,
        source_identifier: str,
        generated_at_utc: datetime | None = None,
        config: AnalyticsConfig | None = None,
        cache_size: int = 128,
    ) -> None:
        self._transactions = tuple(
            sorted(transactions, key=lambda item: (item.occurred_at_utc, item.transaction_id))
        )
        self.source_type = source_type
        self.source_identifier = source_identifier
        generated_at = generated_at_utc or datetime.now(UTC)
        if generated_at.tzinfo is None or generated_at.utcoffset() is None:
            raise ValueError("generated_at_utc must be timezone-aware")
        self.generated_at_utc = generated_at.astimezone(UTC)
        self.config = config or AnalyticsConfig()
        self.cache_size = cache_size
        self._cache: OrderedDict[TransactionFilters, AnalyticsReport] = OrderedDict()
        self._cache_lock = Lock()
        self._cache_hits = 0
        self._cache_misses = 0

    @classmethod
    def from_settings(
        cls,
        settings: WebSettings,
        *,
        generated_at_utc: datetime | None = None,
    ) -> AnalyticsService:
        repository = settings.build_repository()
        try:
            transactions = repository.load_transactions()
            if settings.environment == "production":
                source_identifier = (
                    "demo:seed-42" if settings.source_type == "csv" else "postgresql"
                )
            else:
                source_identifier = (
                    _safe_csv_identifier(settings)
                    if settings.source_type == "csv"
                    else repository.source_identifier
                )
        except (CsvValidationError, OSError, ValueError) as error:
            if settings.source_type == "csv":
                raise WebDataError(f"CSV analytics source is unavailable or invalid: {error}") from error
            raise WebDataError(
                "PostgreSQL analytics source returned invalid data; credentials were not logged"
            ) from error
        except (
            AnalyticsRepositoryError,
            DatabaseConfigurationError,
            MissingDatabaseDependencyError,
        ) as error:
            raise WebDataError(
                "PostgreSQL analytics source is unavailable; check DATABASE_URL and server availability"
            ) from error

        return cls(
            transactions,
            source_type=repository.source_type,
            source_identifier=source_identifier,
            generated_at_utc=generated_at_utc,
            cache_size=settings.report_cache_size,
        )

    @property
    def transaction_count(self) -> int:
        return len(self._transactions)

    @property
    def cache_entries(self) -> int:
        with self._cache_lock:
            return len(self._cache)

    @property
    def cache_stats(self) -> tuple[int, int]:
        """Return cumulative hit/miss counts for aggregate request logging."""

        with self._cache_lock:
            return self._cache_hits, self._cache_misses

    def report(self, filters: TransactionFilters | None = None) -> AnalyticsReport:
        selected_filters = filters or TransactionFilters()
        selected_filters.validate()
        with self._cache_lock:
            cached = self._cache.get(selected_filters)
            if cached is not None:
                self._cache_hits += 1
                self._cache.move_to_end(selected_filters)
                return cached
            self._cache_misses += 1

        selected = filter_transactions(self._transactions, selected_filters)
        report = build_report(
            selected,
            source_type=self.source_type,
            source_identifier=self.source_identifier,
            config=self.config,
            generated_at_utc=self.generated_at_utc,
        )
        with self._cache_lock:
            existing = self._cache.get(selected_filters)
            if existing is not None:
                self._cache.move_to_end(selected_filters)
                return existing
            self._cache[selected_filters] = report
            if len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return report

    def filtered_report(
        self,
        transaction_filters: TransactionFilters | None = None,
        anomaly_filters: AnomalyFilters | None = None,
    ) -> AnalyticsReport:
        report = self.report(transaction_filters)
        selected_anomaly_filters = anomaly_filters or AnomalyFilters()
        anomalies = filter_anomalies(report.anomalies, selected_anomaly_filters)
        if anomalies == report.anomalies:
            return report

        type_counts = Counter(item.anomaly_type for item in anomalies)
        severity_counts = Counter(item.severity for item in anomalies)
        return replace(
            report,
            anomalies=anomalies,
            anomaly_counts_by_type=tuple(
                CountMetric(key, type_counts[key]) for key in sorted(type_counts)
            ),
            anomaly_counts_by_severity=tuple(
                CountMetric(key, severity_counts[key])
                for key in ("low", "medium", "high")
                if severity_counts[key]
            ),
        )

    def filter_values(self) -> dict[str, tuple[str, ...] | str | None]:
        timestamps = tuple(item.occurred_at_utc for item in self._transactions)
        return {
            "statuses": tuple(sorted({item.status for item in self._transactions})),
            "account_ids": tuple(sorted({item.account_id for item in self._transactions})),
            "merchant_ids": tuple(
                sorted({item.merchant_location.merchant_id for item in self._transactions})
            ),
            "cities": tuple(sorted({item.merchant_location.city for item in self._transactions})),
            "provinces": tuple(
                sorted({item.merchant_location.province for item in self._transactions})
            ),
            "categories": tuple(
                sorted({item.merchant_category for item in self._transactions})
            ),
            "anomaly_types": tuple(
                sorted({item.anomaly_type for item in self.report().anomalies})
            ),
            "severities": ("low", "medium", "high"),
            "minimum_date": min(timestamps).date().isoformat() if timestamps else None,
            "maximum_date": max(timestamps).date().isoformat() if timestamps else None,
        }
