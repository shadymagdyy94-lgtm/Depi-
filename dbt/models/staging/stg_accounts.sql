-- Staging: newest extract of accounts, columns as in the data contract (typed in Bronze) + lineage columns
select
    account_id, customer_id, account_number, account_type, currency, open_date, current_balance, status,
    extract_date, ingestion_time
from ({{ latest_extract(source('bronze', 'bronze_accounts')) }}) src
