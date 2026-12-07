"""Read access to the Snowflake Gold copy (warehouse/snowflake.duckdb, written by bronze/snowflake_sync.py).

The copy refreshes itself: when a page using it opens and the copy is older than REFRESH_AFTER, a background copy is
started (one at a time, the dashboard keeps answering from the previous copy until the new one is swapped in). Query
results are cached per copy (the file time is part of the cache key), so a new copy shows at once.
Row-level security as in data.q: {scope} = the customers of the user's segments / governorates (current version)."""
import os
import subprocess
import sys
import time

import duckdb
import pandas as pd
import streamlit as st

from data import ROOT, _lit

SF_FILE = ROOT / "warehouse" / "snowflake.duckdb"
SYNC = ROOT / "bronze" / "snowflake_sync.py"
LOCK = ROOT / "lake" / "_audit" / ".snowflake_sync.lock"
REFRESH_AFTER = 30 * 60          # Abdelrahman's pipeline loads + rebuilds Gold every hour


def available() -> bool:
    return SF_FILE.exists()


def copy_time() -> float:
    return SF_FILE.stat().st_mtime if SF_FILE.exists() else 0.0


def refreshing() -> bool:
    return LOCK.exists()


def ensure_fresh() -> None:
    """Start a background copy if the copy is old and none is running. Never blocks the page."""
    if refreshing() or (available() and time.time() - copy_time() < REFRESH_AFTER):
        return
    if not (ROOT / "snowflake.env").exists():
        return
    if time.time() - st.session_state.get("_sf_refresh_started", 0) < 120:      # don't spawn again on every rerun
        return
    st.session_state["_sf_refresh_started"] = time.time()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([sys.executable, str(SYNC), "--if-older", str(REFRESH_AFTER)], cwd=str(ROOT),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)


@st.cache_data(ttl=3600, show_spinner=False)
def _run(sql: str, params: tuple, version: float) -> pd.DataFrame:
    for attempt in range(5):                       # the copy may be being swapped in this very second
        try:
            con = duckdb.connect(str(SF_FILE), read_only=True)
            break
        except duckdb.IOException:
            time.sleep(0.4)
    else:
        con = duckdb.connect(str(SF_FILE), read_only=True)
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


def scope_sql(user) -> str:
    cond = ["is_current"]
    if "*" not in user.segments:
        cond.append(f"upper(segment) in ({_lit([s.upper() for s in user.segments])})")
    if "*" not in user.cities:
        cond.append(f"lower(city) in ({_lit([c.lower() for c in user.cities])})")
    return f"(select customer_id from dim_customers where {' and '.join(cond)})"


def sq(user, sql: str, params: tuple = ()) -> pd.DataFrame:
    return _run(sql.replace("{scope}", scope_sql(user)), tuple(params), copy_time())


def raw(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Unscoped (table list, row counts, table explorer of the Snowflake page)."""
    return _run(sql, tuple(params), copy_time())


def meta() -> dict:
    try:
        m = raw("select * from _meta")
        return m.iloc[0].to_dict() if len(m) else {}
    except Exception:
        return {}
