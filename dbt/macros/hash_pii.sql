{# SHA-256 of salt + value as 64 hex characters (architecture §11.2). Same result on DuckDB and Synapse.
   The salt is NOT in the SQL: it is read from the one-row table security.pii_salt, written outside dbt by
   bronze/set_pii_salt.py (locally) or by the platform team from Key Vault (Synapse; SELECT granted only to the dbt
   service principal). So the secret never appears in dbt's compiled SQL, logs or artifacts (verifier 2026-11-29).
   No table -> dbt fails instead of hashing with a known value. NULL stays NULL. #}
{% macro hash_pii(column) -%}
    {{ return(adapter.dispatch('hash_pii')(column)) }}
{%- endmacro %}

{% macro default__hash_pii(column) -%}
    case when {{ column }} is null then null
         else lower(convert(varchar(64), hashbytes('SHA2_256', concat((select salt from security.pii_salt), {{ column }})), 2)) end
{%- endmacro %}

{% macro duckdb__hash_pii(column) -%}
    case when {{ column }} is null then null else sha256(concat((select salt from security.pii_salt), {{ column }})) end
{%- endmacro %}
