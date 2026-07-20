"""PostgreSQL transaction repository using the existing normalized schema."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from analytics.models import MerchantLocationKey, Transaction
from database.config import mask_database_url, require_psycopg, resolve_database_url


class AnalyticsRepositoryError(RuntimeError):
    """Raised when an analytics source cannot be loaded safely."""


BASE_QUERY = """
    SELECT
        t.transaction_id,
        t.occurred_at_utc,
        t.account_id,
        t.merchant_id,
        m.merchant_name,
        m.merchant_category,
        t.amount_cents,
        t.currency,
        t.payment_method,
        t.channel,
        t.city,
        t.province,
        t.status
    FROM transactions AS t
    INNER JOIN merchants AS m
      ON m.merchant_id = t.merchant_id
     AND m.city = t.city
     AND m.province = t.province
"""


@dataclass(frozen=True)
class PostgresTransactionRepository:
    database_url: str | None = None
    start_utc: datetime | None = None
    end_utc: datetime | None = None

    @property
    def source_type(self) -> str:
        return "postgresql"

    @property
    def source_identifier(self) -> str:
        return mask_database_url(resolve_database_url(self.database_url))

    def _query(self) -> tuple[str, tuple[datetime, ...]]:
        clauses: list[str] = []
        parameters: list[datetime] = []
        if self.start_utc is not None:
            clauses.append("t.occurred_at_utc >= %s")
            parameters.append(self.start_utc)
        if self.end_utc is not None:
            clauses.append("t.occurred_at_utc < %s")
            parameters.append(self.end_utc)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        order = " ORDER BY t.occurred_at_utc, t.transaction_id"
        return BASE_QUERY + where + order, tuple(parameters)

    def load_from_connection(self, connection: Any) -> tuple[Transaction, ...]:
        query, parameters = self._query()
        try:
            with connection.cursor() as cursor:
                cursor.execute(query, parameters)
                rows = cursor.fetchall()
        except Exception as error:
            raise AnalyticsRepositoryError(
                "unable to query PostgreSQL analytics data; no connection credentials were logged"
            ) from error

        transactions = tuple(self._transaction_from_row(row) for row in rows)
        return tuple(sorted(transactions, key=lambda item: (item.occurred_at_utc, item.transaction_id)))

    def load_transactions(self) -> tuple[Transaction, ...]:
        database_url = resolve_database_url(self.database_url)
        psycopg = require_psycopg()
        try:
            with psycopg.connect(database_url) as connection:
                return self.load_from_connection(connection)
        except AnalyticsRepositoryError:
            raise
        except Exception as error:
            raise AnalyticsRepositoryError(
                "unable to connect to PostgreSQL for analytics; check configuration and server availability"
            ) from error

    @staticmethod
    def _transaction_from_row(row: tuple[Any, ...]) -> Transaction:
        return Transaction(
            transaction_id=str(row[0]),
            occurred_at_utc=row[1],
            account_id=str(row[2]),
            merchant_location=MerchantLocationKey(str(row[3]), str(row[10]), str(row[11])),
            merchant_name=str(row[4]),
            merchant_category=str(row[5]),
            amount_cents=int(row[6]),
            currency=str(row[7]),
            payment_method=str(row[8]),
            channel=str(row[9]),
            status=str(row[12]),
        )
