"""
Snowflake tables -> the warehouse, so the dashboard shows them next to our own data (Shady 2026-12-07:
"هناخد 6 جداول من سنو فليك ... تتعرض على الداشبورد عندنا").

    python bronze\\snowflake_sync.py --setup     # connection details (password typed hidden), lists the tables, you pick up to 6
    python bronze\\snowflake_sync.py             # copies the chosen tables into warehouse/fintech.duckdb, schema "snowflake"
    python bronze\\snowflake_sync.py --test      # connects and lists the tables only

The connection lives in snowflake.env at the project root (git-ignored: the repository is public). Each run is
logged to lake/_audit/snowflake_sync_log.csv (rows read = rows written, like the Bronze load log). A copy, not a
live link: the dashboard reads the local warehouse, so a slow or stopped Snowflake warehouse never blocks it.
"""
import csv
import datetime as dt
import getpass
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "snowflake.env"
WAREHOUSE = ROOT / "warehouse" / "fintech.duckdb"
LOG = ROOT / "lake" / "_audit" / "snowflake_sync_log.csv"
SCHEMA = "snowflake"
MAX_TABLES = 6
MAX_ROWS = 2_000_000          # per table: protects the laptop; raise in snowflake.env (SF_MAX_ROWS) if needed
FIELDS = ("SF_ACCOUNT", "SF_USER", "SF_PASSWORD", "SF_ROLE", "SF_WAREHOUSE", "SF_DATABASE", "SF_SCHEMA", "SF_TABLES")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,254}$")


def read_env(path: Path = ENV) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def write_env(values: dict, path: Path = ENV) -> None:
    lines = ["# Snowflake source for the dashboard (git-ignored). Edit with: python bronze\\snowflake_sync.py --setup"]
    lines += [f"{k}={values[k]}" for k in FIELDS if values.get(k)]
    if values.get("SF_MAX_ROWS"):
        lines.append(f"SF_MAX_ROWS={values['SF_MAX_ROWS']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ident(name: str) -> str:
    """A Snowflake identifier we put in SQL: plain names only (no quotes, spaces or SQL)."""
    if not _IDENT.match(name or ""):
        raise ValueError(f"not a plain Snowflake name: {name!r}")
    return name


def connect(cfg: dict):
    import snowflake.connector
    return snowflake.connector.connect(
        account=cfg["SF_ACCOUNT"], user=cfg["SF_USER"], password=cfg["SF_PASSWORD"],
        role=cfg.get("SF_ROLE") or None, warehouse=cfg.get("SF_WAREHOUSE") or None,
        database=cfg.get("SF_DATABASE") or None, schema=cfg.get("SF_SCHEMA") or None,
        login_timeout=30, network_timeout=120, client_session_keep_alive=False)


def list_tables(conn, cfg: dict) -> list:
    """[(name, rows)] of the tables in the configured database.schema."""
    cur = conn.cursor()
    cur.execute(f"SHOW TABLES IN SCHEMA {ident(cfg['SF_DATABASE'])}.{ident(cfg['SF_SCHEMA'])}")
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    return [(r["name"], r.get("rows")) for r in rows]


def fetch(conn, cfg: dict, table: str, max_rows: int):
    """The table as a pandas DataFrame (at most max_rows rows) and the source row count."""
    import pandas as pd
    full = f"{ident(cfg['SF_DATABASE'])}.{ident(cfg['SF_SCHEMA'])}.{ident(table)}"
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {full}")
    total = int(cur.fetchone()[0])
    cur.execute(f"SELECT * FROM {full} LIMIT {int(max_rows)}")
    try:
        df = cur.fetch_pandas_all()
    except Exception:                                   # no Arrow result format: plain rows
        cols = [d[0] for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    return df, total


def store(df, table: str, warehouse: Path = WAREHOUSE) -> int:
    """Replace snowflake.<table> in the warehouse with df (+ _synced_at). -> rows written."""
    import duckdb
    name = table.lower()
    con = duckdb.connect(str(warehouse))
    try:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        con.register("_sf_df", df)
        con.execute(f'CREATE OR REPLACE TABLE {SCHEMA}."{name}" AS SELECT *, now() AS _synced_at FROM _sf_df')
        con.unregister("_sf_df")
        return int(con.execute(f'SELECT COUNT(*) FROM {SCHEMA}."{name}"').fetchone()[0])
    finally:
        con.close()


def log(row: dict, path: Path = LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["synced_at", "table", "rows_source", "rows_written", "capped", "status", "seconds"])
        if new:
            w.writeheader()
        w.writerow(row)


def sync(cfg: dict = None, conn=None, warehouse: Path = WAREHOUSE, log_path: Path = LOG) -> list:
    cfg = cfg or read_env()
    tables = [t.strip() for t in cfg.get("SF_TABLES", "").split(",") if t.strip()][:MAX_TABLES]
    if not tables:
        raise SystemExit("no tables chosen: run  python bronze\\snowflake_sync.py --setup")
    max_rows = int(cfg.get("SF_MAX_ROWS") or MAX_ROWS)
    own = conn is None
    conn = conn or connect(cfg)
    out = []
    try:
        for t in tables:
            t0 = time.time()
            row = {"synced_at": dt.datetime.now().isoformat(timespec="seconds"), "table": t}
            try:
                df, total = fetch(conn, cfg, t, max_rows)
                written = store(df, t, warehouse)
                row.update(rows_source=total, rows_written=written, capped=total > max_rows,
                           status="loaded" if written == min(total, max_rows) else "mismatch")
            except Exception as exc:
                row.update(rows_source="", rows_written="", capped="", status=f"error: {str(exc)[:120]}")
            row["seconds"] = round(time.time() - t0, 1)
            log(row, log_path)
            out.append(row)
            print(f"{t}: {row['status']} ({row.get('rows_written', '')} of {row.get('rows_source', '')} rows, {row['seconds']} s)")
    finally:
        if own:
            conn.close()
    return out


def setup():
    cfg = read_env()
    print("Snowflake connection for the dashboard (Enter keeps the value in brackets).")
    for k, label in (("SF_ACCOUNT", "Account identifier (e.g. orgname-account or xy12345.eu-central-1)"),
                     ("SF_USER", "User"), ("SF_ROLE", "Role (optional)"), ("SF_WAREHOUSE", "Warehouse"),
                     ("SF_DATABASE", "Database"), ("SF_SCHEMA", "Schema")):
        v = input(f"{label} [{cfg.get(k, '')}]: ").strip()
        if v:
            cfg[k] = v
    pw = getpass.getpass("Password (hidden; Enter keeps the saved one): ")
    if pw:
        cfg["SF_PASSWORD"] = pw
    conn = connect(cfg)
    try:
        tables = list_tables(conn, cfg)
    finally:
        conn.close()
    print(f"\n{len(tables)} tables in {cfg['SF_DATABASE']}.{cfg['SF_SCHEMA']}:")
    for i, (n, r) in enumerate(tables, 1):
        print(f"  {i:>2}. {n}  ({r:,} rows)" if isinstance(r, int) else f"  {i:>2}. {n}")
    pick = input(f"\nNumbers or names of up to {MAX_TABLES} tables, comma separated [all, if {MAX_TABLES} or fewer]: ").strip()
    names = [n for n, _ in tables]
    if not pick:
        chosen = names[:MAX_TABLES]
    else:
        chosen = [names[int(p) - 1] if p.strip().isdigit() else ident(p.strip()) for p in pick.split(",") if p.strip()]
    cfg["SF_TABLES"] = ",".join(chosen[:MAX_TABLES])
    write_env(cfg)
    print(f"Saved {ENV.name}: {cfg['SF_TABLES']}\nNow copy them:  python bronze\\snowflake_sync.py")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--setup" in sys.argv:
        setup()
    elif "--test" in sys.argv:
        c = read_env()
        conn = connect(c)
        try:
            for n, r in list_tables(conn, c):
                print(n, r)
        finally:
            conn.close()
    else:
        sync()
