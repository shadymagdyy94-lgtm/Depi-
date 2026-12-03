"""
Bronze layer data-quality checks (phase 10 starts here; dbt tests take over from Silver).

  .venv\\Scripts\\python -m pytest tests\\test_bronze.py -q        (or run this file directly)

1. every table is in the warehouse view and its row count = the source CSV (load log)
2. zero transformation: every partition equals its own source CSV (path from the load log), row for row
3. audit columns are filled on every row
4. the primary key is unique and never null
5. every foreign key resolves (customer / account / loan)
6. the load log has one 'loaded' row per table and partition, and a rerun did not rewrite a partition

BRONZE_TEST_EXTRACT_DATE=YYYY-MM-DD limits the row-for-row check to that day's partition (the daily DAG passes {{ ds }}:
older landing folders may be archived, and re-reading every past extract each night would grow without end).
"""
import csv
import os
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bronze"))
from contract import AUDIT_COLUMNS, KEYS, TABLES  # noqa: E402

WAREHOUSE = ROOT / "warehouse" / "fintech.duckdb"
LOG = ROOT / "lake" / "_audit" / "bronze_load_log.csv"
FKS = [  # (table, column, parent table, parent key)
    ("accounts", "customer_id", "customers", "customer_id"),
    ("cards", "customer_id", "customers", "customer_id"),
    ("cards", "account_id", "accounts", "account_id"),
    ("loans", "customer_id", "customers", "customer_id"),
    ("installments", "loan_id", "loans", "loan_id"),
    ("collections", "loan_id", "loans", "loan_id"),
    ("collections", "customer_id", "customers", "customer_id"),
    ("limits", "customer_id", "customers", "customer_id"),
    ("customer_snapshots", "customer_id", "customers", "customer_id"),
    ("transactions", "account_id", "accounts", "account_id"),
    ("transactions", "customer_id", "customers", "customer_id"),
]


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(WAREHOUSE), read_only=True)
    yield c
    c.close()


def loads():
    with LOG.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def source_of(r):
    """The load log keeps the absolute path of the PC that loaded it (E:\\... on Windows); inside the Airflow container
    the project is /opt/fintech, so a path under data/ or landing/ is re-rooted on this project folder."""
    p = (r.get("source_path") or str(ROOT / "data" / "csv" / r["source_file"])).replace("\\", "/")
    if not Path(p).exists():
        for marker in ("/data/", "/landing/"):
            if marker in p:
                return (ROOT / p[p.index(marker) + 1:]).as_posix()
    return p


@pytest.mark.parametrize("table", list(TABLES))
def test_row_count_matches_source(con, table):
    superseded = {r["batch_id"] for r in loads() if r["table"] == table and r["status"] == "superseded"}
    loaded = [r for r in loads() if r["table"] == table and r["status"] == "loaded" and r["batch_id"] not in superseded]
    assert loaded, f"{table} never loaded"
    expected = sum(int(r["rows_source"]) for r in loaded)
    assert con.execute(f"SELECT count(*) FROM bronze.{table}").fetchone()[0] == expected


@pytest.mark.parametrize("table", list(TABLES))
def test_zero_transformation(con, table):
    """Every loaded partition equals its own source CSV (read with the contract types), row for row."""
    cols = TABLES[table]
    names = ", ".join(cols)
    types = ", ".join(f"'{c}': '{t}'" for c, t in cols.items())
    only = os.getenv("BRONZE_TEST_EXTRACT_DATE")
    superseded = {r["batch_id"] for r in loads() if r["table"] == table and r["status"] == "superseded"}
    for r in [r for r in loads() if r["table"] == table and r["status"] == "loaded"
              and r["batch_id"] not in superseded and (not only or r["extract_date"] == only)]:
        src = source_of(r)
        csv_rel = (f"read_csv('{src}', header = true, columns = {{{types}}}, dateformat = '%Y-%m-%d', "
                   f"timestampformat = '%Y-%m-%d %H:%M:%S', nullstr = '', auto_detect = false)")
        part = f"(SELECT {names} FROM bronze.{table} WHERE extract_date = DATE '{r['extract_date']}')"
        diff = con.execute(f"""
            SELECT count(*) FROM (
                (SELECT * FROM {part} EXCEPT ALL SELECT {names} FROM {csv_rel})
                UNION ALL
                (SELECT {names} FROM {csv_rel} EXCEPT ALL SELECT * FROM {part})
            )""").fetchone()[0]
        assert diff == 0, f"{table} {r['extract_date']}: {diff} rows differ from {src}"


@pytest.mark.parametrize("table", list(TABLES))
def test_audit_columns_filled(con, table):
    cond = " OR ".join(f"{c} IS NULL" for c in AUDIT_COLUMNS)
    assert con.execute(f"SELECT count(*) FROM bronze.{table} WHERE {cond}").fetchone()[0] == 0


@pytest.mark.parametrize("table", list(TABLES))
def test_primary_key_unique(con, table):
    key = KEYS[table]
    key = ", ".join(key) if isinstance(key, tuple) else key
    nulls = " OR ".join(f"{k.strip()} IS NULL" for k in key.split(","))
    assert con.execute(f"SELECT count(*) FROM bronze.{table} WHERE {nulls}").fetchone()[0] == 0
    dups = con.execute(f"SELECT count(*) FROM (SELECT {key}, extract_date FROM bronze.{table} "
                       f"GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
    assert dups == 0, f"{table}: {dups} duplicated keys"


@pytest.mark.parametrize("table,col,parent,pk", FKS)
def test_foreign_keys_resolve(con, table, col, parent, pk):
    orphans = con.execute(f"SELECT count(*) FROM bronze.{table} t WHERE t.{col} IS NOT NULL AND NOT EXISTS "
                          f"(SELECT 1 FROM bronze.{parent} p WHERE p.{pk} = t.{col})").fetchone()[0]
    assert orphans == 0, f"{table}.{col}: {orphans} orphans"


def test_partitions_loaded_once():
    # a batch moved aside by a corrected re-delivery (status "superseded") no longer counts as the partition's load
    superseded = {(r["table"], r["extract_date"], r["batch_id"]) for r in loads() if r["status"] == "superseded"}
    seen = {}
    for r in loads():
        if r["status"] == "loaded" and (r["table"], r["extract_date"], r["batch_id"]) not in superseded:
            k = (r["table"], r["extract_date"])
            assert k not in seen, f"{k} loaded twice (batches {seen[k]} and {r['batch_id']})"
            seen[k] = r["batch_id"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
