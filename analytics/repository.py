"""Input boundary used by analytical business logic."""

from __future__ import annotations

from typing import Protocol

from analytics.models import Transaction


class TransactionRepository(Protocol):
    @property
    def source_type(self) -> str: ...

    @property
    def source_identifier(self) -> str: ...

    def load_transactions(self) -> tuple[Transaction, ...]: ...
