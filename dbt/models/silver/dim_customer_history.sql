-- SCD2 customer dimension (architecture v1.1 §7-8): dbt snapshot versions + the back-filled monthly history.
-- Half-open intervals [valid_from, valid_to); current row: valid_to = 9999-12-31, is_current = 1.
-- Audit 2026-11-29 fixes:
--   #5 valid_from of a snapshot version = the extract_date it was captured from (business date), not the dbt run time;
--      several runs on the same extract keep only the last version of that day.
--   #3 valid_to = the next version's valid_from over the WHOLE history (back-fill + snapshot), so versions can never
--      overlap and the history is contiguous by construction. A customer deleted at source (snapshot hard delete)
--      ends at the time dbt saw it disappear.
-- Seam rule: when the last back-filled version has the same tracked values as the first snapshot version, they are one
-- version -> the snapshot row keeps its customer_sk and takes the earlier valid_from; that back-filled row is dropped.
with snap as (
    select s.*,
           cast(coalesce(s.extract_date, cast(s.dbt_valid_from as date)) as {{ dbt.type_timestamp() }}) as biz_from,
           row_number() over (partition by s.customer_id, coalesce(s.extract_date, cast(s.dbt_valid_from as date))
                              order by s.dbt_valid_from desc) as last_of_day
    from {{ ref('customer_history_snapshot') }} s
),
snap1 as (
    select s.*, row_number() over (partition by customer_id order by biz_from) as rn
    from snap s where last_of_day = 1
),
back as (
    select b.*, row_number() over (partition by customer_id order by valid_from desc) as rn_desc
    from {{ ref('int_customer_backfill') }} b
),
seam as (   -- last back-filled version that equals the first snapshot version
    select b.customer_id, b.valid_from
    from back b
    join snap1 s on s.customer_id = b.customer_id and s.rn = 1 and b.rn_desc = 1
    where coalesce(b.full_name, '~') = coalesce(s.full_name, '~')
      and coalesce(b.risk_band, '~') = coalesce(s.risk_band, '~')
      and coalesce(b.credit_score, -1) = coalesce(s.credit_score, -1)
      and coalesce(b.segment, '~') = coalesce(s.segment, '~')
),
versions as (
    select
        s.dbt_scd_id                                                                  as customer_sk,
        s.customer_id, s.full_name, s.risk_band, s.credit_score, s.segment, s.city,
        case when s.rn = 1 and m.customer_id is not null then m.valid_from else s.biz_from end as valid_from,
        s.dbt_valid_to                                                                as deleted_at,
        'snapshot'                                                                    as record_source
    from snap1 s
    left join seam m on m.customer_id = s.customer_id
    union all
    select
        {{ dbt_utils.generate_surrogate_key(['b.customer_id', 'b.valid_from']) }}    as customer_sk,
        b.customer_id, b.full_name, b.risk_band, b.credit_score, b.segment, b.city,
        b.valid_from,
        cast(null as {{ dbt.type_timestamp() }})                                      as deleted_at,
        'backfill'                                                                    as record_source
    from back b
    where not exists (select 1 from seam m where m.customer_id = b.customer_id and m.valid_from = b.valid_from)
),
chained as (
    select v.*,
           lead(valid_from) over (partition by customer_id order by valid_from)       as next_from,
           row_number()     over (partition by customer_id order by valid_from)       as version_no
    from versions v
)
select
    customer_sk, customer_id, full_name, risk_band, credit_score, segment, city,
    valid_from,
    coalesce(next_from, deleted_at, cast('9999-12-31' as {{ dbt.type_timestamp() }})) as valid_to,
    case when next_from is null and deleted_at is null then 1 else 0 end              as is_current,
    version_no,
    record_source
from chained
