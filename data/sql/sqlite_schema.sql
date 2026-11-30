-- FinTech Customer 360 — operational source system (synthetic), SQLite
-- Created by data_generation/generate_data.py before loading the data.
PRAGMA foreign_keys = OFF;

CREATE TABLE customers (
    customer_id         TEXT PRIMARY KEY,
    full_name           TEXT NOT NULL,
    gender              TEXT CHECK (gender IN ('M','F')),
    birth_date          TEXT,
    national_id         TEXT,
    phone_number        TEXT,
    email               TEXT,
    city                TEXT,
    segment             TEXT,
    monthly_income_egp  REAL,
    employment_type     TEXT,
    join_date           TEXT,
    kyc_status          TEXT,
    credit_score        INTEGER CHECK (credit_score BETWEEN 300 AND 850),
    risk_band           TEXT CHECK (risk_band IN ('LOW','MEDIUM','HIGH')),
    borrower_category   TEXT   -- Regular / Late / Paid Off / Defaulted / No Loans
);

CREATE TABLE accounts (
    account_id      TEXT PRIMARY KEY,
    customer_id     TEXT NOT NULL REFERENCES customers(customer_id),
    account_number  TEXT,
    account_type    TEXT,
    currency        TEXT,
    open_date       TEXT,
    current_balance REAL,
    status          TEXT
);

CREATE TABLE cards (
    card_id             TEXT PRIMARY KEY,
    customer_id         TEXT NOT NULL REFERENCES customers(customer_id),
    account_id          TEXT REFERENCES accounts(account_id),
    card_number_masked  TEXT,
    card_type           TEXT,
    network             TEXT,
    issue_date          TEXT,
    expiry_date         TEXT,
    card_limit_egp      REAL,
    status              TEXT
);

CREATE TABLE loans (
    loan_id              TEXT PRIMARY KEY,
    customer_id          TEXT NOT NULL REFERENCES customers(customer_id),
    product_type         TEXT,
    loan_amount_egp      REAL CHECK (loan_amount_egp > 0),
    interest_rate        REAL,
    tenor_months         INTEGER,
    disbursement_date    TEXT,
    maturity_date        TEXT,
    monthly_installment  REAL,
    repayment_behaviour  TEXT,   -- Regular / Late / Paid Off / Defaulted
    total_paid           REAL,
    overdue_amount       REAL,
    outstanding_balance  REAL,
    dpd                  INTEGER CHECK (dpd >= 0),
    loan_status          TEXT,
    dpd_bucket           TEXT,
    closed_date          TEXT
);

CREATE TABLE installments (
    installment_id  TEXT PRIMARY KEY,
    loan_id         TEXT NOT NULL REFERENCES loans(loan_id),
    installment_no  INTEGER,
    due_date        TEXT,
    amount_due      REAL,
    paid_date       TEXT,
    amount_paid     REAL,
    days_past_due   INTEGER,
    status          TEXT
);

CREATE TABLE collections (
    collection_id     TEXT PRIMARY KEY,
    loan_id           TEXT NOT NULL REFERENCES loans(loan_id),
    customer_id       TEXT NOT NULL REFERENCES customers(customer_id),
    collection_date   TEXT,
    dpd_at_action     INTEGER,
    bucket            TEXT,
    action            TEXT,
    amount_due        REAL,
    recovered_amount  REAL,
    agent_id          TEXT
);

CREATE TABLE limits (
    limit_id          TEXT PRIMARY KEY,
    customer_id       TEXT NOT NULL REFERENCES customers(customer_id),
    credit_limit_egp  REAL,
    limit_type        TEXT,
    change_reason     TEXT,
    effective_date    TEXT
);

CREATE TABLE customer_snapshots (
    customer_id    TEXT NOT NULL REFERENCES customers(customer_id),
    snapshot_date  TEXT NOT NULL,
    credit_score   INTEGER,
    risk_band      TEXT,
    segment        TEXT,
    PRIMARY KEY (customer_id, snapshot_date)
);

CREATE TABLE transactions (
    transaction_id     TEXT PRIMARY KEY,
    account_id         TEXT NOT NULL REFERENCES accounts(account_id),
    customer_id        TEXT NOT NULL REFERENCES customers(customer_id),
    transaction_ts     TEXT,
    transaction_type   TEXT,
    direction          TEXT,
    amount_egp         REAL,
    channel            TEXT,
    merchant_category  TEXT,
    status             TEXT
);
