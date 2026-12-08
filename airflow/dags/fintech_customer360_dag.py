"""FinTech Customer 360 — daily pipeline (architecture document v1.1, §10). Airflow is the only orchestrator.

Order: wait for the day's extract -> Bronze -> contract checks -> resume pool -> freshness -> staging -> snapshot (it selects
from ref('stg_customers'), so staging runs first) -> Silver -> Gold -> Power BI (Import) refresh -> pause pool.

Daily contract (audit 2026-11-29 #2): the source system drops each day's 9 CSV files in landing/<ds>/ and writes
landing/<ds>/_SUCCESS last. The sensor waits for that marker (a fixed file that always exists would never wait), the
ingest reads only that folder, and the Bronze check compares only that day's partition with its files.
Days run one at a time and in order (catchup, max_active_runs=1, depends_on_past): staging reads exactly that day's
extract (--vars extract_date) and the snapshot records that day's changes, so days are never skipped or reordered.
Gold marts (phase 7) are built and reconciled to Silver in dbt_build_gold; refresh_powerbi.py skips cleanly until Power BI
is configured (phase 9). On Azure the pods share the project volume (/opt/fintech) so the Bronze checks see the lake.

Source = Snowflake (2026-12-08, FINTECH_SOURCE=snowflake, the default): the team's data in Snowflake is the project's
data. A first task, extract_from_snowflake, reads FINTECH_DB.BRONZE and writes the extract in our contract to
landing/<as-of>/ (bronze/snowflake_extract.py); its last output line is the as-of date, which replaces {{ ds }} in every
later task (the data's own business date: Snowflake batches keep their portfolio as-of date). Re-extracts of the same
as-of date are re-deliveries (--supersede). FINTECH_SOURCE=files keeps the original daily file drop in landing/<ds>/.

Local run (phase 8, FINTECH_ENV=local, airflow/docker): the same 11 tasks in the same order inside Docker; dbt builds the
DuckDB warehouse (target local) instead of Synapse, and the two Azure-only steps (ADLS upload, pool resume/pause) log
"skipped (local)" and succeed. Azure stays the default.
"""
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.sensors.filesystem import FileSensor

PROJECT = "/opt/fintech"
SNOWFLAKE = os.getenv("FINTECH_SOURCE", "snowflake") == "snowflake"
EXTRACT = "{{ ti.xcom_pull(task_ids='extract_from_snowflake') }}" if SNOWFLAKE else "{{ ds }}"   # business date of the run
LANDING = f"{PROJECT}/landing/{EXTRACT}"
PYBIN = os.getenv("FINTECH_PY", "python")                     # local Docker image: the dbt venv's python
PY = f"cd {PROJECT} && {PYBIN}"
LOCAL = os.getenv("FINTECH_ENV", "azure") == "local"
DBT = f"cd {PROJECT}/dbt && DBT_TARGET={'local' if LOCAL else 'synapse'} {os.getenv('FINTECH_DBT', 'dbt')}"   # Azure: dbt builds in the Synapse pool
DAY = f"--vars '{{extract_date: \"{EXTRACT}\"}}'"             # staging reads exactly this day's extract
LAYER = "--indirect-selection cautious"   # a layer's build runs only tests whose models are all in that layer
POOL = ("echo 'sql pool {action}: skipped (local)'" if LOCAL else
        "az synapse sql pool {action} --workspace-name $SYNAPSE_WORKSPACE --name $SYNAPSE_POOL --resource-group $AZ_RG")
UPLOAD = "echo 'ADLS upload: skipped (local)'" if LOCAL else f"{PY} bronze/upload_adls.py"
SOURCE_TABLES = ["customers", "loans", "installments", "collections", "limits", "customer_snapshots"]   # = snowflake_extract.SNOWFLAKE_TABLES
FRESH_SLA = 26 * 3600                     # seconds; same as error_after in dbt/models/sources.yml

default_args = {"retries": 2, "retry_delay": timedelta(minutes=5), "email_on_failure": True,
                "execution_timeout": timedelta(hours=2), "depends_on_past": True}

with DAG("fintech_customer360", start_date=datetime(2026, 11, 22), schedule="0 2 * * *", catchup=True,
         max_active_runs=1, default_args=default_args, tags=["depi", "fintech"]) as dag:
    if SNOWFLAKE:
        extract = BashOperator(task_id="extract_from_snowflake",
                               bash_command=f"{PY} bronze/snowflake_extract.py --print-as-of | tail -n 1")
    wait_for_extract = FileSensor(task_id="wait_for_extract", filepath=f"{LANDING}/_SUCCESS",
                                  poke_interval=300, timeout=2 * 3600, mode="reschedule")
    ingest_bronze = BashOperator(task_id="ingest_bronze",
                                 bash_command=f"{PY} bronze/ingest_bronze.py --extract-date {EXTRACT} --source-dir {LANDING}"
                                              + (" --supersede --tables " + " ".join(SOURCE_TABLES) if SNOWFLAKE else "") + f" && {UPLOAD}")
    bronze_checks = BashOperator(task_id="bronze_contract_checks",
                                 bash_command=f"cd {PROJECT} && BRONZE_TEST_EXTRACT_DATE={EXTRACT} {PYBIN} -m pytest tests/test_bronze.py -q -p no:cacheprovider")
    resume_pool = BashOperator(task_id="resume_sql_pool", bash_command=POOL.format(action="resume"))
    # Freshness compares the last ingestion_time with NOW, so a replay / backfill of a past day (its extract is already in
    # Bronze -> skipped_exists) would always be STALE. It runs only when the run is due now: started within 26 h (the
    # error_after SLA) of its data interval end; older days log "skipped (replay)" and the pipeline continues (2026-12-03).
    freshness = BashOperator(task_id="dbt_source_freshness",
                             bash_command=f"if [ $(( $(date +%s) - {{{{ data_interval_end.int_timestamp }}}} )) -gt {FRESH_SLA} ]; "
                                          f"then echo 'source freshness: skipped (replay of {{{{ ds }}}})'; "
                                          f"else {DBT} source freshness; fi")
    staging = BashOperator(task_id="dbt_build_staging",          # seeds first: dim_date / risk_band_rules (verifier)
                           bash_command=f"{DBT} seed && {DBT} build --select staging {LAYER} {DAY}")
    snapshot = BashOperator(task_id="dbt_snapshot", bash_command=f"{DBT} snapshot {DAY}")
    silver = BashOperator(task_id="dbt_build_silver",
                          bash_command=f"{DBT} build --select silver {LAYER} {DAY} && {DBT} test --select test_type:singular --exclude tag:gold {DAY}")
    # Gold (phase 7): build the marts, then test them (eager: incl. relationships to Silver dims / dim_date, which the
    # cautious build skips) + the Gold reconciliation tests (tag:gold). They compare rebuilt marts with Silver, so they
    # run after the marts, never in the Silver task.
    gold = BashOperator(task_id="dbt_build_gold",
                        bash_command=f"{DBT} run --select marts {DAY} && {DBT} test --select marts tag:gold {DAY}")
    # Power BI REST dataset refresh; skips cleanly until Power BI is configured (phase 9). Local: the model (Import)
    # reads powerbi/data/*.parquet, so the task re-exports them from the tested Gold; Refresh in Desktop picks them up.
    powerbi = BashOperator(task_id="refresh_powerbi",
                           bash_command=f"{PY} powerbi/export_gold.py" if LOCAL else f"{PY} airflow/scripts/refresh_powerbi.py")
    pause_pool = BashOperator(task_id="pause_sql_pool", bash_command=POOL.format(action="pause"), trigger_rule="all_done",
                              depends_on_past=False)

    if SNOWFLAKE:
        extract >> wait_for_extract
    (wait_for_extract >> ingest_bronze >> bronze_checks >> resume_pool >> freshness >> staging >> snapshot
     >> silver >> gold >> powerbi >> pause_pool)
