# Transaction Analytics and Rule-Based Anomaly Detection

Milestone 3 analyzes the synthetic transaction data without requiring a live database. It provides the same typed business logic for CSV and PostgreSQL inputs, deterministic metrics, explainable review flags, and JSON/CSV exports.

An anomaly in this project means **flagged for review**. It is not proof of fraud, wrongdoing, or a real financial loss.

## Architecture

```text
Milestone 1 CSV --------> CSV repository -----------+
                                                    |
Milestone 2 PostgreSQL -> PostgreSQL repository ----+--> immutable Transaction models
                                                          |
                                                          +--> summary/grouped metrics
                                                          +--> customer analytics
                                                          +--> merchant analytics
                                                          +--> UTC time analytics
                                                          +--> explainable rules
                                                          |
                                                          +--> terminal / JSON / CSV
```

Repositories handle file or database access. The analytical functions receive only immutable `Transaction` objects, so they do not know whether a record came from `csv.DictReader` or a PostgreSQL cursor.

CSV mode reuses Milestone 2's strict validation for exact headers, positive integer cents, supported enum values, UTC timestamps, unique IDs, and consistent merchants. PostgreSQL mode uses the existing normalized tables and an inner join on `(merchant_id, city, province)`.

## Money and rounding policy

- Stored and summed money always remains integer cents.
- Average and median cents use `Decimal`, never binary `float`.
- Averages round to `0.01` cent with `ROUND_HALF_UP`.
- Rates use `Decimal` and round to four decimal places as 0-to-1 values.
- Dollar strings appear only in terminal or serialized presentation.
- Geographic calculations may use floating-point trigonometry because they are approximate distances, not money.

For example, `1234` cents is formatted as `$12.34 CAD` only at the report boundary.

## Financial-status interpretation

The source supports `approved`, `declined`, `pending`, and `reversed`.

- **Successful/completed:** only `approved`.
- **Approved spend/revenue:** sum of approved transaction cents.
- **All-record activity:** includes every status and is clearly labelled separately.
- **Failed authorization:** currently `declined`; therefore `failed_count` equals `decline_count` until the source adds another failure status.
- **Refund/reversal proxy:** `reversed`. The generator does not link a reversal to an original purchase, so reversed cents are reported separately and are not subtracted from approved spend.
- **Pending:** activity only; it is neither successful nor failed.

This avoids treating declined or pending attempts as completed customer spending.

## Summary and grouped metrics

Summary metrics include:

- total transaction count and all-record amount;
- approved transaction count and approved value;
- all-record and approved average/median cents;
- minimum and maximum all-record amounts;
- earliest and latest UTC timestamps;
- unique account count;
- unique merchant-location count.

Each grouped row reports all-record count/cents and approved count/cents. Groups are emitted in lexical key order for:

- status;
- payment method;
- channel;
- merchant location;
- merchant category;
- province;
- city.

## Customer analytics

Each account reports activity, approved spend statistics, first/latest time, merchant-location diversity, channel mix, approval/decline rates, failures, and reversal/refund volume.

Mobile and online channels both count as online; only `in_store` is in-person.

Favorite merchant location and category use approved transactions only. Ties are resolved exactly in this order:

1. highest approved transaction count;
2. highest approved amount in cents;
3. lexical merchant-location or category key.

An account with no approved purchases has `null`/blank purchase averages, medians, ranges, and favorites. The software does not invent zero-dollar purchases.

## Merchant analytics

Merchant identity is always the composite key:

```text
merchant_id + city + province
```

Distinct locations sharing a merchant ID are never collapsed. Each location reports transaction/approved counts, approved revenue, average/median approved purchase, unique customers, reversal/refund metrics, decline/failure metrics, its period, and approved volume/revenue for each active UTC date.

## Time analytics

The reporting timezone is UTC.

- Daily global series fills every missing date between the first and latest record with zeros.
- Weeks start Monday and are labelled by their Monday date.
- Months are labelled by the first day of the month.
- Hour-of-day includes all `00` through `23` buckets.
- Day-of-week is ordered Monday through Sunday.
- Weekday/weekend reports counts and approved cents separately.
- Merchant daily series lists active dates only to avoid huge sparse per-merchant exports.

Rolling windows use trailing calendar days and **include the current day**:

- 7-day: `[current day - 6, current day]`
- 30-day: `[current day - 29, current day]`

Both rolling count and approved amount use the zero-filled global daily series.

## Anomaly configuration defaults

All rules have versioned identifiers in the exported configuration. Defaults are:

| Setting | Default | Interpretation |
| --- | ---: | --- |
| Large transaction | `50,000` cents | Derived from the generator's `60,000`-cent maximum; targets its upper retail range. |
| Spending-spike history | `5` approved transactions | Minimum strictly earlier history. |
| Spending-spike MAD multiplier | `6` | Median plus six median absolute deviations. |
| Zero-MAD fallback | `max(median × 3, median + 10,000 cents)` | Handles identical historical amounts. |
| Decline burst | `3` declines in `10` minutes | Inclusive rolling window. |
| High refund frequency | At least `10` records, `3` reversals, rate `20%` | Applied separately to accounts and merchant locations. |
| Rapid purchases | `3` approvals in `300` seconds | Inclusive rolling window. |
| Improbable travel | More than `900 km/h` | Uses consecutive approved transactions. |
| Merchant outlier samples | `5` approved transactions and `5` peers | Peers must be in the same category. |
| Merchant outlier multiplier | `5` MAD | Tests average approved size and approved count. |
| Duplicate-looking interval | `120` seconds | Whole cluster must fit inside the interval. |

### A. Large transaction

Flags approved transactions at or above the threshold. Declined, pending, and reversed rows do not trigger this rule.

### B. Account spending spike

For each account, approved rows are ordered by UTC timestamp and ID. The baseline uses only strictly earlier timestamps; simultaneous transactions do not baseline one another. It compares the current amount with the prior median plus a configurable multiple of median absolute deviation. Evidence contains history count, median, MAD, and effective threshold.

### C. Multiple declines

Uses a rolling per-account window. One anomaly is emitted when a burst first reaches the threshold. Further declines in the same active burst do not create duplicates; the rule re-arms only after the window falls below threshold.

### D. High refund frequency

Evaluates accounts and merchant locations separately. Both minimum transaction count and minimum reversal count must be met before the rate can trigger, avoiding one-refund/tiny-sample flags.

### E. Rapid purchases

Uses the same one-emission-per-active-burst policy for approved transactions. Evidence lists the transactions present when the threshold is first reached; it does not emit every pair.

### F. Improbable location movement

Compares consecutive approved transactions for an account. A fixed in-code latitude/longitude table covers only the 18 generated cities. Great-circle distance and implied speed are approximate; no geocoding service or network call is used. Same-city pairs are skipped.

### G. Merchant outlier

Compares sufficiently sampled merchant locations only with sufficiently sampled peers in the same merchant category. It uses robust median/MAD upper thresholds for average approved amount and approved transaction volume. A zero-MAD population uses a deterministic two-times/minimum-delta fallback.

### H. Duplicate-looking transactions

Groups different transaction IDs that share account, merchant location, amount, status, and close timestamps. One anomaly represents the whole bounded cluster. Exact repeated IDs are data-integrity failures handled before analytics and are not this rule.

## Severity

Every severity comes from the ratio of observed evidence to its rule threshold:

- `low`: at least the threshold but below `1.5×`;
- `medium`: at least `1.5×` but below `2×`;
- `high`: `2×` or more.

Zero-elapsed-time movement between cities is `high` because implied speed is unbounded. Severity is never random.

## CLI

Generate a deterministic source CSV:

```powershell
.\.venv\Scripts\python.exe -m backend.app.transaction_generator --count 1000 --seed 42 --output data\generated\transactions_1000.csv
```

Run CSV analytics:

```powershell
.\.venv\Scripts\python.exe -m analytics.cli summary --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli customers --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli merchants --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli time --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli anomalies --csv data\generated\transactions_1000.csv
.\.venv\Scripts\python.exe -m analytics.cli export --csv data\generated\transactions_1000.csv --output reports\milestone3
```

Use PostgreSQL instead:

```powershell
.\.venv\Scripts\python.exe -m analytics.cli summary --database-url $env:DATABASE_URL
```

`--csv` and `--database-url` are mutually exclusive. When neither is supplied, database mode uses `DATABASE_URL` or returns a clear error. Database URLs are masked in metadata and are never printed with credentials.

Use `--limit` on customer, merchant, time, and anomaly terminal views. Use `--large-threshold-cents` for a quick large-rule override.

For complete overrides, pass `--config rules.json`. Decimal settings must be JSON strings to prevent a binary-float configuration boundary:

```json
{
  "large_transaction_threshold_cents": 45000,
  "refund_rate_threshold": "0.25",
  "improbable_travel_speed_kmh": "850"
}
```

Use a fixed timezone-aware timestamp for byte-stable tests or reruns:

```powershell
--report-timestamp 2026-07-20T00:00:00Z
```

## Exports

The export command produces:

- `report.json`
- `summary.csv`
- `customers.csv`
- `merchants.csv`
- `daily_metrics.csv`
- `anomalies.csv`

All files are prepared in a sibling staging directory. A new report directory is published only after every file succeeds. An existing directory is refused unless `--overwrite` is explicit; overwrite atomically replaces only the six known report files and preserves unrelated files.

`reports/` is ignored by Git.

## PostgreSQL integration tests

Live parity tests use `TEST_DATABASE_URL`, require the database name to contain `test`, create a random schema, and remove only that schema. They compare typed CSV and PostgreSQL records plus anomaly output.

```powershell
$env:TEST_DATABASE_URL = "postgresql://tip_app:YOUR_URL_ENCODED_PASSWORD@localhost:5432/transaction_intelligence_test"
.\.venv\Scripts\python.exe -m pytest -m integration
```

Without PostgreSQL, these tests skip. CSV analytics remain fully functional and testable.

## Seed-42 CSV sample results

The following were produced from the deterministic 1,000-row CSV, not a live PostgreSQL query:

```text
Transactions: 1,000
All-record amount: $134,318.03 CAD
Approved transactions: 886
Approved value: $119,326.11 CAD
Average all-record amount: 13,431.80 cents
Median all-record amount: 10,467.00 cents
Unique accounts: 982
Unique merchant locations: 250
UTC period: 2024-01-01T13:25:06Z through 2025-12-31T07:04:55Z
Anomalies: 12 total (9 large transaction, 3 merchant outlier)
```

Counts can change when rule configuration changes. A fixed report timestamp affects metadata only, not analytical results.

## Limitations

- The data is synthetic and is not calibrated for fraud detection.
- Most seed-42 accounts have little history, so account-history rules rarely trigger in that sample.
- Reversed rows are not linked to original approvals.
- City-center distance is approximate and ignores actual travel route, device location, and time zones.
- A robust statistical outlier can be legitimate.
- No rule produces a fraud verdict or automated enforcement action.
- PostgreSQL-backed parity cannot be claimed when `TEST_DATABASE_URL` is unavailable.
