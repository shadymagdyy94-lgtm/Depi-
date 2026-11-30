-- Risk R-04: exactly one current version per customer (fails = returns rows)
select customer_id, sum(is_current) as current_rows
from {{ ref('dim_customer_history') }}
group by customer_id
having sum(is_current) <> 1
