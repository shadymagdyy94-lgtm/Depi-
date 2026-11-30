-- Staging: valid installments of the newest extract (their loan passed staging)
select
    installment_id, loan_id, installment_no, due_date, amount_due, paid_date, amount_paid, days_past_due, status,
    extract_date, ingestion_time
from {{ ref('_checked_installments') }}
where reject_reason is null
