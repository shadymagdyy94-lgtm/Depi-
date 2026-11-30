{{ config(materialized='table') }}
select loan_id, customer_id, loan_amount_egp, dpd, reject_reason, extract_date, source_file, batch_id, ingestion_time
from {{ ref('_checked_loans') }}
where reject_reason is not null
