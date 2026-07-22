# Release roadmap

This roadmap is a learning direction, not a delivery promise. Versions have no dates, and each item should be validated before it becomes a release claim.

## v1.0.0 — portfolio release

- Public synthetic analytics dashboard and read-only API.
- Summary, customer, merchant-location, and UTC time analytics.
- Eight explainable rule-based anomaly signals.
- Deterministic JSON/CSV reports.
- Public-demo security hardening and structured request logging.
- Offline, PostgreSQL-integration, and Chromium CI definitions.
- Manual Render deployment foundation.

## v1.1.0 — publication feedback

- Observe and verify the GitHub PostgreSQL and browser CI lanes on the public remote.
- Fix deployment issues discovered during an owner-operated publication.
- Improve measured performance and accessibility based on evidence.
- Add lightweight dependency and browser-compatibility review notes.

## v1.2.0 — durable synthetic ingestion

- Introduce an explicit ingestion API for synthetic transactions only.
- Add idempotency keys and durable PostgreSQL processing state.
- Define authentication and authorization before enabling any write path.
- Preserve immutable audit context for accepted and rejected events.

## v1.3.0 — background processing

- Process synthetic events outside the request path.
- Add bounded retries, failed-event handling, and restart recovery.
- Measure queue delay, processing success, and recovery behavior.

## v1.4.0 — live review experience

- Stream synthetic dashboard updates with Server-Sent Events.
- Add an explainable combined risk score while preserving individual rule evidence.
- Define refresh and snapshot consistency semantics.

## v2.0.0 — real-time synthetic monitoring study

- Complete a real-time synthetic transaction monitoring pipeline.
- Publish load-test methodology and reproducible results.
- Demonstrate failure recovery and data-consistency evidence.

Machine learning is intentionally absent from this roadmap until a justified problem, suitable data, evaluation design, and human-review policy exist. Real financial data remains out of scope.
