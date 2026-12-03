-- Gold: customers by risk band as of every month end + the extract date x segment (BR-06 "risk band trend", doc §14
-- Risk Analytics, 2026-12-03). Point-in-time from the SCD2 history: the version valid on date d
-- (valid_from <= d < valid_to) gives that day's risk band, score and segment; customers who joined later are not counted.
with snap_dates as (
    select date_sk as snapshot_date_sk, full_date as snapshot_date
    from {{ ref('dim_date') }}
    where (is_month_end = 1 and full_date >= (select min(valid_from) from {{ ref('dim_customer_history') }})
           and full_date < (select max(extract_date) from {{ ref('fct_installments') }}))
       or full_date = (select max(extract_date) from {{ ref('fct_installments') }})
)
select
    s.snapshot_date_sk,
    s.snapshot_date,
    h.risk_band,
    h.segment,
    count(*)                                                                                  as customers,
    cast(avg(1.0 * h.credit_score) as decimal(9, 2))                                          as avg_credit_score,
    {{ dbt.current_timestamp() }}                                                             as last_updated_at
from snap_dates s
join {{ ref('dim_customer_history') }} h
  on h.valid_from <= s.snapshot_date
 and h.valid_to > s.snapshot_date
group by s.snapshot_date_sk, s.snapshot_date, h.risk_band, h.segment
