"""Snowflake -> warehouse copy (bronze/snowflake_sync.py) with a fake Snowflake connection: no account needed."""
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
    def __init__(self):
        self.result, self.description = None, None

    def execute(self, sql):
        assert ";" not in sql
        name = sql.split(".")[-1].split()[0]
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


class FakeConn:
    def cursor(self):
        return FakeCursor()

    def close(self):
        pass


CFG = {"SF_DATABASE": "SALES_DB", "SF_SCHEMA": "PUBLIC", "SF_TABLES": "ORDERS,BRANCHES"}


def test_copies_the_chosen_tables_and_logs_them(tmp_path):
    wh, log = tmp_path / "w.duckdb", tmp_path / "log.csv"
    out = sf.sync(CFG, conn=FakeConn(), warehouse=wh, log_path=log)
    assert [r["status"] for r in out] == ["loaded", "loaded"]
    con = duckdb.connect(str(wh), read_only=True)
    assert con.execute("select count(*) from snowflake.orders").fetchone()[0] == 3
    assert con.execute("select sum(AMOUNT) from snowflake.orders").fetchone()[0] == pytest.approx(37.75)
    assert "_synced_at" in [r[0] for r in con.execute("describe snowflake.branches").fetchall()]
    lg = pd.read_csv(log)
    assert list(lg["rows_source"]) == list(lg["rows_written"]) == [3, 2]


def test_row_cap_is_recorded(tmp_path):
    out = sf.sync(dict(CFG, SF_TABLES="ORDERS", SF_MAX_ROWS="2"), conn=FakeConn(), warehouse=tmp_path / "w.duckdb",
                  log_path=tmp_path / "log.csv")
    assert out[0]["rows_written"] == 2 and out[0]["capped"] is True and out[0]["status"] == "loaded"


def test_at_most_six_tables_and_plain_names_only(tmp_path):
    many = ",".join(f"T{i}" for i in range(9))
    assert len([t for t in many.split(",")][:sf.MAX_TABLES]) == 6
    with pytest.raises(ValueError):
        sf.ident("ORDERS; DROP TABLE X")
    with pytest.raises(ValueError):
        sf.ident('a"b')


def test_credentials_file_is_git_ignored():
    root = Path(__file__).resolve().parents[1]
    assert "snowflake.env" in (root / ".gitignore").read_text(encoding="utf-8")
