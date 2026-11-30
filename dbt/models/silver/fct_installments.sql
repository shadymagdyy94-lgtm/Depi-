{{ config(materialized='incremental', unique_key='installment_id', incremental_strategy='delete+insert') }}
-- Installment fact: one row per scheduled installment; customer version valid on the due date.
select
    i.installment_id,
    i.loan_id,
    d.customer_sk,
    l.customer_id,
    i.installment_no,
    {{ date_sk('i.due_date') }}                                                       as due_date_sk,
    {{ date_sk('i.paid_date') }}                                                      as paid_date_sk,
    i.due_date, i.paid_date,
    i.amount_due, i.amount_paid, i.days_past_due, i.status,
    case when i.due_date >= d.valid_from then 1 else 0 end                           as is_pit_exact,
    i.extract_date
from {{ ref('stg_installments') }} i
join {{ ref('stg_loans') }} l on l.loan_id = i.loan_id
left join {{ ref('dim_customer_history') }} d
       on d.customer_id = l.customer_id
      and i.due_date < d.valid_to
      and (i.due_date >= d.valid_from or d.version_no = 1)
{% if is_incremental() %}
where i.extract_date >= (select max(extract_date) from {{ this }})   -- >=: re-running the same extract_date reprocesses it (idempotent delete+insert)
{% endif %}
