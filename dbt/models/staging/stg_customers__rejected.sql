{{ config(materialized='table') }}
-- Quarantine: customers that break a staging rule, kept with the reason (tests only pass/fail, they never move rows)
select customer_id, risk_band, credit_score, reject_reason, extract_date, source_file, batch_id, ingestion_time
from {{ ref('_checked_customers') }}
where reject_reason is not null
