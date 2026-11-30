{{ config(tags=['gold']) }}
-- mart_loan_performance and mart_collections must add back to the Silver facts (BR-04 "reconciles to source", BR-05).
select check_name, gold_value, silver_value
from (
    select 'loans_disbursed' as check_name,
           (select sum(loans_disbursed) from {{ ref('mart_loan_performance') }}) as gold_value,
           (select count(*) from {{ ref('fct_loans') }}) as silver_value
    union all
    select 'disbursed_amount',
           (select sum(disbursed_amount) from {{ ref('mart_loan_performance') }}),
           (select sum(loan_amount_egp) from {{ ref('fct_loans') }})
    union all
    select 'open_balance',
           (select sum(open_balance) from {{ ref('mart_loan_performance') }}),
           (select sum(outstanding_balance) from {{ ref('fct_loans') }} where is_open = 1)
    union all
    select 'defaulted_loans',
           (select sum(defaulted_loans) from {{ ref('mart_loan_performance') }}),
           (select sum(is_default) from {{ ref('fct_loans') }})
    union all
    select 'installments_due',
           (select sum(installments_due) from {{ ref('mart_loan_performance') }}),
           (select count(*) from {{ ref('fct_installments') }} where due_date <= extract_date)
    union all
    select 'collection_actions',
           (select sum(actions_count) from {{ ref('mart_collections') }}),
           (select count(*) from {{ ref('fct_collections') }})
    union all
    select 'collections_due',
           (select sum(amount_due) from {{ ref('mart_collections') }}),
           (select sum(amount_due) from {{ ref('fct_collections') }})
    union all
    select 'collections_recovered',
           (select sum(recovered_amount) from {{ ref('mart_collections') }}),
           (select sum(recovered_amount) from {{ ref('fct_collections') }})
) r
where abs(coalesce(gold_value, 0) - coalesce(silver_value, 0)) > 0.01
