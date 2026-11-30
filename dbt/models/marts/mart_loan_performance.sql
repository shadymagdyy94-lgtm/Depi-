-- Gold: loan portfolio performance by disbursement cohort (month) x product x segment (BR-04).
-- segment = the customer's segment at disbursement (point-in-time version), for default analysis and RLS by segment.
-- Default rate = defaulted loans / disbursed loans of the cohort; NPL ratio = open balance with dpd >= 90 or
-- Default (NPL) / open balance (architecture v1.2 §13.1 definitions). Installment columns count only the schedule
-- due up to the extract date (future installments are not late).
with loans as (
    select l.*, d.segment,
           cast(floor(l.disbursement_date_sk / 100.0) as int) * 100 + 1               as cohort_month_sk
    from {{ ref('fct_loans') }} l
    join {{ ref('dim_customer_history') }} d on d.customer_sk = l.customer_sk
),
inst as (
    select i.loan_id,
           count(*)                                                                   as installments_due,
           sum(case when i.status = 'Paid On Time' then 1 else 0 end)                 as installments_on_time,
           sum(case when i.status in ('Paid Late', 'Overdue', 'Partially Paid') then 1 else 0 end) as installments_late,
           sum(i.amount_due)                                                          as installment_amount_due,
           sum(i.amount_paid)                                                         as installment_amount_paid
    from {{ ref('fct_installments') }} i
    where i.due_date <= i.extract_date
    group by i.loan_id
)
select
    l.cohort_month_sk,
    l.product_type,
    l.segment,
    count(*)                                                                          as loans_disbursed,
    cast(sum(l.loan_amount_egp) as decimal(18, 2))                                    as disbursed_amount,
    cast(avg(1.0 * l.tenor_months) as decimal(9, 2))                                  as avg_tenor_months,
    cast(avg(1.0 * l.interest_rate) as decimal(9, 4))                                 as avg_interest_rate,
    sum(l.is_open)                                                                    as open_loans,
    sum(case when l.loan_status = 'Closed - Paid Off' then 1 else 0 end)              as paid_off_loans,
    sum(case when l.loan_status = 'Written Off' then 1 else 0 end)                    as written_off_loans,
    sum(l.is_default)                                                                 as defaulted_loans,
    cast({{ safe_divide('1.0 * sum(l.is_default)', 'count(*)') }} as decimal(9, 6))   as default_rate,
    cast(sum(case when l.is_open = 1 then l.outstanding_balance else 0 end) as decimal(18, 2)) as open_balance,
    cast(sum(case when l.is_open = 1 then l.overdue_amount else 0 end) as decimal(18, 2))      as overdue_amount,
    cast(sum(case when l.is_open = 1 and (l.dpd >= 90 or l.loan_status = 'Default (NPL)')
                  then l.outstanding_balance else 0 end) as decimal(18, 2))           as npl_balance,
    cast({{ safe_divide("sum(case when l.is_open = 1 and (l.dpd >= 90 or l.loan_status = 'Default (NPL)') then l.outstanding_balance else 0 end)",
                        "sum(case when l.is_open = 1 then l.outstanding_balance else 0 end)") }} as decimal(9, 6)) as npl_ratio,
    cast(avg(case when l.is_open = 1 then 1.0 * l.dpd end) as decimal(9, 2))          as avg_dpd_open,
    max(l.dpd)                                                                        as max_dpd,
    coalesce(sum(i.installments_due), 0)                                              as installments_due,
    coalesce(sum(i.installments_on_time), 0)                                          as installments_on_time,
    coalesce(sum(i.installments_late), 0)                                             as installments_late,
    cast({{ safe_divide('1.0 * sum(i.installments_on_time)', 'sum(i.installments_due)') }} as decimal(9, 6)) as on_time_rate,
    cast(coalesce(sum(i.installment_amount_due), 0) as decimal(18, 2))                as installment_amount_due,
    cast(coalesce(sum(i.installment_amount_paid), 0) as decimal(18, 2))               as installment_amount_paid,
    {{ dbt.current_timestamp() }}                                                     as last_updated_at
from loans l
left join inst i on i.loan_id = l.loan_id
group by l.cohort_month_sk, l.product_type, l.segment
