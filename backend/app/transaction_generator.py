"""Generate deterministic, completely fictional Canadian transactions.

The generator uses only Python's standard library. Money is represented as
integer cents so values can be written and compared exactly.
"""

from __future__ import annotations

import argparse
import csv
import random
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path


DEFAULT_COUNT = 1_000
DEFAULT_SEED = 42
MAX_COUNT = 1_000_000
DEFAULT_OUTPUT = Path("data/generated/transactions.csv")

CSV_HEADERS = (
    "transaction_id",
    "occurred_at_utc",
    "account_id",
    "merchant_id",
    "merchant_name",
    "category",
    "amount_cents",
    "currency",
    "payment_method",
    "channel",
    "city",
    "province",
    "status",
)

CURRENCY = "CAD"
PAYMENT_METHODS_BY_CHANNEL = {
    "in_store": ("credit_card", "debit_card", "digital_wallet"),
    "online": ("credit_card", "debit_card", "digital_wallet", "bank_transfer"),
    "mobile": ("credit_card", "debit_card", "digital_wallet"),
}
CHANNELS = tuple(PAYMENT_METHODS_BY_CHANNEL)
PAYMENT_METHODS = tuple(
    sorted({method for methods in PAYMENT_METHODS_BY_CHANNEL.values() for method in methods})
)
STATUS_WEIGHTS = {
    "approved": 0.90,
    "declined": 0.05,
    "pending": 0.03,
    "reversed": 0.02,
}
STATUSES = tuple(STATUS_WEIGHTS)

CITIES = (
    ("Vancouver", "BC"),
    ("Victoria", "BC"),
    ("Calgary", "AB"),
    ("Edmonton", "AB"),
    ("Regina", "SK"),
    ("Saskatoon", "SK"),
    ("Winnipeg", "MB"),
    ("Toronto", "ON"),
    ("Ottawa", "ON"),
    ("Montreal", "QC"),
    ("Quebec City", "QC"),
    ("Fredericton", "NB"),
    ("Halifax", "NS"),
    ("Charlottetown", "PE"),
    ("St. John's", "NL"),
    ("Whitehorse", "YT"),
    ("Yellowknife", "NT"),
    ("Iqaluit", "NU"),
)

START_TIME = datetime(2024, 1, 1, tzinfo=UTC)
END_TIME = datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC)


@dataclass(frozen=True)
class Merchant:
    """A fictional merchant template with realistic transaction constraints."""

    merchant_id: str
    name: str
    category: str
    minimum_amount_cents: int
    maximum_amount_cents: int
    channels: tuple[str, ...]


MERCHANTS = (
    Merchant("MER-0001", "Maple Basket Market", "groceries", 500, 35_000, ("in_store", "online")),
    Merchant("MER-0002", "Harbour Pantry", "groceries", 400, 30_000, ("in_store", "online")),
    Merchant("MER-0003", "Northern Fork Kitchen", "restaurants", 600, 18_000, CHANNELS),
    Merchant("MER-0004", "Cedar Spoon Cafe", "restaurants", 300, 8_000, CHANNELS),
    Merchant("MER-0005", "Aurora Transit", "transportation", 325, 15_000, ("in_store", "mobile")),
    Merchant("MER-0006", "Red Canoe Rides", "transportation", 700, 20_000, ("online", "mobile")),
    Merchant("MER-0007", "Northstar Cinema", "entertainment", 800, 25_000, CHANNELS),
    Merchant("MER-0008", "Prairie Playhouse", "entertainment", 1_000, 20_000, ("in_store", "online")),
    Merchant("MER-0009", "Clear Current Utilities", "utilities", 2_500, 32_000, ("online", "mobile")),
    Merchant("MER-0010", "Evergreen Energy Services", "utilities", 3_000, 40_000, ("online", "mobile")),
    Merchant("MER-0011", "Birch and Bay Goods", "retail", 700, 60_000, ("in_store", "online")),
    Merchant("MER-0012", "Summit Supply Shop", "retail", 500, 45_000, CHANNELS),
    Merchant("MER-0013", "True North Streaming", "subscriptions", 499, 4_999, ("online", "mobile")),
    Merchant("MER-0014", "Constellation Cloud Club", "subscriptions", 299, 3_999, ("online", "mobile")),
)

Transaction = dict[str, str | int]


def validate_count(count: int) -> None:
    """Raise an error unless *count* is within the supported safe range."""

    if isinstance(count, bool) or not isinstance(count, int):
        raise TypeError("count must be an integer")
    if count < 1:
        raise ValueError("count must be at least 1")
    if count > MAX_COUNT:
        raise ValueError(f"count must not exceed {MAX_COUNT:,}")


def validate_seed(seed: int) -> None:
    """Raise an error unless *seed* is an integer."""

    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed must be an integer")


def _random_timestamp(rng: random.Random) -> str:
    total_seconds = int((END_TIME - START_TIME).total_seconds())
    occurred_at = START_TIME + timedelta(seconds=rng.randint(0, total_seconds))
    return occurred_at.isoformat(timespec="seconds").replace("+00:00", "Z")


def _transaction_id(seed: int, index: int) -> str:
    fingerprint = uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"transaction-intelligence-platform:{seed}:{index}",
    ).hex[:12]
    return f"TXN-{index + 1:010d}-{fingerprint.upper()}"


def _iter_transactions(count: int, seed: int) -> Iterator[Transaction]:
    rng = random.Random(seed)
    status_names = tuple(STATUS_WEIGHTS)
    status_probabilities = tuple(STATUS_WEIGHTS.values())

    for index in range(count):
        merchant = rng.choice(MERCHANTS)
        channel = rng.choice(merchant.channels)
        city, province = rng.choice(CITIES)

        yield {
            "transaction_id": _transaction_id(seed, index),
            "occurred_at_utc": _random_timestamp(rng),
            "account_id": f"ACC-{rng.randint(1, 25_000):06d}",
            "merchant_id": merchant.merchant_id,
            "merchant_name": merchant.name,
            "category": merchant.category,
            "amount_cents": rng.randint(
                merchant.minimum_amount_cents,
                merchant.maximum_amount_cents,
            ),
            "currency": CURRENCY,
            "payment_method": rng.choice(PAYMENT_METHODS_BY_CHANNEL[channel]),
            "channel": channel,
            "city": city,
            "province": province,
            "status": rng.choices(status_names, weights=status_probabilities, k=1)[0],
        }


def generate_transactions(count: int = DEFAULT_COUNT, seed: int = DEFAULT_SEED) -> Iterator[Transaction]:
    """Return a deterministic iterator of fictional transaction records.

    A fresh iterator is returned for each call. Using the same count and seed
    produces records with exactly the same values and order.
    """

    validate_count(count)
    validate_seed(seed)
    return _iter_transactions(count, seed)


def write_transactions_csv(output: str | Path, count: int, seed: int) -> Path:
    """Generate transactions and write them to *output* as UTF-8 CSV."""

    transactions = generate_transactions(count, seed)
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(transactions)

    return output_path


def _count_argument(value: str) -> int:
    try:
        count = int(value)
        validate_count(count)
    except (TypeError, ValueError) as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    return count


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser separately so it can be tested or reused."""

    parser = argparse.ArgumentParser(
        description="Generate completely fictional Canadian transactions as CSV."
    )
    parser.add_argument(
        "--count",
        type=_count_argument,
        default=DEFAULT_COUNT,
        help=f"number of rows to generate (default: {DEFAULT_COUNT:,}; maximum: {MAX_COUNT:,})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"integer random seed (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"destination CSV path (default: {DEFAULT_OUTPUT})",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output_path = write_transactions_csv(args.output, args.count, args.seed)
    print(f"Generated {args.count:,} synthetic transactions at {output_path} (seed={args.seed}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
