{{ config(materialized='table') }}
select collection_id, loan_id, dpd_at_action, amount_due, recovered_amount, reject_reason,
       extract_date, source_file, batch_id, ingestion_time
from {{ ref('_checked_collections') }}
where reject_reason is not null
