{{ config(materialized='ephemeral') }}
{#- History BEFORE go-live (architecture v1.1 §8): the monthly customer_snapshots collapsed into versions (a new version
    only when risk_band, credit_score or segment changes). Only months BEFORE the customer's first snapshot version
    (go-live) are used, and they are filtered BEFORE versions are formed, so no monthly row on/after go-live can stretch
    a back-filled version into the snapshot period (audit 2026-11-29 #3). valid_to is computed once, over the whole
    history, in dim_customer_history.
    full_name / city are not in the monthly snapshots -> the values of the first snapshot version are used.
    Subqueries, not CTEs: an ephemeral model is injected as a CTE and T-SQL forbids nested WITH. -#}
select
    v.customer_id,
    c.full_name,
    v.risk_band,
    v.credit_score,
    v.segment,
    c.city,
    v.valid_from
from (
    select customer_id, risk_band, credit_score, segment, cast(snapshot_date as {{ dbt.type_timestamp() }}) as valid_from
    from (
        select s.*,
               lag(risk_band)    over (partition by customer_id order by snapshot_date) as prev_band,
               lag(credit_score) over (partition by customer_id order by snapshot_date) as prev_score,
               lag(segment)      over (partition by customer_id order by snapshot_date) as prev_segment,
               row_number()      over (partition by customer_id order by snapshot_date) as rn
        from (
            select m.customer_id, m.snapshot_date, upper(m.risk_band) as risk_band, m.credit_score, m.segment
            from {{ ref('stg_customer_snapshots') }} m
            left join (select customer_id, min(extract_date) as go_live
                       from {{ ref('customer_history_snapshot') }} group by customer_id) g
                   on g.customer_id = m.customer_id
            where g.go_live is null or m.snapshot_date < g.go_live
        ) s
    ) x
    where rn = 1
       or coalesce(risk_band, '~') <> coalesce(prev_band, '~')
       or coalesce(credit_score, -1) <> coalesce(prev_score, -1)
       or coalesce(segment, '~') <> coalesce(prev_segment, '~')
) v
-- name / city from the customer's first snapshot version (not from today's staging): a customer quarantined later keeps
-- its whole history, so its facts never point at vanished versions (verifier 2026-11-29)
join (select customer_id, full_name, city
      from (select customer_id, full_name, city,
                   row_number() over (partition by customer_id order by dbt_valid_from) as rn
            from {{ ref('customer_history_snapshot') }}) f
      where rn = 1) c on c.customer_id = v.customer_id
