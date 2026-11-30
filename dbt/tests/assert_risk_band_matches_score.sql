{{ config(severity='warn') }}
-- risk_band comes from the source system; warn when it disagrees with the source's own score rule (architecture §13)
select c.customer_id, c.risk_band, c.credit_score
from {{ ref('stg_customers') }} c
join {{ ref('risk_band_rules') }} r on r.risk_band = c.risk_band
where c.credit_score not between r.min_score and r.max_score
