{{ config(tags=['gold']) }}
-- mart_risk_band_trend on the extract date = today's customers by risk band and segment (mart_customer360), and on
-- every date a customer is counted once (one valid SCD2 version per day).
with last_snap as (
    select max(snapshot_date) as d from {{ ref('mart_risk_band_trend') }}
),
today as (
    select risk_band, segment, sum(customers) as customers
    from {{ ref('mart_risk_band_trend') }}
    where snapshot_date = (select d from last_snap)
    group by risk_band, segment
),
current_book as (
    select current_risk_band as risk_band, segment, count(*) as customers
    from {{ ref('mart_customer360') }}
    group by current_risk_band, segment
),
per_date as (
    select snapshot_date, sum(customers) as counted
    from {{ ref('mart_risk_band_trend') }}
    group by snapshot_date
),
distinct_per_date as (
    select s.snapshot_date, count(distinct h.customer_id) as customers
    from (select distinct snapshot_date from {{ ref('mart_risk_band_trend') }}) s
    join {{ ref('dim_customer_history') }} h on h.valid_from <= s.snapshot_date and h.valid_to > s.snapshot_date
    group by s.snapshot_date
)
select 'today ' || coalesce(t.risk_band, c.risk_band) || ' ' || coalesce(t.segment, c.segment) as check_name,
       t.customers as gold_value, c.customers as silver_value
from today t
full outer join current_book c on c.risk_band = t.risk_band and c.segment = t.segment
where coalesce(t.customers, 0) <> coalesce(c.customers, 0)
union all
select 'one version per customer and date', p.counted, d.customers
from per_date p
join distinct_per_date d on d.snapshot_date = p.snapshot_date
where p.counted <> d.customers
