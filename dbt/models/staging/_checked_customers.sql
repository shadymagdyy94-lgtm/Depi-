{{ config(materialized='ephemeral') }}
-- newest extract of customers + the first rule each row breaks (NULL = valid). Feeds stg_customers / __rejected.
select
    src.*,
    case
        when customer_id is null                                   then 'customer_id is null'
        when risk_band is null or upper(risk_band) not in ('LOW', 'MEDIUM', 'HIGH') then 'risk_band not LOW/MEDIUM/HIGH'   -- NULL too (audit #7)
        when credit_score is null or credit_score not between 300 and 850 then 'credit_score outside 300-850'
    end as reject_reason
from ({{ latest_extract(source('bronze', 'bronze_customers')) }}) src   -- subquery, not a CTE: ephemeral models become CTEs and T-SQL forbids nested WITH
