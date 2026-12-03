{{ config(tags=['gold']) }}
-- mart_portfolio_snapshot on the extract date must equal today's arrears of the book: the unpaid part of every
-- installment due before the extract date, on loans that are not written off.
with last_snap as (
    select max(snapshot_date) as d from {{ ref('mart_portfolio_snapshot') }}
),
book as (
    select i.* from {{ ref('fct_installments') }} i
    join {{ ref('fct_loans') }} l on l.loan_id = i.loan_id
    where l.loan_status <> 'Written Off' and i.due_date < i.extract_date and i.amount_paid < i.amount_due
),
checks as (
    select 'arrears_on_extract_date' as check_name,
           (select sum(arrears_amount) from {{ ref('mart_portfolio_snapshot') }}
             where snapshot_date = (select d from last_snap)) as gold_value,
           (select sum(amount_due - amount_paid) from book) as silver_value
    union all
    select 'installments_on_extract_date',
           (select sum(installments_in_arrears) from {{ ref('mart_portfolio_snapshot') }}
             where snapshot_date = (select d from last_snap)),
           (select count(*) from book)
    union all
    select 'last_snapshot_is_extract_date',
           (select {{ date_sk('d') }} from last_snap),
           (select {{ date_sk('max(extract_date)') }} from {{ ref('fct_installments') }})
)
select check_name, gold_value, silver_value
from checks
where abs(coalesce(gold_value, 0) - coalesce(silver_value, 0)) > 0.01
