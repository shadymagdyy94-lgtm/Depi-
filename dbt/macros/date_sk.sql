{# yyyymmdd integer key of dim_date; NULL stays NULL. YEAR/MONTH/DAY exist on DuckDB and T-SQL. #}
{% macro date_sk(col) -%}
    case when {{ col }} is null then null
         else year({{ col }}) * 10000 + month({{ col }}) * 100 + day({{ col }}) end
{%- endmacro %}
