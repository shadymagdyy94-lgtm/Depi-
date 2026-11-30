-- SCD2 credit-limit dimension (architecture v1.1 §8): limits.csv is already an event log (effective_date), so each
-- event opens a version and the next event of the same customer + limit type closes it. Not a dbt snapshot.
-- Several events of one customer + limit type on the SAME day -> only the last one (highest limit_id) is the limit of
-- that day; the others would be zero-length versions (audit 2026-11-29 #6: 58,756 rows had valid_from = valid_to).
-- Never joined to facts on customer_id: marts read is_current = 1, PIT queries use valid_from <= d < valid_to.
select
    limit_sk, customer_id, limit_type, credit_limit_egp, change_reason, valid_from,
    coalesce(next_from, cast('9999-12-31' as {{ dbt.type_timestamp() }}))             as valid_to,
    case when next_from is null then 1 else 0 end                                     as is_current,
    events_that_day
from (
    select
        limit_id                                                                      as limit_sk,
        customer_id, limit_type, credit_limit_egp, change_reason,
        cast(effective_date as {{ dbt.type_timestamp() }})                           as valid_from,
        cast(lead(effective_date) over (partition by customer_id, limit_type
                                        order by effective_date) as {{ dbt.type_timestamp() }}) as next_from,
        events_that_day
    from (
        select l.*,
               row_number() over (partition by customer_id, limit_type, effective_date order by limit_id desc) as rn_day,
               count(*)     over (partition by customer_id, limit_type, effective_date)                      as events_that_day
        from {{ ref('stg_limits') }} l
    ) d
    where rn_day = 1
) e
