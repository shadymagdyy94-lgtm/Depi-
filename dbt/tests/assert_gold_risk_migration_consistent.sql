{{ config(tags=['gold']) }}
-- mart_risk_migration: every row is a real change whose direction / steps match the bands, and the row count equals
-- the band changes counted directly on dim_customer_history with a self-join of consecutive versions (independent
-- of the LAG logic in int_customer_risk_changes).
select migration_id, 'row_inconsistent' as problem
from {{ ref('mart_risk_migration') }}
where from_risk = to_risk
   or steps <> abs((case to_risk when 'LOW' then 1 when 'MEDIUM' then 2 else 3 end)
                 - (case from_risk when 'LOW' then 1 when 'MEDIUM' then 2 else 3 end))
   or direction <> case when (case to_risk when 'LOW' then 1 when 'MEDIUM' then 2 else 3 end)
                           > (case from_risk when 'LOW' then 1 when 'MEDIUM' then 2 else 3 end)
                        then 'Worsened' else 'Improved' end
union all
select cast(null as varchar(64)), 'count_mismatch'
from (select count(*) as n from {{ ref('mart_risk_migration') }}) g
cross join (
    select count(*) as n
    from {{ ref('dim_customer_history') }} a
    join {{ ref('dim_customer_history') }} b
      on b.customer_id = a.customer_id and b.version_no = a.version_no + 1
    where a.risk_band <> b.risk_band
) s
where g.n <> s.n
