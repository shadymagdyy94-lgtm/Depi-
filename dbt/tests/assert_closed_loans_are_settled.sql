-- A closed loan carries no overdue amount, no DPD and no outstanding principal (was a warning until the generator fix of
-- 2026-11-29 removed 10,473 inconsistent loans; now an error so the problem cannot come back)
select loan_id, loan_status, overdue_amount, dpd, outstanding_balance
from {{ ref('fct_loans') }}
where loan_status = 'Closed - Paid Off' and (overdue_amount <> 0 or dpd <> 0 or outstanding_balance <> 0)
