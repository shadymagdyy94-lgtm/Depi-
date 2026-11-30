{# First day (Monday) of the week of a date, the same on every engine (verifier 2026-11-30: dbt.date_trunc('week') on
   T-SQL is DATEADD(week, DATEDIFF(week, 0, d), 0), and DATEDIFF(week) counts Sunday boundaries -> a Sunday landed in
   the NEXT week). 1900-01-01 was a Monday. #}
{% macro week_start(col) -%}
    {{ return(adapter.dispatch('week_start')(col)) }}
{%- endmacro %}

{% macro default__week_start(col) -%}
    dateadd(day, -(datediff(day, cast('19000101' as date), cast({{ col }} as date)) % 7), cast({{ col }} as date))
{%- endmacro %}

{% macro duckdb__week_start(col) -%}
    cast(date_trunc('week', cast({{ col }} as date)) as date)
{%- endmacro %}
