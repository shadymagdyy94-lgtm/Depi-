-- Staging: newest extract of customer_snapshots, columns as in the data contract (typed in Bronze) + lineage columns
select
    customer_id, snapshot_date, credit_score, risk_band, segment,
    extract_date, ingestion_time
from ({{ latest_extract(source('bronze', 'bronze_customer_snapshots')) }}) src
