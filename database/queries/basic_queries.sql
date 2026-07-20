-- BASIC QUERY 1: SELECT specific columns from a table.
-- This is the starting point for inspecting payment records without returning every column.
SELECT transaction_id, occurred_at_utc, amount_cents, status
FROM transactions;

-- BASIC QUERY 2: WHERE filters rows to declined transactions.
-- A payments team may inspect declines separately from successful transaction count.
SELECT transaction_id, account_id, amount_cents, payment_method, channel
FROM transactions
WHERE status = 'declined';

-- BASIC QUERY 3: ORDER BY and LIMIT find the ten largest transactions.
-- Large values can deserve operational review; this does not imply fraud.
SELECT transaction_id, amount_cents, currency
FROM transactions
ORDER BY amount_cents DESC
LIMIT 10;

-- BASIC QUERY 4: Aliases make display columns easier to read.
-- Dividing by numeric 100.0 creates a dollar display value; cents remain unchanged in storage.
SELECT
    transaction_id AS id,
    amount_cents,
    ROUND(amount_cents / 100.0, 2) AS amount_cad_for_display
FROM transactions
ORDER BY amount_cents DESC
LIMIT 10;

-- BASIC QUERY 5: Aggregate functions summarize transaction count and value.
-- COUNT measures activity; SUM measures value, so they answer different questions.
SELECT
    COUNT(*) AS transaction_count,
    SUM(amount_cents) AS total_value_cents,
    ROUND(AVG(amount_cents) / 100.0, 2) AS average_value_cad_for_display
FROM transactions;

-- BASIC QUERY 6: GROUP BY produces one count for each status.
-- This helps operations distinguish approved, declined, pending, and reversed activity.
SELECT status, COUNT(*) AS transaction_count
FROM transactions
GROUP BY status
ORDER BY status;

-- BASIC QUERY 7: HAVING filters groups after aggregation.
-- This lists merchant locations with more than ten transactions, not merchants with high value.
SELECT merchant_id, city, province, COUNT(*) AS transaction_count
FROM transactions
GROUP BY merchant_id, city, province
HAVING COUNT(*) > 10
ORDER BY transaction_count DESC;

-- BASIC QUERY 8: INNER JOIN connects transactions to normalized merchant details.
-- The three-column join matches one fictional merchant at one city/province location.
SELECT
    t.transaction_id,
    m.merchant_name,
    m.merchant_category,
    t.amount_cents,
    t.status
FROM transactions AS t
INNER JOIN merchants AS m
    ON m.merchant_id = t.merchant_id
   AND m.city = t.city
   AND m.province = t.province
ORDER BY t.occurred_at_utc DESC
LIMIT 25;

-- BASIC QUERY 9: A half-open date range avoids double-counting midnight boundaries.
-- Time-window filtering is common in daily, monthly, and quarterly payment reports.
SELECT transaction_id, occurred_at_utc, amount_cents, status
FROM transactions
WHERE occurred_at_utc >= TIMESTAMPTZ '2025-01-01 00:00:00+00'
  AND occurred_at_utc <  TIMESTAMPTZ '2025-02-01 00:00:00+00'
ORDER BY occurred_at_utc;
