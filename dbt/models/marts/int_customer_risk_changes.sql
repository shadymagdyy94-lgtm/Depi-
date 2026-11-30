{{ config(materialized='ephemeral') }}
{#- Every change of risk band between two consecutive versions of a customer (architecture v1.2 §13.2, BR-06):
    LAG over the versions of dim_customer_history -> from/to band; supports all six transitions incl. direct LOW <-> HIGH
    jumps (the generated history has no LOW -> HIGH: no score >= 680 followed directly by < 580, verifier 2026-11-30).
    rank LOW = 1, MEDIUM = 2, HIGH = 3: Worsened = rank goes up, steps = |rank difference| (2 = direct jump).
    Versions that change only score / segment / name keep the same band and are not migrations.
    Subqueries, not CTEs: an ephemeral model is injected as a CTE and T-SQL forbids nested WITH. -#}
select
    customer_sk                                                                       as migration_id,   -- the version the customer moved INTO (unique)
    customer_id,
    prev_customer_sk                                                                  as from_customer_sk,
    customer_sk                                                                       as to_customer_sk,
    prev_band                                                                         as from_risk,
    risk_band                                                                         as to_risk,
    prev_score                                                                        as from_credit_score,
    credit_score                                                                      as to_credit_score,
    segment,
    cast(valid_from as date)                                                          as migration_date,
    {{ date_sk('valid_from') }}                                                       as migration_date_sk,
    case when band_rank > prev_rank then 'Worsened' else 'Improved' end               as direction,
    abs(band_rank - prev_rank)                                                        as steps,
    record_source
from (
    select v.*,
           lag(customer_sk)  over (partition by customer_id order by valid_from)       as prev_customer_sk,
           lag(risk_band)    over (partition by customer_id order by valid_from)       as prev_band,
           lag(credit_score) over (partition by customer_id order by valid_from)       as prev_score,
           lag(band_rank)    over (partition by customer_id order by valid_from)       as prev_rank
    from (
        select d.*,
               case d.risk_band when 'LOW' then 1 when 'MEDIUM' then 2 when 'HIGH' then 3 end as band_rank
        from {{ ref('dim_customer_history') }} d
    ) v
) x
where prev_band is not null
  and risk_band <> prev_band
