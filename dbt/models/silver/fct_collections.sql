{{ config(materialized='incremental', unique_key='collection_id', incremental_strategy='delete+insert') }}
-- Collections fact: one row per collection action; customer version valid on the action date.
select
    c.collection_id,
    c.loan_id,
    d.customer_sk,
    c.customer_id,
    {{ date_sk('c.collection_date') }}                                                as collection_date_sk,
    c.collection_date, c.dpd_at_action, c.bucket, c.action,
    c.amount_due, c.recovered_amount, c.agent_id,
    case when c.collection_date >= d.valid_from then 1 else 0 end                    as is_pit_exact,
    c.extract_date
from {{ ref('stg_collections') }} c
left join {{ ref('dim_customer_history') }} d
       on d.customer_id = c.customer_id
      and c.collection_date < d.valid_to
      and (c.collection_date >= d.valid_from or d.version_no = 1)
{% if is_incremental() %}
where c.extract_date >= (select max(extract_date) from {{ this }})   -- >=: re-running the same extract_date reprocesses it (idempotent delete+insert)
{% endif %}
