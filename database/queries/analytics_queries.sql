-- ANALYTICS 1: Transaction count by status measures event frequency.
-- Payments teams use counts to monitor the operational mix of outcomes.
SELECT status, COUNT(*) AS transaction_count
FROM transactions
GROUP BY status
ORDER BY transaction_count DESC;

-- ANALYTICS 2: Transaction count and value by merchant category answer different questions.
-- A high-count category is not necessarily the category moving the most money.
SELECT
    m.merchant_category,
    COUNT(*) AS transaction_count,
    SUM(t.amount_cents) AS transaction_value_cents,
    ROUND(SUM(t.amount_cents) / 100.0, 2) AS transaction_value_cad_for_display
FROM transactions AS t
INNER JOIN merchants AS m
    ON m.merchant_id = t.merchant_id
   AND m.city = t.city
   AND m.province = t.province
GROUP BY m.merchant_category
ORDER BY transaction_value_cents DESC;

-- ANALYTICS 3: Approval rate is approved count divided by all transaction count.
-- It is a count-based service metric, not a share of transaction value.
SELECT
    COUNT(*) AS transaction_count,
    COUNT(*) FILTER (WHERE status = 'approved') AS approved_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE status = 'approved') / NULLIF(COUNT(*), 0),
        2
    ) AS approval_rate_percent
FROM transactions;

-- ANALYTICS 4: Average transaction amount describes typical value at a high level.
-- The stored calculation uses cents; the CAD column is only formatted for display.
SELECT
    ROUND(AVG(amount_cents), 2) AS average_amount_cents,
    ROUND(AVG(amount_cents) / 100.0, 2) AS average_amount_cad_for_display
FROM transactions;

-- ANALYTICS 5: Daily transaction count and value show activity over time.
-- Tracking both avoids confusing a busy day with a high-value day.
SELECT
    occurred_at_utc::date AS transaction_date_utc,
    COUNT(*) AS transaction_count,
    SUM(amount_cents) AS transaction_value_cents
FROM transactions
GROUP BY occurred_at_utc::date
ORDER BY transaction_date_utc;

-- ANALYTICS 6: Highest-volume merchants are ranked by total value, not count.
-- This can help a payments team prioritize merchant support and capacity planning.
SELECT
    m.merchant_id,
    m.merchant_name,
    COUNT(*) AS transaction_count,
    SUM(t.amount_cents) AS transaction_value_cents
FROM transactions AS t
INNER JOIN merchants AS m
    ON m.merchant_id = t.merchant_id
   AND m.city = t.city
   AND m.province = t.province
GROUP BY m.merchant_id, m.merchant_name
ORDER BY transaction_value_cents DESC
LIMIT 10;

-- ANALYTICS 7: Declined rate by channel compares outcome frequency across channels.
-- It may identify a channel needing investigation, but it does not establish the cause.
SELECT
    channel,
    COUNT(*) AS transaction_count,
    COUNT(*) FILTER (WHERE status = 'declined') AS declined_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE status = 'declined') / NULLIF(COUNT(*), 0),
        2
    ) AS declined_rate_percent
FROM transactions
GROUP BY channel
ORDER BY declined_rate_percent DESC;

-- ANALYTICS 8: Payment-method distribution measures usage share by transaction count.
-- Product teams can use this to understand how fictional payments are initiated.
SELECT
    payment_method,
    COUNT(*) AS transaction_count,
    ROUND(100.0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0), 2) AS count_share_percent
FROM transactions
GROUP BY payment_method
ORDER BY transaction_count DESC;

-- ANALYTICS 9: Largest transactions show individual high-value events.
-- They are useful for review but should never be labelled anomalous without more evidence.
SELECT
    t.transaction_id,
    t.occurred_at_utc,
    m.merchant_name,
    t.amount_cents,
    ROUND(t.amount_cents / 100.0, 2) AS amount_cad_for_display,
    t.status
FROM transactions AS t
INNER JOIN merchants AS m
    ON m.merchant_id = t.merchant_id
   AND m.city = t.city
   AND m.province = t.province
ORDER BY t.amount_cents DESC
LIMIT 20;

-- ANALYTICS 10: Province analysis reports both transaction count and transaction value.
-- Regional comparisons need both measures because frequency and dollars can move differently.
SELECT
    province,
    COUNT(*) AS transaction_count,
    SUM(amount_cents) AS transaction_value_cents,
    ROUND(SUM(amount_cents) / 100.0, 2) AS transaction_value_cad_for_display
FROM transactions
GROUP BY province
ORDER BY transaction_value_cents DESC;
