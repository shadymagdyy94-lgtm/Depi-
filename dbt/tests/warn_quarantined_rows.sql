{{ config(severity='warn') }}
-- Reports quarantined rows (warning, not a failure): the pipeline continues with the valid rows
select 'customers' as source_table, reject_reason from {{ ref('stg_customers__rejected') }}
union all
select 'loans', reject_reason from {{ ref('stg_loans__rejected') }}
union all
select 'collections', reject_reason from {{ ref('stg_collections__rejected') }}
union all
select 'installments', reject_reason from {{ ref('stg_installments__rejected') }}
