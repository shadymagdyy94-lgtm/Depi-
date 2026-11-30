{{ config(severity='warn', tags=['gold']) }}
-- Customers whose open-book exposure is above their current credit limit (limit_utilization_pct > 100).
-- Warning, not a stop (a bank may lower a line after a risk review). History: the first generated limits ignored the
-- loans (31,469 of 49,288 customers with open loans above 100%); since 2026-11-30 the generator raises the line on
-- every disbursement to cover the open loans -> 0 rows (median utilization 45%, max 91%).
select customer_id, current_credit_limit, total_exposure, limit_utilization_pct
from {{ ref('mart_customer360') }}
where limit_utilization_pct > 100
