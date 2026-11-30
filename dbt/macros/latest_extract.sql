{# Bronze keeps every daily extract (immutable partitions). Staging reads ONE extract: the day the pipeline is processing
   (--vars '{extract_date: YYYY-MM-DD}', passed by the DAG as {{ ds }}), or the newest one when no day is given
   (local runs). Re-running an old day therefore processes that day's data, not the newest (verifier 2026-11-29). #}
{% macro latest_extract(source_relation) -%}
    select * from {{ source_relation }}
    {%- if var('extract_date', none) %}
    where extract_date = cast('{{ var("extract_date") }}' as date)
    {%- else %}
    where extract_date = (select max(extract_date) from {{ source_relation }})
    {%- endif %}
{%- endmacro %}
