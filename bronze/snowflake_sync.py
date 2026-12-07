"""
Snowflake tables -> a local copy the dashboard reads (Shady 2026-12-07: "هناخد 6 جداول من سنو فليك ... تتعرض على
الداشبورد عندنا", then "اربط الداشبورد تكون بتتحدث من الجولد").

    python bronze\\snowflake_sync.py --setup            # connection details (password typed hidden), pick up to 6 tables
    python bronze\\snowflake_sync.py                    # copy the chosen tables now
    python bronze\\snowflake_sync.py --if-older 1800    # copy only if the local copy is older than 30 min (dashboard)
    python bronze\\snowflake_sync.py --test             # connect and list the tables only

Tables are named in snowflake.env (git-ignored: the repository is public), SF_TABLES=GOLD.FCT_LOANS,... or bare names
from SF_SCHEMA. The copy is a separate DuckDB file, warehouse/snowflake.duckdb, built in a temporary file and swapped in
only when EVERY table loaded and reconciled (rows read = rows written): the dashboard never sees a half-copied mix and
the main warehouse (and its nightly dbt run) is never locked. One copy at a time (lock file). Each table is logged to
lake/_audit/snowflake_sync_log.csv.
"""
import argparse
import csv
import datetime as dt
import getpass
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "snowflake.env"
TARGET = ROOT / "warehouse" / "snowflake.duckdb"
LOG = ROOT / "lake" / "_audit" / "snowflake_sync_log.csv"
LOCK = ROOT / "lake" / "_audit" / ".snowflake_sync.lock"
LOCK_STALE = 30 * 60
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


def split_table(entry: str, cfg: dict) -> tuple:
    """'GOLD.FCT_LOANS' or 'FCT_LOANS' (from SF_SCHEMA) -> (schema, table)."""
    parts = entry.strip().split(".")
    if len(parts) > 2:
        raise ValueError(f"use SCHEMA.TABLE or TABLE: {entry!r}")
    if len(parts) == 2:
        return ident(parts[0]), ident(parts[1])
    return ident(cfg["SF_SCHEMA"]), ident(parts[0])


def chosen_tables(cfg: dict) -> list:
    return [split_table(t, cfg) for t in cfg.get("SF_TABLES", "").split(",") if t.strip()][:MAX_TABLES]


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


def fetch(conn, cfg: dict, schema: str, table: str, max_rows: int):
    """The table as a pandas DataFrame (at most max_rows rows) and the source row count."""
    import pandas as pd
    full = f"{ident(cfg['SF_DATABASE'])}.{schema}.{table}"
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT COUNT(*) FROM {full}")
        total = int(cur.fetchall()[0][0])               # fetch everything: the connector refuses a new query otherwise
        cur.execute(f"SELECT * FROM {full} LIMIT {int(max_rows)}")
        try:
            df = cur.fetch_pandas_all()
        except Exception:                               # no Arrow result format: plain rows
            cols = [d[0] for d in cur.description]
            df = pd.DataFrame(cur.fetchall(), columns=cols)
    finally:
        cur.close()
    df.columns = [str(c).lower() for c in df.columns]
    return df, total


def store(con, df, table: str) -> int:
    """Create <table> (lower case) in the open DuckDB file from df. -> rows written."""
    name = table.lower()
    con.register("_sf_df", df)
    con.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM _sf_df').fetchall()   # finish before the next call
    con.unregister("_sf_df")
    return int(con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchall()[0][0])


def log(row: dict, path: Path = LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["synced_at", "table", "rows_source", "rows_written", "capped", "status", "seconds"])
        if new:
            w.writeheader()
        w.writerow(row)


def age_seconds(target: Path = TARGET) -> float:
    return time.time() - target.stat().st_mtime if target.exists() else float("inf")


class Lock:
    def __init__(self, path: Path = LOCK):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and time.time() - self.path.stat().st_mtime > LOCK_STALE:
            self.path.unlink(missing_ok=True)                                  # left by a crashed copy
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError("a Snowflake copy is already running")
        return self

    def __exit__(self, *exc):
        os.close(self.fd)
        self.path.unlink(missing_ok=True)


def _swap_in(tmp: Path, target: Path, tries: int = 20) -> None:
    """Replace the copy atomically. A dashboard query may hold the old file open for a moment (Windows): retry."""
    for i in range(tries):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            time.sleep(0.5)
    raise RuntimeError(f"could not replace {target.name}: it stayed open (dashboard query?)")


def sync(cfg: dict = None, conn=None, warehouse: Path = TARGET, log_path: Path = LOG, lock_path: Path = LOCK) -> list:
    import duckdb
    cfg = cfg or read_env()
    tables = chosen_tables(cfg)
    if not tables:
        raise SystemExit("no tables chosen: run  python bronze\\snowflake_sync.py --setup")
    max_rows = int(cfg.get("SF_MAX_ROWS") or MAX_ROWS)
    warehouse = Path(warehouse)
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    tmp = warehouse.with_suffix(".tmp.duckdb")
    out = []
    with Lock(lock_path):
        tmp.unlink(missing_ok=True)
        own = conn is None
        conn = conn or connect(cfg)
        con = duckdb.connect(str(tmp))
        try:
            started = dt.datetime.now().isoformat(timespec="seconds")
            for schema, t in tables:
                t0 = time.time()
                row = {"synced_at": dt.datetime.now().isoformat(timespec="seconds"), "table": f"{schema}.{t}"}
                try:
                    df, total = fetch(conn, cfg, schema, t, max_rows)
                    written = store(con, df, t)
                    row.update(rows_source=total, rows_written=written, capped=total > max_rows,
                               status="loaded" if written == min(total, max_rows) else "mismatch")
                except Exception as exc:
                    row.update(rows_source="", rows_written="", capped="", status=f"error: {str(exc)[:120]}")
                row["seconds"] = round(time.time() - t0, 1)
                log(row, log_path)
                out.append(row)
                print(f"{schema}.{t}: {row['status']} ({row.get('rows_written', '')} of {row.get('rows_source', '')} rows, "
                      f"{row['seconds']} s)", flush=True)
            con.execute("CREATE TABLE _meta (synced_at VARCHAR, source VARCHAR, tables VARCHAR)").fetchall()
            con.execute("INSERT INTO _meta VALUES (?, ?, ?)",
                        [started, f"{cfg.get('SF_ACCOUNT', '')}/{cfg.get('SF_DATABASE', '')}",
                         ",".join(f"{s}.{t}" for s, t in tables)]).fetchall()
        finally:
            con.close()
            if own:
                conn.close()
        if all(r["status"] == "loaded" for r in out):
            _swap_in(tmp, warehouse)
        else:
            tmp.unlink(missing_ok=True)
            print("NOT replaced: at least one table failed; the dashboard keeps the previous copy.", flush=True)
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--if-older", type=int, default=0, help="skip if the copy is younger than this many seconds")
    a = ap.parse_args()
    if a.setup:
        setup()
    elif a.test:
        c = read_env()
        cn = connect(c)
        try:
            for n, r in list_tables(cn, c):
                print(n, r)
        finally:
            cn.close()
    elif a.if_older and age_seconds() < a.if_older:
        print(f"copy is {age_seconds() / 60:.0f} min old: nothing to do")
    else:
        try:
            sync()
        except RuntimeError as exc:                                        # another copy running
            print(exc)
