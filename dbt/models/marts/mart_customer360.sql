-- Gold: Customer 360 (architecture v1.2 §13.1, BR-03) - one row per current customer.
-- Exposure = open book only (Active - Current, Active - Overdue, Default (NPL)); Written Off / Closed are not exposure.
-- Default definition = fct_loans.is_default (dpd >= 90 or Default (NPL) / Written Off). Limits = current rows summed
-- across limit types. No phone / e-mail / national id in Gold (PII rule §10).
with cust as (
    select customer_sk, customer_id, full_name, segment, city, risk_band, credit_score, valid_from
    from {{ ref('dim_customer_history') }}
    where is_current = 1
),
lim as (
    select customer_id, sum(credit_limit_egp) as current_credit_limit
    from {{ ref('dim_limit_history') }}
    where is_current = 1
    group by customer_id
),
loans as (
    select customer_id,
           count(*)                                                                   as total_loans_count,
           sum(is_open)                                                               as open_loans_count,
           sum(case when is_open = 1 then outstanding_balance else 0 end)             as total_exposure,
           sum(case when is_open = 1 then overdue_amount else 0 end)                  as total_overdue_amount,
           max(case when is_open = 1 then dpd else 0 end)                             as max_dpd_open,
           max(is_default)                                                            as has_defaulted_loan,
           sum(loan_amount_egp)                                                       as lifetime_disbursed
    from {{ ref('fct_loans') }}
    group by customer_id
),
mig as (
    select customer_id,
           count(*)                                                                   as risk_changes_count,
           max(migration_date)                                                        as last_risk_change_date
    from {{ ref('int_customer_risk_changes') }}
    group by customer_id
)
select
    c.customer_id,
    c.customer_sk                                                                     as current_customer_sk,
    c.full_name,
    c.segment,
    c.city,
    c.risk_band                                                                       as current_risk_band,
    c.credit_score                                                                    as current_credit_score,
    cast(c.valid_from as date)                                                        as current_version_since,
    cast(coalesce(lim.current_credit_limit, 0) as decimal(16, 2))                     as current_credit_limit,
    coalesce(l.total_loans_count, 0)                                                  as total_loans_count,
    coalesce(l.open_loans_count, 0)                                                   as open_loans_count,
    cast(coalesce(l.total_exposure, 0) as decimal(16, 2))                             as total_exposure,
    cast(coalesce(l.total_overdue_amount, 0) as decimal(16, 2))                       as total_overdue_amount,
    coalesce(l.max_dpd_open, 0)                                                       as max_dpd_open,
    cast(round(100.0 * {{ safe_divide('coalesce(l.total_exposure, 0)', 'lim.current_credit_limit') }}, 2)
         as decimal(9, 2))                                                            as limit_utilization_pct,   -- NULL when there is no limit
    coalesce(l.has_defaulted_loan, 0)                                                 as has_defaulted_loan,
    cast(coalesce(l.lifetime_disbursed, 0) as decimal(18, 2))                         as lifetime_disbursed,
    coalesce(m.risk_changes_count, 0)                                                 as risk_changes_count,
    m.last_risk_change_date,
    {{ dbt.current_timestamp() }}                                                     as last_updated_at
from cust c
left join lim     on lim.customer_id = c.customer_id
left join loans l on l.customer_id = c.customer_id
left join mig   m on m.customer_id = c.customer_id
