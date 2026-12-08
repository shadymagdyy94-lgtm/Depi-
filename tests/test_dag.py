"""
The Airflow DAG without Airflow installed: tiny stand-ins for DAG / BashOperator / FileSensor record what the DAG file
builds, then we check the daily contract (audit 2026-11-29 #2, #5, #12) and the task order.

  .venv\\Scripts\\python -m pytest tests\\test_dag.py -q
"""
import importlib.util
import sys
import types
from pathlib import Path

DAG_FILE = Path(__file__).resolve().parents[1] / "airflow" / "dags" / "fintech_customer360_dag.py"
TASKS = {}


class _Task:
    def __init__(self, task_id, **kw):
        self.task_id, self.kw, self.downstream = task_id, kw, []
        TASKS[task_id] = self

    def __rshift__(self, other):
        self.downstream.append(other)
        return other


class _DAG:
    def __init__(self, dag_id, **kw):
        self.dag_id, self.kw = dag_id, kw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def load(source="files"):
    """source="files": the original daily file drop ({{ ds }}); "snowflake": extract from Snowflake first (2026-12-08)."""
    import os
    os.environ["FINTECH_SOURCE"] = source
    TASKS.clear()
    mods = {"airflow": types.ModuleType("airflow"), "airflow.operators": types.ModuleType("airflow.operators"),
            "airflow.operators.bash": types.ModuleType("airflow.operators.bash"),
            "airflow.sensors": types.ModuleType("airflow.sensors"),
            "airflow.sensors.filesystem": types.ModuleType("airflow.sensors.filesystem")}
    mods["airflow"].DAG = _DAG
    mods["airflow.operators.bash"].BashOperator = _Task
    mods["airflow.sensors.filesystem"].FileSensor = _Task
    sys.modules.update(mods)
    spec = importlib.util.spec_from_file_location("dagfile", DAG_FILE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def chain():
    first = TASKS["wait_for_extract"]
    order, t = [], first
    while t:
        order.append(t.task_id)
        t = t.downstream[0] if t.downstream else None
    return order


def test_order_staging_before_snapshot_and_gold_last():
    load()
    assert chain() == ["wait_for_extract", "ingest_bronze", "bronze_contract_checks", "resume_sql_pool",
                       "dbt_source_freshness", "dbt_build_staging", "dbt_snapshot", "dbt_build_silver",
                       "dbt_build_gold", "refresh_powerbi", "pause_sql_pool"]


def test_daily_landing_contract():
    m = load()
    assert TASKS["wait_for_extract"].kw["filepath"].endswith("/landing/{{ ds }}/_SUCCESS")
    cmd = TASKS["ingest_bronze"].kw["bash_command"]
    assert "--extract-date {{ ds }}" in cmd and "--source-dir /opt/fintech/landing/{{ ds }}" in cmd
    assert "BRONZE_TEST_EXTRACT_DATE={{ ds }}" in TASKS["bronze_contract_checks"].kw["bash_command"]
    assert m.dag.kw["catchup"] is True and m.dag.kw["max_active_runs"] == 1 and m.default_args["depends_on_past"] is True


def test_dbt_targets_synapse_and_pool_always_paused():
    load()
    for t in ("dbt_source_freshness", "dbt_build_staging", "dbt_snapshot", "dbt_build_silver", "dbt_build_gold"):
        assert "DBT_TARGET=synapse" in TASKS[t].kw["bash_command"], t
    assert TASKS["pause_sql_pool"].kw["trigger_rule"] == "all_done"


def test_seed_before_staging_and_day_passed_to_dbt():
    load()
    st = TASKS["dbt_build_staging"].kw["bash_command"]
    assert st.index(" seed") < st.index("build --select staging")
    for task in ("dbt_build_staging", "dbt_snapshot", "dbt_build_silver", "dbt_build_gold"):
        assert "extract_date" in TASKS[task].kw["bash_command"] and "{{ ds }}" in TASKS[task].kw["bash_command"], task


def test_refresh_script_exists_and_skips_when_not_configured():
    import subprocess
    script = DAG_FILE.parents[1] / "scripts" / "refresh_powerbi.py"
    assert script.exists()
    env = {k: v for k, v in __import__("os").environ.items() if not k.startswith("PBI_")}
    r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "not configured" in r.stdout


def test_gold_reconciliation_runs_after_marts_not_in_silver():
    # the Gold reconciliation tests compare rebuilt marts with Silver: in the Silver task they would compare yesterday's
    # marts with today's Silver and fail (phase 7, 2026-11-30)
    load()
    silver = TASKS["dbt_build_silver"].kw["bash_command"]
    gold = TASKS["dbt_build_gold"].kw["bash_command"]
    assert "--exclude tag:gold" in silver
    assert gold.index("run --select marts") < gold.index("test --select marts tag:gold")


def test_freshness_only_for_a_run_that_is_due_now():
    # 2026-12-03: a replay / backfill of a past day would always be STALE (its ingestion_time is old) -> skip it
    import re
    m = load()
    cmd = TASKS["dbt_source_freshness"].kw["bash_command"]
    assert "data_interval_end.int_timestamp" in cmd and "skipped (replay" in cmd and "source freshness; fi" in cmd
    sla = re.search(r"error_after: \{count: (\d+), period: hour\}",
                    (DAG_FILE.parents[2] / "dbt" / "models" / "sources.yml").read_text(encoding="utf-8"))
    assert m.FRESH_SLA == int(sla.group(1)) * 3600 and f"-gt {m.FRESH_SLA}" in cmd


def test_local_mode_same_tasks_duckdb_and_no_azure(monkeypatch):
    # phase 8: FINTECH_ENV=local runs the same DAG in Docker on the DuckDB warehouse; Azure-only steps are skipped
    monkeypatch.setenv("FINTECH_ENV", "local")
    load()
    assert chain()[0] == "wait_for_extract" and len(chain()) == 11
    for t in ("dbt_source_freshness", "dbt_build_staging", "dbt_snapshot", "dbt_build_silver", "dbt_build_gold"):
        assert "DBT_TARGET=local" in TASKS[t].kw["bash_command"], t
    assert "upload_adls" not in TASKS["ingest_bronze"].kw["bash_command"]
    assert "az synapse" not in TASKS["resume_sql_pool"].kw["bash_command"] + TASKS["pause_sql_pool"].kw["bash_command"]
    # phase 9: locally the Power BI model reads Parquet exported from the tested Gold
    assert "powerbi/export_gold.py" in TASKS["refresh_powerbi"].kw["bash_command"]


def test_azure_mode_refreshes_power_bi_service(monkeypatch):
    monkeypatch.delenv("FINTECH_ENV", raising=False)
    load()
    assert "refresh_powerbi.py" in TASKS["refresh_powerbi"].kw["bash_command"]


def test_snowflake_source_extracts_first_and_uses_its_as_of_date():
    load("snowflake")
    ex = TASKS["extract_from_snowflake"]
    assert "bronze/snowflake_extract.py --print-as-of" in ex.kw["bash_command"]
    assert ex.downstream == [TASKS["wait_for_extract"]] and len(chain()) == 11
    x = "{{ ti.xcom_pull(task_ids='extract_from_snowflake') }}"
    assert TASKS["wait_for_extract"].kw["filepath"] == f"/opt/fintech/landing/{x}/_SUCCESS"
    cmd = TASKS["ingest_bronze"].kw["bash_command"]
    assert f"--extract-date {x}" in cmd and "--supersede" in cmd
    for task in ("dbt_build_staging", "dbt_snapshot", "dbt_build_silver", "dbt_build_gold"):
        assert x in TASKS[task].kw["bash_command"] and "{{ ds }}" not in TASKS[task].kw["bash_command"], task
    load("files")
