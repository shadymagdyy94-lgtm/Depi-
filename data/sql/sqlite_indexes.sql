-- Indexes created after the bulk load (faster load, then fast joins)
CREATE INDEX ix_accounts_customer      ON accounts(customer_id);
CREATE INDEX ix_cards_customer         ON cards(customer_id);
CREATE INDEX ix_loans_customer         ON loans(customer_id);
CREATE INDEX ix_loans_status           ON loans(loan_status);
CREATE INDEX ix_installments_loan      ON installments(loan_id);
CREATE INDEX ix_installments_due       ON installments(due_date);
CREATE INDEX ix_collections_loan       ON collections(loan_id);
CREATE INDEX ix_limits_customer        ON limits(customer_id, effective_date);
CREATE INDEX ix_transactions_account   ON transactions(account_id);
CREATE INDEX ix_transactions_customer  ON transactions(customer_id);
CREATE INDEX ix_transactions_ts        ON transactions(transaction_ts);
ANALYZE;
