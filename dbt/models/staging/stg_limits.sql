-- Staging: newest extract of limits, columns as in the data contract (typed in Bronze) + lineage columns
select
    limit_id, customer_id, credit_limit_egp, limit_type, change_reason, effective_date,
    extract_date, ingestion_time
from ({{ latest_extract(source('bronze', 'bronze_limits')) }}) src
