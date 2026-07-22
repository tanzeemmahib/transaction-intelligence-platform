# Transaction Intelligence Platform

This is a learning project for Python, SQL, backend engineering, testing, data analytics, API design, and fintech system design. It generates realistic-looking but **completely fictional** Canadian financial transactions, stores them safely in PostgreSQL, and provides validation, analytics, and a local review dashboard.

## Milestone status

- **Milestone 1: complete.** Tested deterministic CSV transaction generator.
- **Milestone 2: implemented.** Normalized PostgreSQL schema, atomic CSV importer, validation command, indexes, SQL learning queries, offline tests, and opt-in live integration tests.
- **Milestone 3: implemented.** Typed transaction analytics, customer/merchant/time metrics, eight explainable anomaly rules, deterministic reports, and CSV/PostgreSQL repository modes.
- **Web application: implemented.** Typed FastAPI endpoints and a responsive local dashboard that reuse the Milestone 3 engine.

Live PostgreSQL validation requires a local server and is documented in [database/README.md](database/README.md). Analytics concepts are documented in [docs/analytics.md](docs/analytics.md), while [docs/web.md](docs/web.md) covers the API and dashboard. The project still does not include production deployment, authentication, automated enforcement, or machine learning.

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
├── analytics/
│   ├── models.py             # Immutable domain and report models
│   ├── metrics.py            # Exact cent summaries
│   ├── *_analytics.py        # Customer, merchant, and UTC time metrics
│   ├── anomalies.py          # Eight explainable review rules
│   ├── *_repository.py       # CSV/PostgreSQL source boundaries
│   ├── reports.py
│   ├── serialization.py
│   ├── cli.py
│   └── tests/
├── database/
│   ├── migrations/          # PostgreSQL tables, constraints, and indexes
│   ├── queries/             # Beginner and analytical SQL examples
│   ├── scripts/             # Migration, import, and validation commands
│   ├── tests/               # Offline and opt-in PostgreSQL tests
│   ├── config.py
│   ├── csv_import.py
│   └── README.md
├── web/
│   ├── app.py                # FastAPI routes and sanitized errors
│   ├── config.py             # CSV/PostgreSQL runtime settings
│   ├── filters.py            # Pure validated transaction filtering
│   ├── service.py            # Immutable snapshot and bounded cache
│   ├── schemas.py            # Explicit API response contracts
│   ├── presenters.py         # Domain-to-HTTP boundary mapping
│   ├── cli.py                # Local server startup command
│   ├── static/               # Semantic HTML, CSS, and JavaScript
│   └── tests/
├── data/
│   └── generated/
│       └── .gitkeep
├── .env.example
├── .gitignore
├── pytest.ini
├── README.md
├── requirements.txt
└── requirements-dev.txt
```

The generator uses only the Python standard library. `requirements.txt` records psycopg 3, FastAPI, and Uvicorn. `requirements-dev.txt` adds pytest and the HTTP test client.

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

The pytest suite verifies Milestone 1 generation; Milestone 2 CSV parsing, database contracts, and safe URL handling; Milestone 3 metrics and anomaly rules; and the web API, filtering, pagination, datasource selection, deterministic downloads, and dashboard HTML. Live PostgreSQL tests run only when a safe `TEST_DATABASE_URL` is supplied.

## PostgreSQL quick start

Install dependencies, configure a database URL, then apply migrations:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql://tip_app:YOUR_URL_ENCODED_PASSWORD@localhost:5432/transaction_intelligence"
.\.venv\Scripts\python.exe -m database.scripts.apply_migrations --database-url $env:DATABASE_URL
```

Generate, import, and validate 1,000 synthetic transactions:

```powershell
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m database.scripts.load_transactions --input data\generated\transactions_1000.csv --database-url $env:DATABASE_URL
.\.venv\Scripts\python.exe -m database.scripts.validate_database --database-url $env:DATABASE_URL --expected-count 1000
```

See [database/README.md](database/README.md) for first-time PostgreSQL setup, schema concepts, PowerShell troubleshooting, example queries, integration tests, and safe manual reset instructions.

## Analytics quick start

CSV mode works entirely offline:

```powershell
.\.venv\Scripts\python.exe -m analytics.cli summary --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli customers --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli merchants --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli time --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli anomalies --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli export --csv data\generated\transactions_1000.csv --output reports\milestone3
```

PostgreSQL mode uses the same analytical interpretation:

```powershell
.\.venv\Scripts\python.exe -m analytics.cli summary --database-url $env:DATABASE_URL
```

Reports treat only `approved` transactions as completed value. Rule-based anomalies are deterministic signals requiring review, never fraud verdicts. See [docs/analytics.md](docs/analytics.md) for every metric, threshold, tie-break, rolling-window rule, export format, and limitation.

## API and dashboard quick start

Generate the default local source if it is missing, then start the server:

```powershell
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m web.cli
```

Open:

- Dashboard: `http://127.0.0.1:8000`
- Interactive API documentation: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/health`

Use another CSV explicitly:

```powershell
.\.venv\Scripts\python.exe -m web.cli --csv data\generated\transactions_10000.csv
```

PostgreSQL is opt-in and never silently falls back to CSV:

```powershell
$env:TIP_DATA_SOURCE = "postgresql"
$env:DATABASE_URL = "postgresql://tip_app:YOUR_URL_ENCODED_PASSWORD@localhost:5432/transaction_intelligence"
.\.venv\Scripts\python.exe -m web.cli
```

See [docs/web.md](docs/web.md) for every endpoint, filter, environment variable, caching rule, and troubleshooting step.

## Limitations and future milestones

This project is suitable for learning and local development, not financial forecasting or production payment processing. Its distributions are deliberately understandable rather than calibrated from real customer data. It does not model balances, linked refunds, time zones, seasonality, or merchant-specific geography. The fixed timestamps are historical by design.

The web application is local and read-only. It has no login, authorization boundary, production hosting, background refresh, audit log, or case-management workflow. The next milestone should add deployment-readiness and authentication only after a deliberate threat model; it should not treat anomaly flags as automated decisions.
