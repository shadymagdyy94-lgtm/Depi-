-- FinTech Customer 360 — Bronze on the Azure Synapse DEDICATED SQL Pool (architecture document v1.1, §4/§6/§11)
-- Bronze files stay in ADLS Gen2 (written by bronze/ingest_bronze.py, uploaded by bronze/upload_adls.py):
--   abfss://bronze@<account>.dfs.core.windows.net/<table>/extract_date=YYYY-MM-DD/<table>_<batch>.parquet
-- The pool reads them through PolyBase EXTERNAL TABLES (schema bronze, read only). LOCATION is the table folder:
-- Hadoop external tables read every file in the folder and its sub-folders, so a new extract_date partition is
-- visible without any DDL change. extract_date is stored inside each file (a folder value cannot be read here).
-- dbt (dbt-synapse) builds silver.* and gold.* as real tables from these sources.
-- Replace <account> and <password>. Run once per environment, as an Azure AD admin of the pool.
-- Check on first deploy: the Parquet TIMESTAMP (int64 micros) of ingestion_time/transaction_ts maps to DATETIME2.

CREATE MASTER KEY ENCRYPTION BY PASSWORD = '<strong password>';
GO
-- the workspace managed identity needs "Storage Blob Data Reader" on the storage account
CREATE DATABASE SCOPED CREDENTIAL lake_msi WITH IDENTITY = 'Managed Service Identity';
GO
CREATE EXTERNAL DATA SOURCE bronze_lake WITH (
    TYPE = HADOOP,
    LOCATION = 'abfss://bronze@<account>.dfs.core.windows.net',
    CREDENTIAL = lake_msi);
GO
CREATE EXTERNAL FILE FORMAT parquet_snappy WITH (
    FORMAT_TYPE = PARQUET,
    DATA_COMPRESSION = 'org.apache.hadoop.io.compress.SnappyCodec');
GO
CREATE SCHEMA bronze;
GO
CREATE SCHEMA silver;
GO
CREATE SCHEMA gold;
GO

CREATE EXTERNAL TABLE bronze.customers (
    customer_id VARCHAR(20),
    full_name NVARCHAR(120),
    gender VARCHAR(10),
    birth_date DATE,
    national_id VARCHAR(20),
    phone_number VARCHAR(20),
    email VARCHAR(120),
    city NVARCHAR(60),
    segment VARCHAR(30),
    monthly_income_egp DECIMAL(14,2),
    employment_type VARCHAR(40),
    join_date DATE,
    kyc_status VARCHAR(20),
    credit_score INT,
    risk_band VARCHAR(20),
    borrower_category VARCHAR(20),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/customers/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.accounts (
    account_id VARCHAR(20),
    customer_id VARCHAR(20),
    account_number VARCHAR(40),
    account_type VARCHAR(30),
    currency VARCHAR(5),
    open_date DATE,
    current_balance DECIMAL(16,2),
    status VARCHAR(20),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/accounts/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.cards (
    card_id VARCHAR(20),
    customer_id VARCHAR(20),
    account_id VARCHAR(20),
    card_number_masked VARCHAR(25),
    card_type VARCHAR(20),
    network VARCHAR(20),
    issue_date DATE,
    expiry_date DATE,
    card_limit_egp DECIMAL(14,2),
    status VARCHAR(20),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/cards/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.loans (
    loan_id VARCHAR(20),
    customer_id VARCHAR(20),
    product_type VARCHAR(30),
    loan_amount_egp DECIMAL(16,2),
    interest_rate DECIMAL(6,4),
    tenor_months INT,
    disbursement_date DATE,
    maturity_date DATE,
    monthly_installment DECIMAL(14,2),
    repayment_behaviour VARCHAR(20),
    total_paid DECIMAL(16,2),
    overdue_amount DECIMAL(16,2),
    outstanding_balance DECIMAL(16,2),
    dpd INT,
    loan_status VARCHAR(20),
    dpd_bucket VARCHAR(20),
    closed_date DATE,
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/loans/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.installments (
    installment_id VARCHAR(25),
    loan_id VARCHAR(20),
    installment_no INT,
    due_date DATE,
    amount_due DECIMAL(14,2),
    paid_date DATE,
    amount_paid DECIMAL(14,2),
    days_past_due INT,
    status VARCHAR(20),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/installments/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.collections (
    collection_id VARCHAR(20),
    loan_id VARCHAR(20),
    customer_id VARCHAR(20),
    collection_date DATE,
    dpd_at_action INT,
    bucket VARCHAR(20),
    action VARCHAR(40),
    amount_due DECIMAL(16,2),
    recovered_amount DECIMAL(16,2),
    agent_id VARCHAR(20),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/collections/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.limits (
    limit_id VARCHAR(20),
    customer_id VARCHAR(20),
    credit_limit_egp DECIMAL(14,2),
    limit_type VARCHAR(30),
    change_reason VARCHAR(60),
    effective_date DATE,
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/limits/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.customer_snapshots (
    customer_id VARCHAR(20),
    snapshot_date DATE,
    credit_score INT,
    risk_band VARCHAR(20),
    segment VARCHAR(30),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/customer_snapshots/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

CREATE EXTERNAL TABLE bronze.transactions (
    transaction_id VARCHAR(25),
    account_id VARCHAR(20),
    customer_id VARCHAR(20),
    transaction_ts DATETIME2,
    transaction_type VARCHAR(30),
    direction VARCHAR(10),
    amount_egp DECIMAL(14,2),
    channel VARCHAR(30),
    merchant_category VARCHAR(40),
    status VARCHAR(20),
    ingestion_time DATETIME2,
    source_file VARCHAR(100),
    batch_id VARCHAR(20),
    extract_date DATE
)
WITH (LOCATION = '/transactions/', DATA_SOURCE = bronze_lake, FILE_FORMAT = parquet_snappy, REJECT_TYPE = VALUE, REJECT_VALUE = 0);
GO

-- check after the first upload: counts must equal lake/_audit/bronze_load_log.csv
-- SELECT 'customers' AS t, COUNT_BIG(*) AS n FROM bronze.customers UNION ALL SELECT 'loans', COUNT_BIG(*) FROM bronze.loans;
