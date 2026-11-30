-- Half-open SCD2 intervals: each version ends exactly where the next one starts, and valid_from < valid_to
select customer_id, version_no
from (
    select customer_id, version_no, valid_from, valid_to,
           lead(valid_from) over (partition by customer_id order by version_no) as next_from
    from {{ ref('dim_customer_history') }}
) v
where valid_from >= valid_to
   or (next_from is not null and next_from <> valid_to)
