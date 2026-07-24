-- AI Subscription and Spending Analyzer — PostgreSQL schema

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE accounts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,             -- e.g. "Chase Checking", "Amex Gold"
    source          TEXT NOT NULL DEFAULT 'csv', -- csv | ofx | plaid
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE transactions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id          UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    posted_date         DATE NOT NULL,
    amount              NUMERIC(12, 2) NOT NULL,   -- negative = money out, positive = credit/refund
    raw_description      TEXT NOT NULL,             -- exactly as it appears on the statement
    normalized_merchant  TEXT,                      -- cleaned merchant name, e.g. "Netflix"
    category            TEXT,                       -- e.g. "Streaming", "Groceries"
    is_subscription_txn  BOOLEAN NOT NULL DEFAULT false,
    subscription_id      UUID,  -- FK added below, once subscriptions exists
    external_id          TEXT,                      -- dedupe key from source file/API
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (account_id, external_id)
);

CREATE TABLE subscriptions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id          UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    merchant            TEXT NOT NULL,
    category            TEXT,
    cadence             TEXT NOT NULL,             -- weekly | monthly | quarterly | annual | irregular
    avg_amount          NUMERIC(12, 2) NOT NULL,
    last_amount         NUMERIC(12, 2) NOT NULL,
    first_charge_date   DATE NOT NULL,
    last_charge_date    DATE NOT NULL,
    next_expected_date  DATE,
    confidence          NUMERIC(4, 3) NOT NULL,    -- 0.000 - 1.000
    status              TEXT NOT NULL DEFAULT 'active', -- active | cancelled | price_changed | dormant
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- transactions.subscription_id references subscriptions, created after both tables exist
ALTER TABLE transactions
    ADD CONSTRAINT fk_transactions_subscription
    FOREIGN KEY (subscription_id) REFERENCES subscriptions(id) ON DELETE SET NULL;

CREATE TABLE insights (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL,   -- monthly_summary | price_hike | duplicate_service | low_usage | anomaly
    period_start    DATE,
    period_end      DATE,
    payload         JSONB NOT NULL,  -- structured AI/rule output (amounts, merchants, suggested action)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_transactions_account_date ON transactions (account_id, posted_date);
CREATE INDEX idx_transactions_merchant ON transactions (normalized_merchant);
CREATE INDEX idx_subscriptions_account ON subscriptions (account_id, status);
CREATE INDEX idx_insights_user_kind ON insights (user_id, kind, created_at DESC);
