# Analytics API and Recruiter Dashboard

The web application is a small read-only presentation layer over the tested Milestone 3 analytics engine. It supports local learning and a hardened synthetic-data public demo; it is not a production payment operation.

Every displayed record is synthetic. An anomaly is a deterministic **review signal**, not proof of fraud and not an automated decision.

## Why FastAPI and plain JavaScript

FastAPI provides typed query validation, explicit response contracts, generated OpenAPI documentation, and simple local startup. The dashboard uses semantic HTML, CSS, and lightweight JavaScript because this milestone does not need a separate Node build, client-side state framework, or duplicated analytics layer.

```text
repository -> immutable transaction snapshot -> validated filters
           -> existing Milestone 3 report -> API presenters -> dashboard
```

The route functions contain no financial or anomaly calculations. `analytics.metrics.rate` supplies rates, `analytics.reports.build_report` owns report semantics, and `analytics.serialization` owns deterministic JSON/CSV content.

## Install and start

From PowerShell in the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m web.cli
```

Then open `http://127.0.0.1:8000`. Press `Ctrl+C` in the terminal to stop the server.

Useful URLs:

| URL | Purpose |
| --- | --- |
| `/` | Responsive analytics dashboard |
| `/docs` | Interactive OpenAPI documentation |
| `/openapi.json` | Machine-readable API contract |
| `/health/live` | Minimal process liveness |
| `/health/ready` | Minimal source readiness |
| `/api/health` | Compatibility alias for readiness |

Interactive documentation is development-only. Production mode returns `404` for `/docs`, `/redoc`, and `/openapi.json`.

The startup command validates and loads the source before starting Uvicorn. Expected configuration failures produce a concise `Web startup failed:` message without a traceback or complete database URL.

## Data-source configuration

### CSV mode

CSV is the default. Its default path is:

```text
data/generated/transactions_1000.csv
```

Override it for one run:

```powershell
.\.venv\Scripts\python.exe -m web.cli --csv data\generated\transactions_10000.csv
```

Or use environment variables:

```powershell
$env:TIP_DATA_SOURCE = "csv"
$env:TIP_CSV_PATH = "data\generated\transactions_10000.csv"
.\.venv\Scripts\python.exe -m web.cli
```

The CSV goes through the existing strict header, timestamp, enum, amount, merchant, and duplicate-ID validation. API metadata reports a repository-relative path for files inside the project and only a filename for files outside it, avoiding disclosure of the developer's absolute home path.

### PostgreSQL mode

PostgreSQL is explicitly selected and has no CSV fallback:

```powershell
$env:TIP_DATA_SOURCE = "postgresql"
$env:DATABASE_URL = "postgresql://tip_app:YOUR_URL_ENCODED_PASSWORD@localhost:5432/transaction_intelligence"
.\.venv\Scripts\python.exe -m web.cli
```

The application uses the existing normalized join and masks credentials in response metadata and errors. This repository has not been live-tested against PostgreSQL on the current machine because PostgreSQL and Docker are unavailable.

Do not place real credentials in source files. Prefer `DATABASE_URL` over `--database-url`, because command-line arguments may appear in shell history or process listings.

### Environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `TIP_ENVIRONMENT` | `development` | `development`, `test`, or strict `production` |
| `TIP_DATA_SOURCE` | `csv` | `csv` or `postgresql` |
| `TIP_CSV_PATH` | `data/generated/transactions_1000.csv` | CSV source; fixed to this path in production |
| `TIP_REPORT_CACHE_SIZE` | `128` | Maximum distinct filter reports, 1-1024 |
| `DATABASE_URL` | none | Required only for PostgreSQL mode |
| `TIP_ALLOWED_HOSTS` | local hosts in development | Comma-separated hostnames; explicit and required in production |
| `TIP_CORS_ORIGINS` | none | Exact browser origins; HTTPS-only in production |
| `TIP_RATE_LIMIT_ENABLED` | `true` | Enable the process-local limiter |
| `TIP_RATE_LIMIT_REQUESTS` | `240` | General API requests per client/window |
| `TIP_EXPORT_RATE_LIMIT_REQUESTS` | `30` | Export requests per client/window; cannot exceed the general limit |
| `TIP_RATE_LIMIT_WINDOW_SECONDS` | `60` | Fixed-window duration, 1-3600 seconds |
| `TIP_MAX_QUERY_STRING_BYTES` | `2048` | Maximum encoded query size |
| `TIP_MAX_REQUEST_BODY_BYTES` | `16384` | Maximum declared body size (the API remains read-only) |
| `TIP_MAX_EXPORT_BYTES` | `5000000` | Maximum generated export size |
| `TIP_HOST` | `127.0.0.1` locally | Bind address; production defaults to `0.0.0.0` |
| `TIP_PORT` / `PORT` | `8000` | Listening port; `TIP_PORT` takes precedence |
| `TIP_DEBUG` | `false` | Debug mode; rejected in production |
| `TIP_TRUST_PROXY_HEADERS` | `false` | Trust configured proxy headers |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Uvicorn proxy allow-list |
| `TIP_BUILD_VERSION` | `local` | Safe 1-64 character release label shown by health checks |
| `TIP_LOG_LEVEL` | `INFO` | Standard Python log level |

`.env.example` contains placeholders only. Python does not automatically load `.env`; set variables in PowerShell or use your own safe environment tooling.

## API endpoints

| Endpoint | Response |
| --- | --- |
| `GET /health/live` | Status, application version, and build label |
| `GET /health/ready` | Liveness fields plus configured source type when loaded |
| `GET /api/health` | Compatibility alias for readiness |
| `GET /api/summary` | Overview metrics plus status/province distributions |
| `GET /api/customers` | Paginated customer metrics |
| `GET /api/merchants` | Paginated merchant-location metrics |
| `GET /api/time-series` | Daily, weekly, monthly, rolling, hour, and weekday metrics |
| `GET /api/anomalies` | Paginated anomaly list and type/severity counts |
| `GET /api/anomalies/{anomaly_id}` | One explainable signal with evidence |
| `GET /api/filters` | Sorted available filter values and source range |
| `GET /api/export/report.json` | Deterministic complete report |
| `GET /api/export/{report_name}.csv` | Existing deterministic report CSV |

CSV report names are `summary`, `customers`, `merchants`, `daily_metrics`, and `anomalies`.

## Filters

Transaction filters apply before analytics:

- `start_date` and `end_date`: inclusive UTC calendar dates;
- `status`;
- `account_id`;
- `merchant_id`;
- `city`;
- `province`;
- `category`.

Anomaly list/export filters apply after the existing rules run:

- `anomaly_type`;
- `minimum_severity` (`low`, `medium`, or `high`).

Example:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/summary?province=BC&status=approved"
Invoke-RestMethod "http://127.0.0.1:8000/api/anomalies?minimum_severity=medium&page=1&page_size=25"
```

Customer and merchant pages default to 25 records and allow at most 100. Customer sorting supports `account_id` and `successful_spend`; merchant sorting supports `merchant_location` and `successful_revenue`. Stable secondary keys make ties deterministic.

Invalid dates, enums, location pairs, ranges, sorts, and page sizes return concise `400` or `422` JSON errors. Validation responses omit the rejected raw input value.

## Dashboard behavior

The default view is arranged from decision summary to operational detail:

1. approved value, volume, approval rate, reversals, customers, merchant locations, and review-signal count;
2. daily approved volume and value;
3. status/geographic mix and highest-volume customers/merchant locations;
4. anomaly type distribution and expandable evidence;
5. filtered deterministic downloads.

Filters are evaluated on the server. The browser formats cents for display using integer quotient/remainder logic and uses numerical scaling only for SVG geometry. It never recalculates approved totals, rates, rolling windows, favorites, or anomalies.

The page includes semantic landmarks, explicit labels, keyboard focus styling, status/alert regions, loading/empty/error states, reduced-motion support, and table scroll containers. Layout breakpoints cover narrow phones through desktop without page-level horizontal overflow.

## Snapshot, caching, and larger files

The selected repository is read once when the application starts. Every widget therefore sees one consistent immutable snapshot. Editing the CSV while the server is running does not change the current data; restart the server to reload it.

The report creation timestamp is fixed when that snapshot is loaded. Repeated exports from one running process are therefore byte-for-byte deterministic for the same filters; restarting intentionally records a new creation timestamp while leaving analytical values deterministic.

Reports are cached by the complete validated transaction-filter object. Anomaly type and severity narrow the cached report without changing rule results. The bounded cache evicts the least recently used entry after `TIP_REPORT_CACHE_SIZE` distinct transaction-filter combinations.

The current PostgreSQL mode also loads a complete snapshot to preserve exact parity with CSV mode. This is understandable and safe for the supported synthetic datasets, but a future production service should push more filtering/aggregation into PostgreSQL and introduce explicit refresh/version semantics.

### Local CSV benchmark

The following cold-start measurements were recorded on this Windows development machine on 2026-07-22 with Python 3.13.2 and deterministic seed-42 CSV files. `Load` covers strict CSV parsing; `analyze` constructs the complete unfiltered report; `cached repeat` requests the same report again.

| Rows | Load | Analyze | Cached repeat |
| ---: | ---: | ---: | ---: |
| 1,000 | 0.177 s | 0.379 s | 0.000076 s |
| 10,000 | 1.581 s | 2.781 s | 0.000116 s |
| 100,000 | 12.199 s | 27.682 s | 0.000062 s |

These are local learning-environment observations, not production throughput guarantees. Startup remains synchronous and memory-resident; the 100,000-row result shows why a later production iteration should add database-side queries, background refresh, and measured capacity targets.

## Tests

Run focused web checks:

```powershell
.\.venv\Scripts\python.exe -m pytest web\tests
```

Run everything:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m compileall -q backend database analytics web
node --check web\static\app.js
```

Install Chromium once and run the release flow:

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -m e2e
```

The browser suite starts a real local server, generates its own seed-42 fixture, and verifies headline metrics, filtering/reset/empty state, expandable anomaly evidence, JSON download, safe API failures, and page-level overflow at 320, 375, and 768 pixels.

PostgreSQL integration tests still require a safe `TEST_DATABASE_URL` whose database name contains `test`.

## Production profile and security

`TIP_ENVIRONMENT=production` fails startup when debug is enabled, an explicit allowed host is absent, an arbitrary CSV path is selected, or a command-line source override is attempted. Production disables interactive API docs. Every response receives CSP, frame, MIME, referrer, permissions, cross-origin isolation, request-ID, and cache-policy headers; HSTS is added in production.

Dashboard HTML, health, and API responses use `Cache-Control: no-store`. Versioned-by-deployment CSS and JavaScript under `/static/` may be cached for one hour; a new deploy replaces the running service and old assets naturally age out.

Only `GET`, `HEAD`, and `OPTIONS` are accepted. Same-origin is the default browser policy, CORS is an exact optional allow-list, pagination is capped at 100, requests/exports are separately rate-limited, and generated exports are size-bounded. Expected and unexpected errors are sanitized. Structured request logs use route templates and omit query values, headers, bodies, records, filesystem paths, and database URLs.

See [security.md](security.md) for the threat model and [deployment.md](deployment.md) for the manual Render runbook.

## Deployment status and limitations

The application was not deployed by this milestone. It binds to `127.0.0.1` by default; `render.yaml` is an account-owner-operated, manual-deploy Blueprint for one fixed-CSV service and no database.

It has no authentication, authorization, multi-user isolation, audit trail, write APIs, case management, scheduled refresh, distributed rate limiter, alerting, or uptime guarantee. The in-process protections are proportionate to an immutable synthetic portfolio demo, not sensitive financial data.
