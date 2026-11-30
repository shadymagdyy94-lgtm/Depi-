{{ config(materialized='table') }}   -- table, not view: the PII salt must not be readable in a view definition (audit #9)
-- Staging: valid customers of the newest extract, cleaned; PII hashed (architecture v1.1 §11.2). One row per customer.
select
    customer_id,
    trim(full_name)                         as full_name,
    upper(gender)                           as gender,
    birth_date,
    {{ hash_pii('national_id') }}           as national_id_hash,
    {{ hash_pii('phone_number') }}          as phone_hash,
    {{ hash_pii('lower(email)') }}          as email_hash,
    city,
    segment,
    monthly_income_egp,
    employment_type,
    join_date,
    kyc_status,
    credit_score,
    upper(risk_band)                        as risk_band,
    borrower_category,
    extract_date,
    ingestion_time
from {{ ref('_checked_customers') }}
where reject_reason is null
