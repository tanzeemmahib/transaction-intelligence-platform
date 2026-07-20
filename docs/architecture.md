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

This repository currently ends at PostgreSQL storage, import, validation, and learning queries. An API, frontend, Docker deployment, authentication, machine learning, and anomaly detection remain outside Milestone 2.
