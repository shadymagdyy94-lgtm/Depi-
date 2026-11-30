-- Gold: one row per risk-band migration (BR-06). Full refresh daily (small mart).
-- Monthly counts / Sankey (worsened vs improved, direct jumps) are aggregations of this table in Power BI.
select
    migration_id, customer_id, from_customer_sk, to_customer_sk,
    from_risk, to_risk,
    {{ dbt.concat(["from_risk", "' -> '", "to_risk"]) }}                              as transition,
    from_credit_score, to_credit_score, segment,
    migration_date, migration_date_sk,
    cast(floor(migration_date_sk / 100.0) as int) * 100 + 1                           as migration_month_sk,
    direction, steps,
    case when steps = 2 then 1 else 0 end                                             as is_direct_jump,
    record_source,
    {{ dbt.current_timestamp() }}                                                     as last_updated_at
from {{ ref('int_customer_risk_changes') }}
