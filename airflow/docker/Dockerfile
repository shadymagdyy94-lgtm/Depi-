# Phase 8 - local Airflow for the FinTech Customer 360 DAG (FINTECH_ENV=local): Airflow 2.x + a separate venv with the
# project's own pinned dbt / duckdb / pandas versions (same as requirements.txt, so the DuckDB file stays compatible
# with the Windows side). dbt lives in its own venv because its dependencies clash with Airflow's constraints.
FROM apache/airflow:2.10.5-python3.12
USER root
RUN python -m venv /opt/dbt-venv && chown -R airflow: /opt/dbt-venv
USER airflow
RUN /opt/dbt-venv/bin/pip install --no-cache-dir dbt-core==1.12.7 dbt-duckdb==1.11.1 duckdb==2.0.1 pandas==3.1.1 \
    pyarrow==26.0.1 pytest==9.2.0 python-dotenv==1.2.4 snowflake-connector-python==5.2.0
# The airflow-home volume mounts here: a fresh volume copies this owner, otherwise it is root-owned and sqlite can't open
USER root
RUN mkdir -p /opt/airflow/state && chown airflow: /opt/airflow/state
USER airflow
