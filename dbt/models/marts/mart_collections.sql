-- Gold: collections by week x DPD bucket x action x segment (BR-05).
-- Recovery rate = SUM(recovered_amount) / SUM(amount_due) (the only name used for this measure, v1.2 §13.1);
-- re-aggregate in Power BI as a ratio of sums, never as an average of rates.
-- week_start = Monday of the collection week on every engine (macro week_start). The first and the last week of the
-- data can be partial (first week 2025-11-17 holds only 2025-11-23).
-- segment = the customer's segment on the action date (point-in-time version), so Power BI RLS by segment applies.
select
    {{ date_sk(week_start('c.collection_date')) }}                                    as week_start_sk,
    {{ week_start('c.collection_date') }}                                             as week_start,
    c.bucket,
    case c.bucket when '1-30' then 1 when '31-60' then 2 when '61-90' then 3
                  when '91-180' then 4 when '180+' then 5 end                         as bucket_order,
    c.action,
    d.segment,
    count(*)                                                                          as actions_count,
    count(distinct c.loan_id)                                                         as loans_count,
    count(distinct c.customer_id)                                                     as customers_count,
    cast(sum(c.amount_due) as decimal(18, 2))                                         as amount_due,
    cast(sum(c.recovered_amount) as decimal(18, 2))                                   as recovered_amount,
    cast({{ safe_divide('sum(c.recovered_amount)', 'sum(c.amount_due)') }} as decimal(9, 6)) as recovery_rate,
    cast(avg(1.0 * c.dpd_at_action) as decimal(9, 2))                                 as avg_dpd_at_action,
    {{ dbt.current_timestamp() }}                                                     as last_updated_at
from {{ ref('fct_collections') }} c
join {{ ref('dim_customer_history') }} d on d.customer_sk = c.customer_sk
group by {{ week_start('c.collection_date') }}, c.bucket, c.action, d.segment
