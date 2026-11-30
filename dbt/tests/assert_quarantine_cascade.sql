-- Audit 2026-11-29 #7: nothing valid may point at something quarantined or unknown (no silent loss in later joins)
select 'loan without valid customer' as problem, l.loan_id as id from {{ ref('stg_loans') }} l
where not exists (select 1 from {{ ref('stg_customers') }} c where c.customer_id = l.customer_id)
union all
select 'installment without valid loan', i.installment_id from {{ ref('stg_installments') }} i
where not exists (select 1 from {{ ref('stg_loans') }} l where l.loan_id = i.loan_id)
union all
select 'collection without valid loan', c.collection_id from {{ ref('stg_collections') }} c
where not exists (select 1 from {{ ref('stg_loans') }} l where l.loan_id = c.loan_id)
