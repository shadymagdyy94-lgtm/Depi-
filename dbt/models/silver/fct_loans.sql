{{ config(materialized='incremental', unique_key='loan_id', incremental_strategy='delete+insert') }}
-- Accumulating loan fact (architecture v1.1 §7): one row per loan; each new extract replaces the changed loans
-- (delete+insert on loan_id), so balance / dpd / status updates are never lost.
-- customer_sk = customer version valid on the disbursement date (version 1 for dates before the history starts).
select
    l.loan_id,
    d.customer_sk,
    l.customer_id,
    {{ date_sk('l.disbursement_date') }}                                              as disbursement_date_sk,
    {{ date_sk('l.maturity_date') }}                                                  as maturity_date_sk,
    {{ date_sk('l.closed_date') }}                                                    as closed_date_sk,
    l.product_type, l.loan_amount_egp, l.interest_rate, l.tenor_months, l.monthly_installment,
    l.repayment_behaviour, l.total_paid, l.overdue_amount, l.outstanding_balance,
    l.dpd, l.loan_status, l.dpd_bucket,
    case when l.dpd >= 90 or l.loan_status in ('Default (NPL)', 'Written Off') then 1 else 0 end as is_default,
    case when l.loan_status like 'Active%' then 1 else 0 end                          as is_active,
    case when l.loan_status in ('Active - Current', 'Active - Overdue', 'Default (NPL)') then 1 else 0 end as is_open,   -- open book (exposure)
    case when l.disbursement_date >= d.valid_from then 1 else 0 end                  as is_pit_exact,   -- 0 = date before the customer's known history (version 1 used, audit #4)
    l.extract_date
from {{ ref('stg_loans') }} l
left join {{ ref('dim_customer_history') }} d
       on d.customer_id = l.customer_id
      and l.disbursement_date < d.valid_to
      and (l.disbursement_date >= d.valid_from or d.version_no = 1)
{% if is_incremental() %}
where l.extract_date >= (select max(extract_date) from {{ this }})   -- >=: re-running the same extract_date reprocesses it (idempotent delete+insert)
{% endif %}
