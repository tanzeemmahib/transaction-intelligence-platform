# Transaction Intelligence Platform v1.0.0

Version 1.0.0 is the first public portfolio release of a synthetic, read-only transaction analytics platform. It demonstrates an end-to-end path from reproducible data generation through relational storage, exact analytics, an HTTP API, and a responsive review console.

## Highlights

- **Analytics engine:** immutable typed transactions feed summary, customer, merchant-location, and UTC time-series metrics. Completed value includes only approved records, and monetary calculations never use binary floating point.
- **Explainable anomaly detection:** eight deterministic rules produce versioned review signals with reasons, severity, context, and measurable evidence. Signals are not proof of fraud.
- **FastAPI and dashboard:** validated server-side filters, bounded pagination, deterministic ordering, expandable evidence, accessible states, and responsive layouts reuse the same analytics layer as the CLI.
- **Deterministic exports:** one report contract produces terminal output, `report.json`, and five focused CSV files. Atomic writes and overwrite protection reduce partial or accidental output.
- **CSV and PostgreSQL modes:** CSV is the no-infrastructure default; PostgreSQL uses the normalized Milestone 2 schema through the same repository boundary with no silent fallback.

## Security and observability

The public profile is intentionally read-only and synthetic. Production configuration fails closed on debug mode, missing trusted hosts, arbitrary CSV paths, or command-line source overrides. The API applies same-origin defaults, restrictive security headers, request/export limits, rate limits, response-size bounds, sanitized errors, and masked connection details.

Every response receives a request ID. Structured request logs contain only allow-listed operational fields such as method, route template, status, duration, source type, and cache outcome; they omit query values, records, headers, bodies, filesystem paths, and database URLs.

## Validation evidence

The local release audit recorded:

- 258 passing pytest tests and 4 skipped PostgreSQL integration tests;
- 6 passing Playwright Chromium recruiter-flow tests;
- successful Python compilation, JavaScript syntax checking, repository-hygiene scanning, and production-mode smoke testing.

The integration skips are deliberate: no safe local PostgreSQL instance or `TEST_DATABASE_URL` was available. GitHub Actions includes a PostgreSQL 16 service-container lane, but that workflow had not yet been observed on a remote repository when these notes were prepared.

## Deployment foundation

`render.yaml` describes one manually deployed native Python web service. The build generates the fixed 1,000-row seed-42 CSV and provisions no database, disk, worker, paid resource, or automatic deployment. No live service or deployment URL is claimed by this release material.

## Known limitations

- Synthetic historical records only; no real customer or payment credentials.
- Review console only: no authentication, write workflow, case management, scheduled refresh, or multi-user isolation.
- Process-local cache and rate limits; no distributed operational guarantees.
- Full PostgreSQL mode loads one immutable in-memory snapshot for analytical parity.
- No machine learning, automated fraud verdict, or adverse-decision workflow.

See the [README](../README.md), [security model](security.md), [deployment runbook](deployment.md), and [roadmap](roadmap.md) before publishing or deploying.
