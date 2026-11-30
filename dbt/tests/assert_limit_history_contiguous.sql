-- Audit 2026-11-29 #6: every limit version has a positive length and ends where the next one of the same
-- customer + limit type starts; exactly one current version per customer + limit type.
select customer_id, limit_type, 'bad interval' as problem
from (
    select customer_id, limit_type, valid_from, valid_to,
           lead(valid_from) over (partition by customer_id, limit_type order by valid_from) as next_from
    from {{ ref('dim_limit_history') }}
) v
where valid_from >= valid_to or (next_from is not null and next_from <> valid_to)
union all
select customer_id, limit_type, 'current rows <> 1'
from {{ ref('dim_limit_history') }}
group by customer_id, limit_type
having sum(is_current) <> 1
