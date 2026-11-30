select
    collection_id, loan_id, customer_id, collection_date, dpd_at_action, bucket, action,
    amount_due, recovered_amount, agent_id, extract_date, ingestion_time
from {{ ref('_checked_collections') }}
where reject_reason is null
