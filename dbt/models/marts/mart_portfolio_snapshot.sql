-- Gold: portfolio arrears as of every month end + the extract date (BR-04 / BR-05 "overdue trend", 2026-12-03).
-- Rebuilt from the installment schedule, so the history exists without a stored daily snapshot: an installment is in
-- arrears on date d when it was due before d and not paid by d (no installment is paid before its due date); a partial
-- payment counts from its paid_date. days past due = d - due_date, in the collections buckets.
-- segment / product = the loan's (segment at disbursement, as in mart_loan_performance). loans_in_arrears counts loans
-- per row (one loan can sit in several buckets: do not sum it across buckets).
-- Written-off loans leave the book on their write-off date = oldest unpaid due date + 180 days (the source rule:
-- Written Off = dpd >= 180); after it their arrears are no longer portfolio arrears (77% of today's unpaid schedule
-- would otherwise stay in the trend forever). On the extract date this equals the open book's overdue.
with snap_dates as (
    select date_sk as snapshot_date_sk, full_date as snapshot_date
    from {{ ref('dim_date') }}
    where (is_month_end = 1 and full_date >= (select min(due_date) from {{ ref('fct_installments') }})
           and full_date < (select max(extract_date) from {{ ref('fct_installments') }}))
       or full_date = (select max(extract_date) from {{ ref('fct_installments') }})
),
loans as (
    select l.loan_id, l.product_type, d.segment
    from {{ ref('fct_loans') }} l
    join {{ ref('dim_customer_history') }} d on d.customer_sk = l.customer_sk
),
write_offs as (
    select i.loan_id, {{ dbt.dateadd('day', 180, 'min(i.due_date)') }} as write_off_date
    from {{ ref('fct_installments') }} i
    join {{ ref('fct_loans') }} l on l.loan_id = i.loan_id
    where l.loan_status = 'Written Off' and i.amount_paid < i.amount_due
    group by i.loan_id
),
arrears as (
    select s.snapshot_date_sk,
           s.snapshot_date,
           i.loan_id,
           {{ dbt.datediff('i.due_date', 's.snapshot_date', 'day') }}                         as days_past_due,
           i.amount_due - case when i.paid_date <= s.snapshot_date then i.amount_paid else 0 end as owed
    from {{ ref('fct_installments') }} i
    join snap_dates s
      on i.due_date < s.snapshot_date
     and (i.paid_date is null or i.paid_date > s.snapshot_date or i.amount_paid < i.amount_due)
    left join write_offs w on w.loan_id = i.loan_id
    where w.write_off_date is null or s.snapshot_date < w.write_off_date
),
bucketed as (
    select a.*,
           case when a.days_past_due <= 30 then '1-30'
                when a.days_past_due <= 60 then '31-60'
                when a.days_past_due <= 90 then '61-90'
                when a.days_past_due <= 180 then '91-180'
                else '180+' end                                                               as bucket,
           case when a.days_past_due <= 30 then 1
                when a.days_past_due <= 60 then 2
                when a.days_past_due <= 90 then 3
                when a.days_past_due <= 180 then 4
                else 5 end                                                                    as bucket_order
    from arrears a
    where a.owed > 0
)
select
    b.snapshot_date_sk,
    b.snapshot_date,
    l.segment,
    l.product_type,
    b.bucket,
    b.bucket_order,
    count(*)                                                                                  as installments_in_arrears,
    count(distinct b.loan_id)                                                                 as loans_in_arrears,
    cast(sum(b.owed) as decimal(18, 2))                                                       as arrears_amount,
    {{ dbt.current_timestamp() }}                                                             as last_updated_at
from bucketed b
join loans l on l.loan_id = b.loan_id
group by b.snapshot_date_sk, b.snapshot_date, l.segment, l.product_type, b.bucket, b.bucket_order
