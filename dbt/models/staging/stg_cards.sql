-- Staging: newest extract of cards, columns as in the data contract (typed in Bronze) + lineage columns
select
    card_id, customer_id, account_id, card_number_masked, card_type, network, issue_date, expiry_date, card_limit_egp, status,
    extract_date, ingestion_time
from ({{ latest_extract(source('bronze', 'bronze_cards')) }}) src
