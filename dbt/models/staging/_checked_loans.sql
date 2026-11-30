{{ config(materialized='ephemeral') }}
select
    src.*,
    case
        when loan_id is null or customer_id is null then 'loan_id / customer_id is null'
        when loan_amount_egp is null or loan_amount_egp <= 0 then 'loan_amount_egp <= 0'
        when dpd < 0 then 'dpd < 0'
        -- cascade (audit #7): a loan of a rejected / unknown customer is quarantined too, never silently dropped later
        when not exists (select 1 from {{ ref('stg_customers') }} c where c.customer_id = src.customer_id) then 'customer rejected or unknown'
    end as reject_reason
from ({{ latest_extract(source('bronze', 'bronze_loans')) }}) src   -- subquery, not a CTE: ephemeral models become CTEs and T-SQL forbids nested WITH
