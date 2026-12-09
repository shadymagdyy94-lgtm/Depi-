"""
ingest_bronze.py behaviour on a tiny extract in a temporary lake (never touches lake/ or warehouse/):
a row-count mismatch publishes nothing (audit 2026-11-29 #8), a good load publishes one partition, a rerun skips it,
and a header that breaks the contract stops the load.

  .venv\\Scripts\\python -m pytest tests\\test_ingest.py -q
"""
import csv
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bronze"))
import ingest_bronze as ib  # noqa: E402


@pytest.fixture
def lake(tmp_path, monkeypatch):
    src = tmp_path / "landing"
    src.mkdir()
    sample = sorted((ROOT / "landing").glob("*/customers.csv"))      # the newest Snowflake extract (2026-12-09)
    if not sample:
        pytest.skip("no landing/<date>/customers.csv (run bronze/snowflake_extract.py --run)")
    with sample[-1].open(encoding="utf-8", newline="") as f:
        rows = [r for _, r in zip(range(51), csv.reader(f))]              # header + 50 rows
    with (src / "customers.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)
    monkeypatch.setattr(ib, "BRONZE", tmp_path / "lake" / "bronze")
    monkeypatch.setattr(ib, "LOG", tmp_path / "lake" / "_audit" / "log.csv")
    return src


def logged(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_mismatch_publishes_nothing(lake, monkeypatch):
    monkeypatch.setattr(ib, "source_rows", lambda p: 999)
    con = duckdb.connect()
    with pytest.raises(SystemExit):
        ib.ingest(con, "customers", "2026-11-23", "B1", lake)
    assert not list(ib.BRONZE.rglob("*.parquet")) and not list(ib.BRONZE.rglob("*.tmp"))
    assert logged(ib.LOG)[-1]["status"] == "ROW_COUNT_MISMATCH"
    # the same day can be loaded again once the problem is fixed (nothing was frozen)
    monkeypatch.setattr(ib, "source_rows", lambda p: 50)
    assert ib.ingest(con, "customers", "2026-11-23", "B2", lake)["status"] == "loaded"


def test_load_then_skip(lake):
    con = duckdb.connect()
    r = ib.ingest(con, "customers", "2026-11-23", "B1", lake)
    assert r["status"] == "loaded" and r["rows_written"] == 50
    files = list(ib.BRONZE.rglob("*.parquet"))
    assert len(files) == 1
    n, d = con.execute(f"select count(*), max(extract_date) from read_parquet('{files[0].as_posix()}')").fetchone()
    assert n == 50 and str(d) == "2026-11-23"
    assert ib.ingest(con, "customers", "2026-11-23", "B2", lake)["status"] == "skipped_exists"
    assert len(list(ib.BRONZE.rglob("*.parquet"))) == 1


def test_contract_break_stops(lake):
    p = lake / "customers.csv"
    rows = list(csv.reader(p.open(encoding="utf-8", newline="")))
    rows[0][0] = "cust_id"
    with p.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)
    with pytest.raises(SystemExit):
        ib.ingest(duckdb.connect(), "customers", "2026-11-23", "B1", lake)
    assert not list(ib.BRONZE.rglob("*.parquet"))


def test_partition_already_in_adls_is_skipped(lake, monkeypatch):
    monkeypatch.setattr(ib, "_in_remote_lake", lambda table, d: True)   # a fresh pod: nothing local, partition in ADLS
    r = ib.ingest(duckdb.connect(), "customers", "2026-11-23", "B9", lake)
    assert r["status"] == "skipped_exists" and not list(ib.BRONZE.rglob("*.parquet"))
