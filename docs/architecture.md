# Architecture

## Milestone 2 data flow

```text
synthetic CSV
    |
    v
offline header and row validation
    |
    v
one PostgreSQL transaction
    |-- insert/verify merchant locations
    |-- batch-insert transactions
    |-- commit everything, or roll back everything
    |
    v
post-import invariant validation and SQL analysis
```

The importer validates the complete CSV before connecting to PostgreSQL. Database constraints then provide a second, independent safety layer. This is defence in depth: application validation produces friendly errors, while database constraints protect integrity regardless of which client writes data.

## Normalized relationship

The generator assigns one stable merchant ID to a fictional brand but permits transactions in multiple Canadian cities. A `merchants` row therefore represents a merchant location and uses `(merchant_id, city, province)` as its primary key. `transactions` uses the same columns as a composite foreign key.

Merchant name and category live only in `merchants`; transaction-specific attributes live in `transactions`. This avoids repeating descriptive merchant data while preserving the CSV's location exactly.

## Milestone boundary

Milestone 2 ends at PostgreSQL storage, import, validation, and learning queries.

## Milestone 3 analytics flow

```text
CSV repository ---------+
                        +--> immutable UTC Transaction models
PostgreSQL repository --+          |
                                   +--> pure deterministic metrics
                                   +--> configurable explainable rules
                                   +--> report composition
                                              |
                                              +--> terminal
                                              +--> deterministic JSON
                                              +--> staged CSV export set
```

The repository protocol isolates file/database access from analytics. Both repositories produce the same domain objects and deterministic ordering. Business functions perform no I/O and can be tested with small explicit fixtures.

Approved records represent completed value. Declined, pending, and reversed records remain visible as operational activity but never become approved spend. Reversed amounts are reported separately because the source has no original-transaction link.

Global UTC daily metrics fill missing dates before inclusive trailing 7-day and 30-day calculations. Anomaly rules use versioned configuration, deterministic IDs, measurable evidence, and stable ordering. They produce review flags, not fraud claims.

No database migration was needed for Milestone 3. The existing normalized tables already contain every required analytical field.

## Current milestone boundary

Milestone 3 ends at local analytics, explainable anomaly flags, and report exports.

## Web application flow

```text
TIP_DATA_SOURCE=csv (default) --> CsvTransactionRepository -------+
                                                                 |
TIP_DATA_SOURCE=postgresql ----> PostgresTransactionRepository ---+
                                                                 v
                                                   immutable startup snapshot
                                                                 |
                                      validated server-side transaction filters
                                                                 |
                                      bounded filter-keyed report cache
                                                                 |
                                           Milestone 3 build_report()
                                                                 |
                      +-------------------+----------------------+------------------+
                      v                   v                      v                  v
                typed JSON API      deterministic files    dashboard data     anomaly detail
```

The web layer does not reimplement approved-value, customer, merchant, time-series, or anomaly calculations. It filters immutable `Transaction` objects, invokes the existing report builder, and maps typed domain results into explicit HTTP contracts.

CSV is the default local source. PostgreSQL must be selected explicitly and never falls back to CSV after a connection or configuration failure. The source is loaded once at startup. Reports are cached by the complete immutable filter key with a bounded least-recently-used policy; different filter sets cannot reuse incorrect results.

The browser contains presentation behavior only: API calls, integer-safe CAD formatting, SVG geometry, tables, disclosure controls, and visible state management. It does not calculate financial totals, rates, favorites, rolling windows, or anomaly rules.

## Public demo request flow

```text
managed TLS / reverse proxy
          |
          v
explicit host + origin policy
          |
          v
method, query, body, API/export rate limits
          |
          v
typed route validation --> immutable seed-42 snapshot --> bounded report cache
          |                                                |
          +--------------- existing report builder <------+
          |
          v
size-bounded JSON/CSV or semantic HTML
          |
          +--> security headers
          +--> request ID
          +--> one allow-listed structured log event
```

Production configuration fails closed: debug and API documentation are disabled, hosts are explicit, CSV mode is pinned to the deterministic demonstration path, and source overrides must come from server-side environment variables. Liveness proves only that the process answers; readiness proves that the configured immutable source loaded.

The public runtime remains one read-only process. Its report cache and fixed-window rate limiter are deliberately bounded but process-local. Render terminates TLS and supplies the port; no database, disk, worker, user session, or secret is required for the fixed CSV demonstration.

## Release validation architecture

GitHub Actions separates three concerns:

1. offline Python/API tests, compilation, JavaScript syntax, CLI smoke tests, repository hygiene, and whitespace checks;
2. migrations and marked integration tests against an ephemeral PostgreSQL 16 service database whose name contains `test`;
3. a real headless Chromium flow against a generated seed-42 CSV and live local Uvicorn process.

Integration fixtures retain the existing random-schema isolation and delete only their own schema. The workflow has read-only repository permissions, uploads no transaction/report artifacts, and performs no deployment.

## Current boundary

The repository now includes a public-demo-ready read-only API/dashboard configuration and a manual hosting Blueprint, but this milestone did not deploy it. Authentication, authorization, cross-user isolation, case management, writes, machine learning, external AI services, distributed abuse prevention, and automated enforcement remain out of scope. See `docs/security.md` for the threat model.

## v1.0 public presentation boundary

The portfolio release adds documentation and verified media around the existing system without introducing another runtime layer:

```mermaid
flowchart TB
    Owner["Repository owner"] -->|manual review and push| GH["GitHub repository"]
    GH --> CI["Offline + PostgreSQL + Chromium workflow definitions"]
    GH -->|manual Blueprint action| Render["Single fixed-CSV Render service"]
    Render --> Browser["Read-only public dashboard"]
    Browser -->|GET only| API["Hardened FastAPI boundary"]
    API --> Snapshot["Immutable seed-42 analytics snapshot"]
```

Nothing in the repository pushes, releases, or deploys automatically. `render.yaml` has automatic deployment disabled and creates no database. The release screenshots in `docs/assets/` were captured from the real application using the fixed synthetic CSV and production-style local settings; they are documentation artifacts, not a separate mock interface.

Future direction is tracked in [roadmap.md](roadmap.md). New write paths, real users, or sensitive data would cross the current trust boundary and require a fresh authentication, authorization, privacy, retention, audit, and operations design before implementation.
