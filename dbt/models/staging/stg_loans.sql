select
    loan_id, customer_id, product_type, loan_amount_egp, interest_rate, tenor_months,
    disbursement_date, maturity_date, monthly_installment, repayment_behaviour,
    total_paid, overdue_amount, outstanding_balance, dpd, loan_status, dpd_bucket, closed_date,
    extract_date, ingestion_time
from {{ ref('_checked_loans') }}
where reject_reason is null
