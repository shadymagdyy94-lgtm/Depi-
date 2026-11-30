{# The ONLY SCD2 mechanism for customers (architecture document v1.1, §8). No hand-written MERGE.
   Tracked columns = BR-01 = star schema: full_name, risk_band, credit_score, segment.
   credit_limit is not a customers column (limits.csv) -> historised by models/silver/dim_limit_history.
   dbt adds dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to; the current row has dbt_valid_to IS NULL.
   invalidate_hard_deletes = false (verifier 2026-11-29): a customer missing from an extract (quarantined, or deleted at
   source) keeps its last valid version current instead of closing it, so one bad row never stops the pipeline;
   the dimension's relationship test to stg_customers warns about such customers. #}
{% snapshot customer_history_snapshot %}
  {{ config(
      target_schema = 'silver',
      unique_key    = 'customer_id',
      strategy      = 'check',
      check_cols    = ['full_name', 'risk_band', 'credit_score', 'segment'],
      invalidate_hard_deletes = false
  ) }}
  -- extract_date (not tracked) = the business date of the version (audit #5: dbt_valid_from is only the run time)
  select customer_id, full_name, risk_band, credit_score, segment, city, extract_date
  from {{ ref('stg_customers') }}
{% endsnapshot %}
