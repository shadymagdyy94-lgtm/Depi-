"""
Bronze data contract — one place for the 9 source tables and their column types.

Types follow the Synapse Dedicated SQL Pool DDL (data/sql/synapse_bronze.sql; snowflake_bronze_ddl.sql = alternative):
STRING -> VARCHAR, NUMBER(p,s) -> DECIMAL(p,s), INT -> INTEGER, DATE, TIMESTAMP.
Bronze applies NO business transformation: values are only parsed into these types; a value that does not parse
fails the load (it is never silently changed).
"""

AUDIT_COLUMNS = ["ingestion_time", "source_file", "batch_id", "extract_date"]

TABLES: dict[str, dict[str, str]] = {
    "customers": {
        "customer_id": "VARCHAR", "full_name": "VARCHAR", "gender": "VARCHAR", "birth_date": "DATE",
        "national_id": "VARCHAR", "phone_number": "VARCHAR", "email": "VARCHAR", "city": "VARCHAR",
        "segment": "VARCHAR", "monthly_income_egp": "DECIMAL(14,2)", "employment_type": "VARCHAR",
        "join_date": "DATE", "kyc_status": "VARCHAR", "credit_score": "INTEGER", "risk_band": "VARCHAR",
        "borrower_category": "VARCHAR",
    },
    "accounts": {
        "account_id": "VARCHAR", "customer_id": "VARCHAR", "account_number": "VARCHAR", "account_type": "VARCHAR",
        "currency": "VARCHAR", "open_date": "DATE", "current_balance": "DECIMAL(16,2)", "status": "VARCHAR",
    },
    "cards": {
        "card_id": "VARCHAR", "customer_id": "VARCHAR", "account_id": "VARCHAR", "card_number_masked": "VARCHAR",
        "card_type": "VARCHAR", "network": "VARCHAR", "issue_date": "DATE", "expiry_date": "DATE",
        "card_limit_egp": "DECIMAL(14,2)", "status": "VARCHAR",
    },
    "loans": {
        "loan_id": "VARCHAR", "customer_id": "VARCHAR", "product_type": "VARCHAR", "loan_amount_egp": "DECIMAL(16,2)",
        "interest_rate": "DECIMAL(6,4)", "tenor_months": "INTEGER", "disbursement_date": "DATE",
        "maturity_date": "DATE", "monthly_installment": "DECIMAL(14,2)", "repayment_behaviour": "VARCHAR",
        "total_paid": "DECIMAL(16,2)", "overdue_amount": "DECIMAL(16,2)", "outstanding_balance": "DECIMAL(16,2)",
        "dpd": "INTEGER", "loan_status": "VARCHAR", "dpd_bucket": "VARCHAR", "closed_date": "DATE",
    },
    "installments": {
        "installment_id": "VARCHAR", "loan_id": "VARCHAR", "installment_no": "INTEGER", "due_date": "DATE",
        "amount_due": "DECIMAL(14,2)", "paid_date": "DATE", "amount_paid": "DECIMAL(14,2)",
        "days_past_due": "INTEGER", "status": "VARCHAR",
    },
    "collections": {
        "collection_id": "VARCHAR", "loan_id": "VARCHAR", "customer_id": "VARCHAR", "collection_date": "DATE",
        "dpd_at_action": "INTEGER", "bucket": "VARCHAR", "action": "VARCHAR", "amount_due": "DECIMAL(16,2)",
        "recovered_amount": "DECIMAL(16,2)", "agent_id": "VARCHAR",
    },
    "limits": {
        "limit_id": "VARCHAR", "customer_id": "VARCHAR", "credit_limit_egp": "DECIMAL(14,2)", "limit_type": "VARCHAR",
        "change_reason": "VARCHAR", "effective_date": "DATE",
    },
    "customer_snapshots": {
        "customer_id": "VARCHAR", "snapshot_date": "DATE", "credit_score": "INTEGER", "risk_band": "VARCHAR",
        "segment": "VARCHAR",
    },
    "transactions": {
        "transaction_id": "VARCHAR", "account_id": "VARCHAR", "customer_id": "VARCHAR", "transaction_ts": "TIMESTAMP",
        "transaction_type": "VARCHAR", "direction": "VARCHAR", "amount_egp": "DECIMAL(14,2)", "channel": "VARCHAR",
        "merchant_category": "VARCHAR", "status": "VARCHAR",
    },
}

# Primary key of each table (checked by the Bronze tests; Bronze itself never de-duplicates)
KEYS = {
    "customers": "customer_id", "accounts": "account_id", "cards": "card_id", "loans": "loan_id",
    "installments": "installment_id", "collections": "collection_id", "limits": "limit_id",
    "customer_snapshots": ("customer_id", "snapshot_date"), "transactions": "transaction_id",
}
