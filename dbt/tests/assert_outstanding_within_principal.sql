-- outstanding_balance is remaining principal (data dictionary, 2026-11-29): never negative, never above the loan amount
select loan_id, loan_amount_egp, outstanding_balance
from {{ ref('fct_loans') }}
where outstanding_balance < 0 or outstanding_balance > loan_amount_egp
