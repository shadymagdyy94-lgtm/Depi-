{{ config(materialized='table') }}
select installment_id, loan_id, amount_due, amount_paid, reject_reason, extract_date, source_file, batch_id, ingestion_time
from {{ ref('_checked_installments') }}
where reject_reason is not null
