BEGIN;

-- Supports time-window filters and daily/monthly reporting.
CREATE INDEX IF NOT EXISTS transactions_occurred_at_idx
    ON transactions (occurred_at_utc DESC);

-- PostgreSQL does not automatically index foreign-key columns. This index
-- supports merchant joins and one-merchant transaction timelines.
CREATE INDEX IF NOT EXISTS transactions_merchant_time_idx
    ON transactions (merchant_id, city, province, occurred_at_utc DESC);

-- Supports declined/approved investigations within a time range.
CREATE INDEX IF NOT EXISTS transactions_status_time_idx
    ON transactions (status, occurred_at_utc DESC);

-- Helps category analysis locate merchant records before joining transactions.
CREATE INDEX IF NOT EXISTS merchants_category_idx
    ON merchants (merchant_category, merchant_id, city, province);

COMMIT;
