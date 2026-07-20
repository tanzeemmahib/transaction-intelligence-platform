# Transaction Intelligence Platform

This is a learning project for Python, SQL, backend engineering, testing, data analytics, and fintech system design. Milestone 1 is a tested Python program that generates realistic-looking but **completely fictional** Canadian financial transactions and exports them to CSV.

## Milestone status

**Milestone 1: complete.** This repository currently contains only the synthetic transaction generator and its tests. It does not yet contain a database, API, frontend, Docker setup, authentication, machine learning, or anomaly detection.

The next milestone will introduce PostgreSQL and SQL fundamentals. It is described below but is not implemented yet.

## Project structure

```text
transaction-intelligence-platform/
├── backend/
│   ├── __init__.py
│   ├── app/
│   │   ├── __init__.py
│   │   └── transaction_generator.py
│   └── tests/
│       ├── __init__.py
│       └── test_transaction_generator.py
├── data/
│   └── generated/
│       └── .gitkeep
├── .gitignore
├── README.md
└── requirements-dev.txt
```

`requirements-dev.txt` is one small addition to the requested structure. It records pytest as a development dependency so another learner can recreate the test environment. The generator itself uses only the Python standard library.

## Environment setup

Python 3.11 or newer is recommended. From PowerShell in the repository root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the complete test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Generate transactions

Generate 1,000 transactions:

```powershell
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
```

Generate 100,000 transactions:

```powershell
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 100000 --seed 42 --output data\generated\transactions_100000.csv
```

All three options have defaults: `--count 1000`, `--seed 42`, and `--output data\generated\transactions.csv`. Counts from 1 through 1,000,000 are accepted. The upper limit is a safety guard against accidentally producing a very large file; 100,000 is fully supported. Missing output directories are created automatically.

After a successful run, the program prints the row count, destination, and seed.

## Transaction fields

| Field | Meaning |
| --- | --- |
| `transaction_id` | Unique, deterministic fictional transaction identifier. |
| `occurred_at_utc` | ISO-8601 timestamp in UTC, ending in `Z`. |
| `account_id` | Fictional internal account identifier, not a bank-account number. |
| `merchant_id` | Fictional internal merchant identifier. |
| `merchant_name` | Invented business name; never a person's name. |
| `category` | Groceries, restaurants, transportation, entertainment, utilities, retail, or subscriptions. |
| `amount_cents` | Positive transaction amount stored as integer Canadian cents. |
| `currency` | Currency code; currently always `CAD`. |
| `payment_method` | `credit_card`, `debit_card`, `digital_wallet`, or `bank_transfer`. These are labels only; no payment credentials are generated. |
| `channel` | `in_store`, `online`, or `mobile`. |
| `city` | Canadian city selected from a fixed fictional-data location list. |
| `province` | Matching Canadian province or territory abbreviation. |
| `status` | `approved`, `declined`, `pending`, or `reversed`. |

Status probabilities are 90% approved, 5% declined, 3% pending, and 2% reversed. Individual small datasets will not have those exact percentages, but large datasets should approach them. A merchant's name, category, amount range, permitted channel, and payment method remain consistent with one another.

## Deterministic seeds

A pseudo-random number generator creates varied records. The seed is its repeatable starting point. Using the same seed and count produces the same rows in the same order, even when run on a different day. That makes a failing test or data experiment reproducible. Changing the seed produces a different dataset.

The timestamp range is deliberately fixed to 2024-01-01 through 2025-12-31 UTC. If it depended on the current date, the same seed would produce different timestamps later.

## Why money uses integer cents

Binary floating-point values cannot exactly represent many decimal fractions. For example, a calculation involving `$0.10` and `$0.20` can contain a tiny rounding error. Those errors are unacceptable when totals must balance exactly. This project stores `$12.34` as the integer `1234`, meaning 1,234 cents. Integer addition and comparison are exact.

For more advanced financial systems, another common choice is a fixed-precision decimal type. Plain binary `float` should not be used for money.

## Data safety

Every record is synthetic. The generator does **not** create or copy real people, names, emails, phone numbers, addresses, card numbers, bank-account numbers, passwords, Social Insurance Numbers, or payment credentials. Account, merchant, and transaction IDs are internal fictional identifiers. Merchant names are invented brands.

Generated CSV files are ignored by Git, while `data/generated/.gitkeep` preserves the directory in the repository.

## Important engineering choices

1. **Stream rows to the CSV.** The command writes one generated record at a time instead of first building a huge list. Memory use therefore stays modest for 100,000 rows.
2. **Keep related values consistent.** Merchant templates define categories, amount ranges, and allowed channels. Payment methods are then selected from methods allowed for the chosen channel.
3. **Separate generation, validation, writing, and CLI parsing.** Small focused functions are easier to understand, test, and reuse than one large script.
4. **Make reproducibility independent of the clock.** A local `random.Random(seed)` instance and fixed date range ensure that the same inputs produce identical CSV contents.

## Tests

The pytest suite verifies row counts, unique IDs, deterministic output, seed differences, integer money, UTC timestamps, enum-like values, schema headers, invalid inputs, automatic directory creation, absence of sensitive fields, internal consistency, and a fast 10,000-row generation run.

## Limitations and next milestone

This generator is suitable for learning and local development, not for financial forecasting. Its distributions are deliberately understandable rather than calibrated from real customer data. It does not model balances, refunds linked to original purchases, time zones, seasonality, or merchant-specific geography. The fixed timestamps are historical by design.

Milestone 2 will load generated data into PostgreSQL and teach tables, data types, constraints, indexes, inserts, queries, aggregations, and joins. No Milestone 2 code has been added yet.
