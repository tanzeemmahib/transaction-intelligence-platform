BEGIN;

-- A merchant row represents one fictional merchant at one city/province location.
-- The composite key matches the generator, where one merchant ID can appear in
-- several cities but keeps the same fictional name and category.
CREATE TABLE IF NOT EXISTS merchants (
    merchant_id TEXT NOT NULL,
    merchant_name TEXT NOT NULL,
    merchant_category TEXT NOT NULL,
    city TEXT NOT NULL,
    province TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT merchants_pkey PRIMARY KEY (merchant_id, city, province),
    CONSTRAINT merchants_identity_unique
        UNIQUE (merchant_name, merchant_category, city, province),
    CONSTRAINT merchants_id_not_blank CHECK (btrim(merchant_id) <> ''),
    CONSTRAINT merchants_name_not_blank CHECK (btrim(merchant_name) <> ''),
    CONSTRAINT merchants_category_not_blank CHECK (btrim(merchant_category) <> ''),
    CONSTRAINT merchants_category_supported CHECK (
        merchant_category IN (
            'groceries',
            'restaurants',
            'transportation',
            'entertainment',
            'utilities',
            'retail',
            'subscriptions'
        )
    ),
    CONSTRAINT merchants_city_not_blank CHECK (btrim(city) <> ''),
    CONSTRAINT merchants_province_supported CHECK (
        province IN ('AB', 'BC', 'MB', 'NB', 'NL', 'NS', 'NT', 'NU', 'ON', 'PE', 'QC', 'SK', 'YT')
    ),
    CONSTRAINT merchants_location_supported CHECK (
        (city, province) IN (
            ('Vancouver', 'BC'),
            ('Victoria', 'BC'),
            ('Calgary', 'AB'),
            ('Edmonton', 'AB'),
            ('Regina', 'SK'),
            ('Saskatoon', 'SK'),
            ('Winnipeg', 'MB'),
            ('Toronto', 'ON'),
            ('Ottawa', 'ON'),
            ('Montreal', 'QC'),
            ('Quebec City', 'QC'),
            ('Fredericton', 'NB'),
            ('Halifax', 'NS'),
            ('Charlottetown', 'PE'),
            ('St. John''s', 'NL'),
            ('Whitehorse', 'YT'),
            ('Yellowknife', 'NT'),
            ('Iqaluit', 'NU')
        )
    )
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id TEXT PRIMARY KEY,
    occurred_at_utc TIMESTAMPTZ NOT NULL,
    account_id TEXT NOT NULL,
    merchant_id TEXT NOT NULL,
    city TEXT NOT NULL,
    province TEXT NOT NULL,
    amount_cents BIGINT NOT NULL,
    currency TEXT NOT NULL,
    payment_method TEXT NOT NULL,
    channel TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT transactions_id_not_blank CHECK (btrim(transaction_id) <> ''),
    CONSTRAINT transactions_account_id_not_blank CHECK (btrim(account_id) <> ''),
    CONSTRAINT transactions_amount_positive CHECK (amount_cents > 0),
    CONSTRAINT transactions_currency_supported CHECK (currency = 'CAD'),
    CONSTRAINT transactions_status_supported CHECK (
        status IN ('approved', 'declined', 'pending', 'reversed')
    ),
    CONSTRAINT transactions_payment_method_supported CHECK (
        payment_method IN ('bank_transfer', 'credit_card', 'debit_card', 'digital_wallet')
    ),
    CONSTRAINT transactions_channel_supported CHECK (
        channel IN ('in_store', 'mobile', 'online')
    ),
    -- The generator permits bank transfers only for online transactions.
    CONSTRAINT transactions_payment_channel_consistent CHECK (
        payment_method <> 'bank_transfer' OR channel = 'online'
    ),
    CONSTRAINT transactions_merchant_fkey
        FOREIGN KEY (merchant_id, city, province)
        REFERENCES merchants (merchant_id, city, province)
        ON UPDATE RESTRICT
        ON DELETE RESTRICT
);

COMMIT;
