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

This repository now ends at local analytics, explainable anomaly flags, and report exports. A web dashboard, API, authentication, machine learning, external AI services, automated enforcement, and production deployment remain outside Milestone 3.
