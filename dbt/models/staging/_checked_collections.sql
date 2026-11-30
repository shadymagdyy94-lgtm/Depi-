{{ config(materialized='ephemeral') }}
select
    src.*,
    case
        when collection_id is null or loan_id is null then 'collection_id / loan_id is null'
        when dpd_at_action < 0 then 'dpd_at_action < 0'
        when amount_due < 0 or recovered_amount < 0 then 'negative amount'
        when not exists (select 1 from {{ ref('stg_loans') }} l where l.loan_id = src.loan_id) then 'loan rejected or unknown'
    end as reject_reason
from ({{ latest_extract(source('bronze', 'bronze_collections')) }}) src   -- subquery, not a CTE: ephemeral models become CTEs and T-SQL forbids nested WITH
