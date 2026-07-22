# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

No unreleased changes are currently documented.

## [1.0.0] - 2026-07-22

### Added

- Deterministic synthetic Canadian transaction generation with integer-cent money and UTC timestamps.
- Normalized PostgreSQL merchant-location and transaction tables, constraints, indexes, migrations, atomic CSV import, validation, and learning queries.
- Typed summary, customer, merchant, and UTC time-series analytics for CSV and PostgreSQL repository modes.
- Eight configurable, versioned, explainable anomaly rules with deterministic identifiers and evidence.
- Terminal summaries plus atomic deterministic JSON and CSV report exports.
- Read-only FastAPI endpoints, server-side filtering, bounded pagination, and an accessible responsive dashboard.
- Local CSV benchmarks for 1,000, 10,000, and 100,000 deterministic rows.
- A manual Render Blueprint for one fixed-data portfolio web service.

### Security

- Strict production configuration, trusted-host and origin policies, CSP and browser security headers.
- Request, query, body, response, pagination, cache, and rate-limit bounds appropriate to a small public demo.
- Sanitized API failures, masked connection details, request IDs, and allow-listed structured logs.
- Read-only HTTP methods and no uploads, accounts, sessions, cookies, or administrative actions.
- Repository hygiene checks for common secrets, credentials, personal home paths, and generated artifacts.

### Testing

- Unit and contract coverage for generation, import validation, metrics, anomaly rules, reports, API behavior, security, observability, and configuration.
- Isolated PostgreSQL integration tests that require a database name containing `test`.
- Six Playwright Chromium recruiter-flow tests covering metrics, filtering, empty states, evidence, downloads, safe errors, and responsive overflow.
- GitHub Actions definitions for offline, ephemeral PostgreSQL 16, and Chromium lanes.

### Documentation

- Architecture, analytics semantics, database setup, web/API, security, deployment, demo, contribution, roadmap, and release guides.
- Verified screenshots captured from the real seed-42 application.
- GitHub release notes, portfolio/resume copy, and a student-oriented LinkedIn launch draft.

### Known limitations

- All records are synthetic; the platform is not approved for real financial or personal data.
- Anomaly signals require human review and are not fraud conclusions or automated decisions.
- The public profile is fixed, read-only, single-process, and memory-resident.
- PostgreSQL integration was not available on the local release-audit machine; those tests skipped locally rather than connecting to an unknown database.
- The GitHub Actions workflow and Render Blueprint are configured but had not been run remotely at release preparation time.
