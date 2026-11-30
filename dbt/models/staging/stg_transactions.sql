-- Staging: newest extract of transactions, columns as in the data contract (typed in Bronze) + lineage columns
select
    transaction_id, account_id, customer_id, transaction_ts, transaction_type, direction, amount_egp, channel, merchant_category, status,
    extract_date, ingestion_time
from ({{ latest_extract(source('bronze', 'bronze_transactions')) }}) src
