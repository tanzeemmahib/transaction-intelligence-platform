# PostgreSQL Database Foundation

Milestone 2 stores the completely synthetic Milestone 1 CSV data in PostgreSQL. It adds normalized tables, database-enforced rules, an atomic importer, a validation command, and example SQL queries. No real customer or payment credentials belong in this database.

## PostgreSQL and relational vocabulary

PostgreSQL is a relational database management system. Unlike a CSV file, it can enforce relationships and rules every time data is written.

- A **table** is a named collection of related data, such as `transactions`.
- A **row** is one record, such as one synthetic payment event.
- A **column** is one attribute with a defined type, such as `amount_cents BIGINT`.
- A **primary key** uniquely identifies a row. `transactions.transaction_id` is a primary key.
- A **foreign key** requires a value to match a row in another table. A transaction's merchant location must exist in `merchants`.
- A **constraint** is a rule enforced by PostgreSQL, such as `amount_cents > 0`.
- An **index** is an extra lookup structure that can make selected reads faster.

## Why the schema is normalized

The CSV repeats `merchant_name` and `category` on every transaction. The database stores those descriptive values once per merchant location in `merchants`; `transactions` stores the merchant key. This reduces inconsistent duplicates and gives PostgreSQL one authoritative merchant record.

The generator uses one merchant ID in many cities while keeping its name and category stable. Therefore a merchant location has the composite primary key:

```text
(merchant_id, city, province)
```

The transaction table carries the same three fields as a composite foreign key. This preserves the CSV exactly without inventing a headquarters or modifying Milestone 1.

```text
merchants                                  transactions
-------------------------------            --------------------------------
merchant_id       PK part 1     <--------- merchant_id      FK part 1
city              PK part 2     <--------- city             FK part 2
province          PK part 3     <--------- province         FK part 3
merchant_name                              transaction_id    PK
merchant_category                          occurred_at_utc
created_at                                  account_id
                                            amount_cents
                                            currency/status/method/channel
```

## Tables and data types

### `merchants`

One row represents one fictional merchant at one Canadian location.

| Column | PostgreSQL type | Purpose |
| --- | --- | --- |
| `merchant_id` | `TEXT` | Stable fictional source identifier. |
| `merchant_name` | `TEXT` | Invented merchant brand. |
| `merchant_category` | `TEXT` | Supported generator category. |
| `city` | `TEXT` | Canadian city from the transaction. |
| `province` | `TEXT` | Supported province/territory code. |
| `created_at` | `TIMESTAMPTZ` | Time PostgreSQL created the row. |

The primary key is `(merchant_id, city, province)`. An additional uniqueness rule prevents two source IDs from representing the same name/category/location record.

### `transactions`

One row represents one synthetic payment event.

| Column | PostgreSQL type | Purpose |
| --- | --- | --- |
| `transaction_id` | `TEXT` | Primary key copied from the CSV. |
| `occurred_at_utc` | `TIMESTAMPTZ` | Absolute time with time-zone awareness. |
| `account_id` | `TEXT` | Fictional internal account identifier. |
| `merchant_id`, `city`, `province` | `TEXT` | Composite foreign key to `merchants`. |
| `amount_cents` | `BIGINT` | Exact positive amount in cents. |
| `currency` | `TEXT` | Currently constrained to `CAD`. |
| `payment_method` | `TEXT` | Constrained to generator values. |
| `channel` | `TEXT` | Constrained to `in_store`, `mobile`, or `online`. |
| `status` | `TEXT` | Constrained to the four generator statuses. |
| `created_at` | `TIMESTAMPTZ` | Time PostgreSQL created the row. |

`BIGINT` stores integer cents exactly and supports values far larger than this project needs. A floating-point type could introduce binary rounding errors. `TIMESTAMPTZ` stores an absolute instant and converts display to a session time zone safely; the importer supplies UTC timestamps.

## Constraints and indexes

The schema rejects blank required values, non-positive amounts, unsupported categories/provinces/currencies/statuses/payment methods/channels, non-online bank transfers, missing merchants, duplicate merchant locations, and duplicate transaction IDs.

The indexes support:

- timestamp filtering and time-series reports;
- merchant joins and merchant timelines;
- status plus date investigations;
- merchant-category analysis.

Indexes speed suitable reads but consume disk space and add work to every insert or update. This milestone deliberately avoids separate indexes for every column.

## 1. Install project dependencies

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

The runtime dependency is psycopg 3, the PostgreSQL driver. Pytest is development-only. Django, SQLAlchemy, FastAPI, and other frameworks are not used.

## 2. Install or access PostgreSQL

This milestone requires a real PostgreSQL server for live use. On Windows, install PostgreSQL from the official download page and remember the administrator password you choose:

```text
https://www.postgresql.org/download/windows/
```

The installer normally includes `psql`. If `psql` is not on `PATH`, invoke it with PowerShell's call operator and replace `<version>` with the installed folder number:

```powershell
& "C:\Program Files\PostgreSQL\<version>\bin\psql.exe" --version
```

No Docker Compose file is included because Docker was not available during this milestone's environment audit. PostgreSQL installed directly on Windows is sufficient.

## 3. Create a role and development database

Connect as the administrator. `psql` asks for the administrator password interactively:

```powershell
psql -U postgres -d postgres
```

At the `postgres=#` prompt, run:

```sql
CREATE ROLE tip_app LOGIN;
\password tip_app
CREATE DATABASE transaction_intelligence OWNER tip_app;
\q
```

The `\password` command prompts without placing the password in SQL or shell history.

## 4. Configure `DATABASE_URL`

Set the URL for the current PowerShell session. Replace the placeholders and URL-encode reserved password characters such as `@`, `:`, `/`, `?`, and `#`.

```powershell
$env:DATABASE_URL = "postgresql://tip_app:YOUR_URL_ENCODED_PASSWORD@localhost:5432/transaction_intelligence"
```

Alternatively, pass `--database-url` to any database command. The command-line value takes precedence over the environment. Commands never print the full URL because it may contain credentials.

[`.env.example`](../.env.example) contains placeholders only. PowerShell and this project do not automatically load `.env`; a real `.env` remains ignored by Git.

## 5. Apply migrations

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m database.scripts.apply_migrations --database-url $env:DATABASE_URL
```

The migrations run in filename order:

1. `001_create_schema.sql` creates tables and constraints.
2. `002_create_indexes.sql` creates the selected indexes.

Each file uses a PostgreSQL transaction and `IF NOT EXISTS`. Rerunning setup is safe and does not delete existing rows. A migration failure does not silently reset the database.

If `psql` is available, the equivalent direct commands are:

```powershell
psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -f database\migrations\001_create_schema.sql
psql $env:DATABASE_URL -v ON_ERROR_STOP=1 -f database\migrations\002_create_indexes.sql
```

## 6. Generate a fresh CSV

```powershell
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
```

All rows are synthetic. Generated CSVs remain ignored by Git.

## 7. Import the CSV

```powershell
.\.venv\Scripts\python.exe -m database.scripts.load_transactions `
  --input data\generated\transactions_1000.csv `
  --database-url $env:DATABASE_URL
```

The importer first checks headers and every row without touching PostgreSQL. It detects blank fields, invalid integer cents, invalid UTC timestamps, unsupported values, channel/payment mismatches, duplicate transaction IDs, and inconsistent merchant identities.

After validation, one database transaction inserts missing merchant locations, verifies any existing locations, and inserts transactions in batches. PostgreSQL either commits the entire import or rolls it all back. Duplicate transaction IDs are rejected rather than silently skipped.

## 8. Validate the database

```powershell
.\.venv\Scripts\python.exe -m database.scripts.validate_database `
  --database-url $env:DATABASE_URL `
  --expected-count 1000
```

The command reports row counts, unique IDs, merchant count, total integer cents, timestamp bounds, and status groups. It also checks positive amounts, supported values, required merchant keys, and orphan foreign keys. Any failed invariant produces exit code 1.

## 9. Run the example queries

```powershell
psql $env:DATABASE_URL -f database\queries\basic_queries.sql
psql $env:DATABASE_URL -f database\queries\analytics_queries.sql
```

The files demonstrate `SELECT`, `WHERE`, aliases, ordering, limits, aggregate functions, `GROUP BY`, `HAVING`, joins, date filters, approval rate, daily value, category analysis, channel declines, payment-method distribution, merchant value, largest transactions, and province summaries.

Transaction **count** measures how many events occurred. Transaction **value** sums their integer cents. Approval **rate** divides approved event count by total event count. These metrics are intentionally labelled separately.

## 10. Run tests

All offline tests, including Milestone 1:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Live tests require a separate database whose name contains `test`:

```powershell
psql -U postgres -d postgres
```

```sql
CREATE DATABASE transaction_intelligence_test OWNER tip_app;
\q
```

```powershell
$env:TEST_DATABASE_URL = "postgresql://tip_app:YOUR_URL_ENCODED_PASSWORD@localhost:5432/transaction_intelligence_test"
.\.venv\Scripts\python.exe -m pytest -m integration
```

Each live test creates a randomly named schema, applies migrations there, and removes only that schema. The safety check refuses any database name that does not contain `test`. Never point `TEST_DATABASE_URL` at production or an important shared database.

## Manual development reset

Reset is intentionally not part of normal setup. The following permanently deletes the named local development database and all its data. Confirm the database name first, connect to the separate `postgres` database, and never use this against a shared or production server.

```powershell
psql -U postgres -d postgres
```

```sql
DROP DATABASE transaction_intelligence WITH (FORCE);
CREATE DATABASE transaction_intelligence OWNER tip_app;
\q
```

Then rerun migrations, import, and validation. The project provides no destructive reset script.

## Windows PowerShell troubleshooting

- **`psql` is not recognized:** add PostgreSQL's `bin` folder to `PATH`, open a new terminal, or use the full quoted path with `&`.
- **Connection refused:** confirm the PostgreSQL Windows service is running and the URL uses the configured port, usually 5432.
- **Password authentication failed:** reset it with `\password tip_app`; URL-encode reserved characters in the URL.
- **`No module named database`:** run commands from the repository root.
- **`No module named psycopg`:** install `requirements.txt` or `requirements-dev.txt` with the repository's `.venv` interpreter.
- **PowerShell continues waiting after a command:** the backtick must be the final character on its line; trailing spaces break continuation. Put the command on one line if unsure.
- **Duplicate transaction error:** that CSV was already imported, or its IDs overlap existing data. The failed import was rolled back; use a new empty development database or generate a different seed.
- **Migration says a table exists with the wrong shape:** `IF NOT EXISTS` never rewrites an incompatible table. Inspect the database and perform the documented manual development reset only if its data is disposable.

## Safety and current limitations

All merchants, account IDs, and transactions are fictional. The schema does not include personal names, emails, phone numbers, addresses, card numbers, bank-account numbers, passwords, or authentication data.

The source generator is intentionally simple and historical. The database does not yet provide an API, authentication, user accounts, balance accounting, linked refunds, anomaly detection, or production deployment automation.
