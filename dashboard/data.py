"""Read-only data access for the dashboard. Every customer-level query goes through the user's scope (row-level
security on the server: segments / cities from the role), so a page can never show rows outside the role."""
import re
import time
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "warehouse" / "fintech.duckdb"




def warehouse_version() -> float:
    """Part of every cache key: a new warehouse (Snowflake autosync swaps one in) shows at once, not after a timer."""
    try:
        return WAREHOUSE.stat().st_mtime
    except OSError:
        return 0.0


def _lit(values) -> str:
    return ", ".join("'" + str(v).replace("'", "''") + "'" for v in values)


def scope_sql(user) -> str:
    """Subquery of the customer_ids this user may see (current segment / city of the customer)."""
    cond = []
    if "*" not in user.segments:
        cond.append(f"segment in ({_lit(user.segments)})")
    if "*" not in user.cities:
        cond.append(f"city in ({_lit(user.cities)})")
    where = " and ".join(cond) or "1 = 1"
    return f"(select customer_id from silver.stg_customers where {where})"


@st.cache_data(ttl=3600, show_spinner=False)
def _run(sql: str, params: tuple, version: float = 0.0) -> pd.DataFrame:
    # a short-lived read-only connection per query: a long-lived one would lock the DuckDB file against the nightly
    # dbt run (single writer). Results are cached 10 min, so this costs little. (On Synapse this is a pooled login.)
    for attempt in range(6):                       # the Snowflake autosync may be swapping a new warehouse in right now
        try:
            con = duckdb.connect(str(WAREHOUSE), read_only=True)
            break
        except (duckdb.IOException, duckdb.Error):
            if attempt == 5:
                raise
            time.sleep(0.5)
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


CUSTOMER_DATA = re.compile(r"(bronze\.\w+|silver\.(stg_\w+|customer_history_snapshot|dim_customer_history|dim_limit_history|fct_\w+))", re.I)
# every customer-level object incl. stg_limits, the snapshot (has names) and the *__rejected quarantine tables (verifier)


def q(user, sql: str, params: tuple = (), unscoped: bool = False) -> pd.DataFrame:
    """Run SQL with {scope} replaced by the user's customer scope.
    Enforced (audit 2026-11-29 #11): SQL that touches customer-level data MUST contain {scope}, otherwise it is refused.
    unscoped=True is only for pipeline metadata (row counts, load times) and only for roles with the data-quality page."""
    if re.search(r"security\.", sql, re.I):          # the PII salt table is never readable from the dashboard
        raise PermissionError("security schema refused")
    if CUSTOMER_DATA.search(sql) and "{scope}" not in sql:
        if not (unscoped and (user.can("data_quality") or user.admin)):
            raise PermissionError("customer-level query without {scope} refused")
    return _run(sql.replace("{scope}", scope_sql(user)), tuple(params), warehouse_version())


def mask_name(name: str) -> str:
    return " ".join(p[0] + "***" for p in str(name).split()) if name else name


QUASI_IDENTIFIERS = ("birth_date", "monthly_income_egp", "employment_type")   # with name + city they identify a person


def apply_pii(user, df: pd.DataFrame, cols=("full_name",)) -> pd.DataFrame:
    """full: as is · masked: names masked AND quasi-identifiers removed (audit #11) · none: names and quasi-identifiers removed."""
    df = df.copy()
    for c in cols:
        if c in df:
            if user.pii == "masked":
                df[c] = df[c].map(mask_name)
            elif user.pii == "none":
                df = df.drop(columns=c)
    if user.pii != "full":
        df = df.drop(columns=[c for c in QUASI_IDENTIFIERS if c in df])
    return df


def safe_customer_id(text: str) -> str | None:
    t = text.strip().upper()
    return t if re.fullmatch(r"CUST\d{7}", t) else None
