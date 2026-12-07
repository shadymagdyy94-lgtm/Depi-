"""Snowflake -> local copy (bronze/snowflake_sync.py) with a fake Snowflake connection: no account needed."""
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bronze"))
import snowflake_sync as sf  # noqa: E402

DATA = {
    "ORDERS": pd.DataFrame({"ORDER_ID": [1, 2, 3], "CUSTOMER_NAME": ["A", "B", "C"], "AMOUNT": [10.5, 20.0, 7.25],
                            "ORDER_DATE": pd.to_datetime(["2026-01-05", "2026-02-10", "2026-02-11"])}),
    "BRANCHES": pd.DataFrame({"BRANCH": ["Cairo", "Giza"], "REGION": ["North", "North"]}),
}


class FakeCursor:
    def __init__(self, seen):
        self.result, self.description, self.seen = None, None, seen

    def execute(self, sql):
        assert ";" not in sql
        self.seen.append(sql)
        name = sql.split(".")[-1].split()[0]
        if name not in DATA:
            raise RuntimeError(f"Object '{name}' does not exist")
        if sql.startswith("SHOW TABLES"):
            self.description = [("created_on",), ("name",), ("rows",)]
            self.result = [(None, n, len(df)) for n, df in DATA.items()]
        elif sql.startswith("SELECT COUNT(*)"):
            self.result = [(len(DATA[name]),)]
        else:
            limit = int(sql.rsplit("LIMIT", 1)[1])
            self.result = DATA[name].head(limit)
            self.description = [(c,) for c in self.result.columns]

    def fetchone(self):
        return self.result[0]

    def fetchall(self):
        return self.result

    def fetch_pandas_all(self):
        return self.result

    def close(self):
        pass


class FakeConn:
    def __init__(self):
        self.seen = []

    def cursor(self):
        return FakeCursor(self.seen)

    def close(self):
        pass


CFG = {"SF_DATABASE": "SALES_DB", "SF_SCHEMA": "PUBLIC", "SF_TABLES": "ORDERS,GOLD.BRANCHES"}


def run(tmp_path, cfg=CFG, conn=None):
    return sf.sync(cfg, conn=conn or FakeConn(), warehouse=tmp_path / "sf.duckdb", log_path=tmp_path / "log.csv",
                   lock_path=tmp_path / ".lock")


def test_copies_the_chosen_tables_and_logs_them(tmp_path):
    conn = FakeConn()
    out = run(tmp_path, conn=conn)
    assert [r["status"] for r in out] == ["loaded", "loaded"]
    assert any("SALES_DB.GOLD.BRANCHES" in s for s in conn.seen)            # qualified name -> its own schema
    assert any("SALES_DB.PUBLIC.ORDERS" in s for s in conn.seen)            # bare name -> SF_SCHEMA
    con = duckdb.connect(str(tmp_path / "sf.duckdb"), read_only=True)
    assert con.execute("select count(*) from orders").fetchone()[0] == 3
    assert con.execute("select sum(amount) from orders").fetchone()[0] == pytest.approx(37.75)   # columns lower case
    assert con.execute("select tables from _meta").fetchone()[0] == "PUBLIC.ORDERS,GOLD.BRANCHES"
    con.close()
    lg = pd.read_csv(tmp_path / "log.csv")
    assert list(lg["rows_source"]) == list(lg["rows_written"]) == [3, 2]


def test_failed_table_keeps_the_previous_copy(tmp_path):
    run(tmp_path)
    before = (tmp_path / "sf.duckdb").stat().st_mtime
    out = run(tmp_path, dict(CFG, SF_TABLES="ORDERS,MISSING"))
    assert out[1]["status"].startswith("error")
    assert (tmp_path / "sf.duckdb").stat().st_mtime == before                # not swapped
    assert not (tmp_path / "sf.tmp.duckdb").exists()
    con = duckdb.connect(str(tmp_path / "sf.duckdb"), read_only=True)
    assert con.execute("select count(*) from branches").fetchone()[0] == 2  # old copy intact
    con.close()


def test_one_copy_at_a_time(tmp_path):
    with sf.Lock(tmp_path / ".lock"):
        with pytest.raises(RuntimeError):
            run(tmp_path)
    run(tmp_path)                                                            # lock released


def test_row_cap_is_recorded(tmp_path):
    out = run(tmp_path, dict(CFG, SF_TABLES="ORDERS", SF_MAX_ROWS="2"))
    assert out[0]["rows_written"] == 2 and out[0]["capped"] is True and out[0]["status"] == "loaded"


def test_at_most_six_tables_and_plain_names_only():
    cfg = dict(CFG, SF_TABLES=",".join(f"T{i}" for i in range(9)))
    assert len(sf.chosen_tables(cfg)) == 6
    with pytest.raises(ValueError):
        sf.ident("ORDERS; DROP TABLE X")
    with pytest.raises(ValueError):
        sf.split_table('GOLD.a"b', CFG)
    with pytest.raises(ValueError):
        sf.split_table("A.B.C.D", CFG)


def test_credentials_file_is_git_ignored():
    root = Path(__file__).resolve().parents[1]
    assert "snowflake.env" in (root / ".gitignore").read_text(encoding="utf-8")
