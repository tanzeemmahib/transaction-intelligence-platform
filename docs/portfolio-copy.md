# Portfolio copy

## One-line description

A synthetic, read-only transaction intelligence platform that combines deterministic Python data generation, normalized PostgreSQL storage, exact analytics, explainable anomaly rules, a typed FastAPI API, and a responsive review dashboard.

## Resume bullets

- Built a typed Python analytics platform for a deterministic 1,000-row Canadian transaction snapshot, calculating exact integer-cent metrics across 982 synthetic accounts and 250 composite merchant locations.
- Implemented eight configurable, versioned anomaly rules with deterministic evidence, plus a read-only FastAPI/dashboard layer and atomic JSON/CSV reporting that reuse one analytics domain.
- Established 258 passing local tests and 6 passing Playwright Chromium flows, with isolated PostgreSQL integration tests, repository hygiene checks, security headers, bounded requests/exports, structured request logging, and three GitHub Actions validation lanes.

## LinkedIn Projects description

Transaction Intelligence Platform is an end-to-end learning project for deterministic synthetic payments data. A standard-library generator produces fictional Canadian transactions; PostgreSQL migrations normalize merchant locations and transactions; a typed Python engine calculates summary, customer, merchant, and UTC time-series metrics; and eight explainable rules emit review signals with evidence. FastAPI exposes the same domain through validated, read-only endpoints, while a responsive dashboard supports filters, deterministic downloads, and anomaly inspection. The project emphasizes integer-cent money, timezone-aware timestamps, reproducibility, relational integrity, safe failures, structured observability, and automated tests. It is intentionally synthetic and is not a fraud decision system.

## 30-second recruiter explanation

This project shows how I connect data modelling, backend engineering, analytics, and testing. It generates a reproducible synthetic transaction dataset, can import it into a normalized PostgreSQL schema, and analyzes it through one typed Python layer. The CLI, deterministic exports, FastAPI API, and dashboard all reuse that same logic. I also added eight explainable anomaly rules, public-demo security controls, isolated database tests, and real Chromium user-flow tests. It is read-only and synthetic by design.

## 90-second technical walkthrough

The generator streams deterministic CSV rows using a local seeded random source, positive integer cents, fixed UTC bounds, and constrained fictional merchant templates. The database separates merchant locations from transactions and preserves `merchant_id + city + province` as the location identity, enforced by a composite foreign key.

CSV and PostgreSQL repositories both produce immutable typed transaction objects. Pure functions then calculate all-record activity, approved value, customer and merchant statistics, continuous UTC time series, and rolling windows. Eight deterministic anomaly rules use only measurable evidence and stable configuration; they produce review signals rather than fraud labels.

The service layer loads one snapshot, fixes its report timestamp, and caches bounded filter-specific reports. FastAPI validates filters and pagination, presenters serialize `Decimal` and cents explicitly, and vanilla JavaScript only renders server-calculated results. Production settings disable interactive docs, constrain hosts/origins/methods/sizes/rates, sanitize errors, and produce allow-listed request logs. pytest covers domain and API behavior, PostgreSQL tests require an isolated test database, and Playwright exercises the real dashboard in Chromium.

## Likely interview questions

### 1. Why are amounts stored as integer cents?

Binary floating point cannot exactly represent many decimal fractions. Integer addition and comparison are exact, so storage and totals remain stable; `Decimal` is used only where averages or rates require fractional values.

### 2. Why is merchant identity composite?

One synthetic merchant brand can appear in several cities. The tuple `merchant_id + city + province` preserves each location instead of incorrectly collapsing them into one merchant row or metric.

### 3. How do you prevent analytics drift between the CLI and dashboard?

Both source modes normalize into the same immutable transaction model. Pure analytics/report functions run once behind a repository and service boundary; route handlers and JavaScript only validate or present their results.

### 4. How are anomaly results explainable and deterministic?

Each rule has typed thresholds and a versioned identifier. It emits stable IDs, ordered evidence, a measurable severity, and a human-readable reason. Tests cover positive, negative, boundary, tie-break, and future-leakage cases.

### 5. What would need to change before real data or write workflows?

The system would need a new security and privacy design: authentication, authorization, tenant isolation, auditing, retention, encryption review, abuse controls, operational monitoring, and a formal human-decision policy. The current public profile should not simply receive sensitive data.
