{{ config(materialized='ephemeral') }}
-- newest extract of installments + first broken rule (cascade from loans, audit #7). Feeds stg_installments / __rejected.
select
    src.*,
    case
        when installment_id is null or loan_id is null then 'installment_id / loan_id is null'
        when amount_due < 0 or amount_paid < 0 then 'negative amount'
        when not exists (select 1 from {{ ref('stg_loans') }} l where l.loan_id = src.loan_id) then 'loan rejected or unknown'
    end as reject_reason
from ({{ latest_extract(source('bronze', 'bronze_installments')) }}) src   -- subquery: T-SQL forbids nested WITH
