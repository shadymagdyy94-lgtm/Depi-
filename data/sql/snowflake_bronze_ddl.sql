-- FinTech Customer 360 — Bronze layer DDL + load (Snowflake)
-- Matches the CSV files in data/csv (header row, UTF-8, comma separated).
-- Bronze = raw copy + audit columns (ingestion_time, source_file), no transformation.

CREATE DATABASE IF NOT EXISTS FINTECH_DB;
CREATE SCHEMA IF NOT EXISTS FINTECH_DB.BRONZE_SCHEMA;
CREATE SCHEMA IF NOT EXISTS FINTECH_DB.SILVER_SCHEMA;
CREATE SCHEMA IF NOT EXISTS FINTECH_DB.GOLD_SCHEMA;
USE SCHEMA FINTECH_DB.BRONZE_SCHEMA;

CREATE OR REPLACE FILE FORMAT csv_header TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"'
  NULL_IF = ('') EMPTY_FIELD_AS_NULL = TRUE ENCODING = 'UTF8';
CREATE OR REPLACE STAGE raw_stage FILE_FORMAT = csv_header;
-- Upload from SnowSQL:  PUT file://E:/DEPI FineTech Project/data/csv/*.csv @raw_stage AUTO_COMPRESS=TRUE;

CREATE OR REPLACE TABLE bronze_customers (
  customer_id STRING, full_name STRING, gender STRING, birth_date DATE, national_id STRING, phone_number STRING,
  email STRING, city STRING, segment STRING, monthly_income_egp NUMBER(14,2), employment_type STRING, join_date DATE,
  kyc_status STRING, credit_score INT, risk_band STRING, borrower_category STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_accounts (
  account_id STRING, customer_id STRING, account_number STRING, account_type STRING, currency STRING, open_date DATE,
  current_balance NUMBER(16,2), status STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_cards (
  card_id STRING, customer_id STRING, account_id STRING, card_number_masked STRING, card_type STRING, network STRING,
  issue_date DATE, expiry_date DATE, card_limit_egp NUMBER(14,2), status STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_loans (
  loan_id STRING, customer_id STRING, product_type STRING, loan_amount_egp NUMBER(16,2), interest_rate NUMBER(6,4),
  tenor_months INT, disbursement_date DATE, maturity_date DATE, monthly_installment NUMBER(14,2),
  repayment_behaviour STRING, total_paid NUMBER(16,2), overdue_amount NUMBER(16,2), outstanding_balance NUMBER(16,2),
  dpd INT, loan_status STRING, dpd_bucket STRING, closed_date DATE,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_installments (
  installment_id STRING, loan_id STRING, installment_no INT, due_date DATE, amount_due NUMBER(14,2), paid_date DATE,
  amount_paid NUMBER(14,2), days_past_due INT, status STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_collections (
  collection_id STRING, loan_id STRING, customer_id STRING, collection_date DATE, dpd_at_action INT, bucket STRING,
  action STRING, amount_due NUMBER(16,2), recovered_amount NUMBER(16,2), agent_id STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_limits (
  limit_id STRING, customer_id STRING, credit_limit_egp NUMBER(14,2), limit_type STRING, change_reason STRING,
  effective_date DATE,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_customer_snapshots (
  customer_id STRING, snapshot_date DATE, credit_score INT, risk_band STRING, segment STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

CREATE OR REPLACE TABLE bronze_transactions (
  transaction_id STRING, account_id STRING, customer_id STRING, transaction_ts TIMESTAMP_NTZ, transaction_type STRING,
  direction STRING, amount_egp NUMBER(14,2), channel STRING, merchant_category STRING, status STRING,
  ingestion_time TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(), source_file STRING);

-- Load example (repeat per table): columns in file order, then the audit column from METADATA$FILENAME
COPY INTO bronze_customers (customer_id, full_name, gender, birth_date, national_id, phone_number, email, city, segment,
  monthly_income_egp, employment_type, join_date, kyc_status, credit_score, risk_band, borrower_category, source_file)
FROM (SELECT $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16, METADATA$FILENAME
      FROM @raw_stage/customers.csv.gz);
