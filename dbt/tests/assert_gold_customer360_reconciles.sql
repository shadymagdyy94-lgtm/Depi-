{{ config(tags=['gold']) }}
-- Gold mart_customer360 must reconcile to Silver: every current customer exactly once, and open-book exposure /
-- overdue / open-loan count / current limits / defaulted customers equal to the Silver totals (BR-03).
-- Returns the checks that do not match (a dbt test fails when it returns rows).
select check_name, gold_value, silver_value
from (
    select 'customers' as check_name,
           (select count(*) from {{ ref('mart_customer360') }}) as gold_value,
           (select count(*) from {{ ref('dim_customer_history') }} where is_current = 1) as silver_value
    union all
    select 'exposure',
           (select sum(total_exposure) from {{ ref('mart_customer360') }}),
           (select sum(outstanding_balance) from {{ ref('fct_loans') }} where is_open = 1)
    union all
    select 'overdue',
           (select sum(total_overdue_amount) from {{ ref('mart_customer360') }}),
           (select sum(overdue_amount) from {{ ref('fct_loans') }} where is_open = 1)
    union all
    select 'open_loans',
           (select sum(open_loans_count) from {{ ref('mart_customer360') }}),
           (select sum(is_open) from {{ ref('fct_loans') }})
    union all
    select 'credit_limit',
           (select sum(current_credit_limit) from {{ ref('mart_customer360') }}),
           (select sum(credit_limit_egp) from {{ ref('dim_limit_history') }} where is_current = 1)
    union all
    select 'defaulted_customers',
           (select sum(has_defaulted_loan) from {{ ref('mart_customer360') }}),
           (select count(distinct customer_id) from {{ ref('fct_loans') }} where is_default = 1)
) r
where abs(coalesce(gold_value, 0) - coalesce(silver_value, 0)) > 0.01
