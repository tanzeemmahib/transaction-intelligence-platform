# Transaction Intelligence Platform

> A production-style public demonstration of a synthetic, read-only financial analytics platform: deterministic data generation, normalized PostgreSQL storage, exact money calculations, explainable anomaly signals, a typed FastAPI API, and an accessible browser dashboard.

[![CI workflow](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![Local tests](https://img.shields.io/badge/local_tests-258_passing-2E7D32)](#testing-and-validation)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](.python-version)
[![License](https://img.shields.io/badge/license-MIT-0F766E)](LICENSE)

![Transaction Intelligence dashboard showing the synthetic review console](docs/assets/dashboard-overview.png)

The project follows one rule from source to screen: **calculate once, present many ways**. An immutable, typed analytics domain powers terminal reports, deterministic JSON/CSV exports, FastAPI responses, and the dashboard. Money stays in integer cents, timestamps stay UTC-aware, and the browser never reimplements financial or anomaly logic.

All records are fictional. Anomalies are explainable **review signals**, not confirmed fraud and not automated financial decisions.

## What it demonstrates

- Deterministic generation of 1 to 1,000,000 fictional Canadian transactions.
- A normalized PostgreSQL schema with composite merchant-location identity, constraints, indexes, atomic imports, and post-import validation.
- Exact summary, customer, merchant, and time-series analytics using integer cents and `Decimal` at rate/average boundaries.
- Eight configurable, versioned anomaly rules with stable IDs, measurable evidence, and deterministic ordering.
- A typed, read-only FastAPI surface with validated filters, bounded pagination, deterministic downloads, and sanitized failures.
- A responsive, keyboard-accessible dashboard with loading, empty, error, filter, chart, table, and expandable-evidence states.
- Public-demo safeguards: strict production configuration, trusted hosts, same-origin defaults, rate and size limits, security headers, request IDs, structured logs, and disabled production API docs.
- Automated unit, integration-contract, API, security, repository-hygiene, and real Chromium recruiter-flow tests.

## Architecture

```mermaid
flowchart LR
    G["Deterministic generator"] --> C["Synthetic CSV snapshot"]
    C --> R["Typed repository boundary"]
    P["Normalized PostgreSQL"] --> R
    R --> A["Analytics + versioned anomaly rules"]
    A --> CLI["CLI + deterministic exports"]
    A --> API["Read-only FastAPI"]
    API --> UI["HTML / CSS / JavaScript dashboard"]
```

CSV mode is the zero-infrastructure demo path. PostgreSQL mode uses the same repository contract and analytical interpretation; it never silently falls back to CSV. The web service reads one immutable snapshot at startup and caches bounded, filter-specific report objects.

Read the detailed [architecture](docs/architecture.md), [analytics semantics](docs/analytics.md), [web/API guide](docs/web.md), and [database guide](database/README.md).

## Technology stack

| Layer | Technology | Role |
| --- | --- | --- |
| Language | Python 3.13 locally; 3.11+ supported | Generator, validation, analytics, API, and tooling |
| API | FastAPI, Pydantic, Uvicorn | Typed read-only HTTP boundary |
| Database | PostgreSQL 16 model, psycopg 3 | Normalized optional persistence path |
| Frontend | Semantic HTML, CSS, vanilla JavaScript | Responsive dashboard without a duplicate calculation layer |
| Quality | pytest, HTTPX, Playwright Chromium | Unit, API, integration-contract, and browser coverage |
| Delivery | GitHub Actions, Render Blueprint | Validation lanes and manual portfolio deployment foundation |

The generator itself uses only the Python standard library.

## Verified seed-42 snapshot

The fixed 1,000-row demo is reproducible with `--seed 42`:

| Metric | Verified value |
| --- | ---: |
| Transactions | 1,000 |
| Approved transactions | 886 |
| Approved value | $119,326.11 CAD |
| All-record amount | $134,318.03 CAD |
| Unique internal accounts | 982 |
| Merchant locations | 250 |
| UTC analysis period | 2024-01-01 13:25:06 to 2025-12-31 07:04:55 |
| Review signals | 12: 9 large-transaction, 3 merchant-outlier |

Only `approved` transactions count as completed value. Declined, pending, and reversed records remain operational activity; reversed cents are shown separately because this synthetic schema does not link a reversal to an original purchase.

## Dashboard tour

| Filtered analytics | Explainable evidence | Responsive view |
| --- | --- | --- |
| [![British Columbia filtered metrics](docs/assets/dashboard-filtered.png)](docs/assets/dashboard-filtered.png) | [![Expanded anomaly evidence](docs/assets/anomaly-evidence.png)](docs/assets/anomaly-evidence.png) | [![Mobile dashboard](docs/assets/dashboard-mobile.png)](docs/assets/dashboard-mobile.png) |

Use the [90-second demo script](docs/demo-script.md) for a concise recruiter walkthrough.

## Quick start

From PowerShell in the repository root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m web.cli
```

Open:

- Dashboard: <http://127.0.0.1:8000>
- Interactive API docs in development: <http://127.0.0.1:8000/docs>
- Readiness: <http://127.0.0.1:8000/health/ready>

Press `Ctrl+C` to stop the server. Generated CSVs and reports are ignored by Git.

### Production-style local profile

Production mode disables interactive docs, rejects debug mode and arbitrary CSV paths, and requires an explicit trusted host:

```powershell
$env:TIP_ENVIRONMENT = "production"
$env:TIP_DATA_SOURCE = "csv"
$env:TIP_CSV_PATH = "data/generated/transactions_1000.csv"
$env:TIP_ALLOWED_HOSTS = "127.0.0.1"
$env:TIP_DEBUG = "false"
$env:TIP_BUILD_VERSION = "v1.0.0-local"
.\.venv\Scripts\python.exe -m web.cli
```

This is a hardened public-demo profile, not a claim that the application is suitable for real financial data.

## API overview

| Endpoint | Purpose |
| --- | --- |
| `GET /health/live`, `/health/ready` | Minimal liveness and source readiness |
| `GET /api/summary` | Headline totals and grouped distributions |
| `GET /api/customers` | Paginated customer analytics |
| `GET /api/merchants` | Paginated composite merchant-location analytics |
| `GET /api/time-series` | UTC daily, weekly, monthly, and rolling metrics |
| `GET /api/anomalies` | Paginated explainable review signals |
| `GET /api/anomalies/{anomaly_id}` | One signal and its evidence |
| `GET /api/filters` | Deterministically ordered filter options |
| `GET /api/export/report.json` | Complete deterministic report |
| `GET /api/export/{name}.csv` | Summary, customer, merchant, daily, or anomaly CSV |

Filters include UTC date range, status, account, merchant, city, province, category, anomaly type, and minimum severity. See [docs/web.md](docs/web.md) for parameters, pagination, environment variables, and error contracts.

## Analytics CLI

CSV analytics work completely offline:

```powershell
.\.venv\Scripts\python.exe -m analytics.cli summary --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli anomalies --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli export --csv data\generated\transactions_1000.csv --output reports\milestone3
```

The export command writes `report.json`, `summary.csv`, `customers.csv`, `merchants.csv`, `daily_metrics.csv`, and `anomalies.csv` atomically and refuses to overwrite an existing directory unless explicitly allowed.

## PostgreSQL path

PostgreSQL is optional for the dashboard and required only for the live relational workflow:

```powershell
$env:DATABASE_URL = "postgresql://USERNAME:PASSWORD@localhost:5432/DATABASE_NAME"
.\.venv\Scripts\python.exe -m database.scripts.apply_migrations --database-url $env:DATABASE_URL
.\.venv\Scripts\python.exe -m database.scripts.load_transactions --input data\generated\transactions_1000.csv --database-url $env:DATABASE_URL
.\.venv\Scripts\python.exe -m database.scripts.validate_database --database-url $env:DATABASE_URL --expected-count 1000
$env:TIP_DATA_SOURCE = "postgresql"
.\.venv\Scripts\python.exe -m web.cli
```

Credentials come from arguments or environment variables and are never logged. The database mode does not fall back to CSV. Follow [database/README.md](database/README.md) for first-time setup and safe integration-test isolation.

## Security and observability

- Read-only `GET`, `HEAD`, and `OPTIONS` surface; no uploads, sessions, cookies, or write endpoints.
- Exact host/origin controls, strict CSP and browser security headers, response-size limits, and separate export throttling.
- Bounded pagination, query/body sizes, report cache, and process-local rate-limit state.
- Sanitized errors, masked connection details, allow-listed structured request logs, and a request ID on every response.
- Production startup fails closed on unsafe or incomplete settings.
- Repository hygiene checks reject common secrets, credentials, personal home paths, generated data, and sensitive artifacts.

The full threat model and limitations are in [docs/security.md](docs/security.md). Security concerns should follow [SECURITY.md](SECURITY.md).

## Testing and validation

The release audit on 2026-07-22 recorded **258 passed and 4 skipped** in the full local pytest run. The four skips are PostgreSQL integration tests because this machine has no PostgreSQL server, Docker, or `TEST_DATABASE_URL`. The dedicated Chromium lane contains **6 passing end-to-end flows**. These are local results; the checked-in GitHub Actions workflow has not yet been observed on a remote repository.

```powershell
# Full locally available suite
.\.venv\Scripts\python.exe -m pytest

# Release lanes
.\.venv\Scripts\python.exe -m pytest -m "not integration and not e2e"
.\.venv\Scripts\python.exe -m pytest -m integration
.\.venv\Scripts\python.exe -m pytest -m e2e

# Static and repository checks
.\.venv\Scripts\python.exe -m compileall -q backend database analytics web scripts
node --check web\static\app.js
.\.venv\Scripts\python.exe -m scripts.check_repository_hygiene
git diff --check
```

GitHub Actions is configured with offline, ephemeral PostgreSQL 16, and Chromium jobs. It performs no deployment and connects to no production database.

## Measured local performance

Cold measurements captured on this Windows development machine with Python 3.13.2 and seed-42 CSVs:

| Rows | Strict CSV load | Complete report | Cached repeat |
| ---: | ---: | ---: | ---: |
| 1,000 | 0.177 s | 0.379 s | 0.000076 s |
| 10,000 | 1.581 s | 2.781 s | 0.000116 s |
| 100,000 | 12.199 s | 27.682 s | 0.000062 s |

These are learning-environment observations, not production throughput guarantees. Startup is synchronous and memory-resident; the 100,000-row result motivates future database-side aggregation and explicit refresh semantics.

## Deployment foundation

[`render.yaml`](render.yaml) defines one manually deployed native Python service using a fixed seed-42 CSV. It requests no database, disk, worker, paid resource, or automatic deployment. No public deployment has been created or verified.

Review the provider's current terms and use the owner-operated [Render deployment runbook](docs/deployment.md). Release copy and publication material are in [docs/release-notes-v1.0.0.md](docs/release-notes-v1.0.0.md), [docs/portfolio-copy.md](docs/portfolio-copy.md), and [docs/linkedin-launch-post.md](docs/linkedin-launch-post.md).

## Project map

```text
backend/     deterministic synthetic transaction generator
database/    migrations, importer, validation, and SQL examples
analytics/   typed domain, metrics, anomaly rules, repositories, reports, CLI
web/         FastAPI app, security/observability, service layer, dashboard
e2e/         Playwright Chromium recruiter-flow tests
scripts/     repository hygiene validation
docs/        architecture, analytics, security, deployment, release material
.github/     CI, dependency updates, issue forms, and pull-request template
```

## Limitations and roadmap

This portfolio release uses synthetic historical data and is not financial forecasting, fraud adjudication, or payment processing. It has no authentication, multi-user isolation, write workflow, case management, linked refunds, scheduled refresh, distributed rate limiter, alerting, or uptime guarantee. The public profile is intentionally fixed, read-only, and memory-resident.

See the honest [release roadmap](docs/roadmap.md). Planned directions begin with publication feedback, verified remote PostgreSQL CI, performance/accessibility refinements, and durable synthetic ingestion. Real-time processing remains a later learning milestone, not a v1.0 claim.

## Contributing and license

Contributions must use synthetic data only; start with [CONTRIBUTING.md](CONTRIBUTING.md). The project is available under the [MIT License](LICENSE). Before a public push, replace the explicit `[Repository Owner]` license placeholder with the repository owner's chosen public name.
