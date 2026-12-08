"""
Keep the dashboard equal to Snowflake, automatically (Shady 2026-12-08: "التحديث تلقائي من سنو فليك ومطابق ليه ...
5 دقائق ل 10 دقائق حد أقصى").

Runs every 5 minutes (Windows Task Scheduler, see --install). Each run:
  1. asks Snowflake whether anything changed: SHOW TABLES (metadata only, no warehouse is started, so polling is free)
     -> a signature of every BRONZE / SILVER / GOLD table (created_on, rows, bytes); same as last time -> stop.
  2. changed -> extract FINTECH_DB.BRONZE into our contract (snowflake_extract), ingest it into the lake
     (re-delivery of the as-of day, --supersede), rebuild Silver/Gold with dbt in a COPY of the warehouse and swap the
     copy in only when dbt passed (the dashboard keeps reading the previous warehouse meanwhile, never a half-built one),
     refresh the Snowflake Gold copy (portfolio report) and the Power BI Parquet files.
  3. writes the signature (only after success: a failed run is retried 5 minutes later) and a line in
     lake/_audit/snowflake_autosync_log.csv.
A change in Snowflake is on the dashboard within one poll + one build: <= 5 + ~3 minutes.

    python bronze\\snowflake_autosync.py              # one run (what the scheduler calls)
    python bronze\\snowflake_autosync.py --force      # rebuild even if nothing changed
    python bronze\\snowflake_autosync.py --install    # register the 5-minute task for this Windows user
    python bronze\\snowflake_autosync.py --uninstall
"""
import argparse
import csv
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bronze"))
import snowflake_sync as sf  # noqa: E402
from snowflake_extract import SNOWFLAKE_TABLES  # noqa: E402

WAREHOUSE = ROOT / "warehouse" / "fintech.duckdb"
NEXT = ROOT / "warehouse" / "fintech.next.duckdb"
AUDIT = ROOT / "lake" / "_audit"
SIGNATURE = AUDIT / "snowflake_signature.json"
LOG = AUDIT / "snowflake_autosync_log.csv"
LOCK = AUDIT / ".snowflake_autosync.lock"
SUPERSEDED = ROOT / "lake" / "_superseded"
KEEP_SUPERSEDED = 24                 # re-deliveries kept per table (one per Snowflake change); older ones are removed
TASK = "FinTech360 Snowflake sync"
PY = Path(sys.executable)
PYW = PY.with_name("pythonw.exe") if PY.with_name("pythonw.exe").exists() else PY


def signature(conn, cfg) -> dict:
    """{SCHEMA.TABLE: 'created_on|rows|bytes'} for the database — SHOW runs in the cloud services layer (no warehouse)."""
    cur = conn.cursor()
    try:
        cur.execute(f"SHOW TABLES IN DATABASE {sf.ident(cfg['SF_DATABASE'])}")
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
    finally:
        cur.close()
    return {f"{r['schema_name']}.{r['name']}": f"{r['created_on']}|{r['rows']}|{r['bytes']}" for r in rows
            if r["schema_name"] in ("BRONZE", "SILVER", "GOLD") and "BACKUP" not in r["name"]}


def log(**row):
    AUDIT.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["time", "result", "seconds", "detail"])
        if new:
            w.writeheader()
        w.writerow(row)


def run(cmd, cwd, env=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError(f"{Path(cmd[1]).name if len(cmd) > 1 else cmd[0]} failed: "
                           f"{(r.stdout + r.stderr).strip().splitlines()[-3:]}")
    return r.stdout


def swap_in(src: Path, dst: Path, tries: int = 40):
    for _ in range(tries):                      # a dashboard query may hold the file for a moment (Windows)
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(0.5)
    raise RuntimeError("warehouse stayed open; kept the previous one")


def prune_superseded():
    for table in SUPERSEDED.glob("*"):
        parts = sorted(table.glob("extract_date=*/*"), key=lambda p: p.stat().st_mtime)
        for old in parts[:-KEEP_SUPERSEDED]:
            old.unlink(missing_ok=True)


def rebuild(cfg) -> str:
    import snowflake_extract as sx
    folder, as_of, counts = sx.extract(cfg)
    env = dict(os.environ, FINTECH_WAREHOUSE=str(NEXT))
    shutil.copyfile(WAREHOUSE, NEXT)            # build in a copy: the dashboard keeps the current one until the swap
    try:
        run([str(PY), "bronze/ingest_bronze.py", "--extract-date", str(as_of), "--source-dir", str(folder),
             "--supersede", "--tables", *SNOWFLAKE_TABLES], ROOT, env)
        run([str(PY.with_name("dbt.exe")), "build", "--profiles-dir", "."], ROOT / "dbt", env)
        swap_in(NEXT, WAREHOUSE)
    finally:
        NEXT.unlink(missing_ok=True)
    sf.sync(cfg)                                 # Gold copy for the portfolio report
    run([str(PY), "powerbi/export_gold.py"], ROOT)
    prune_superseded()
    return f"as of {as_of}: {counts['customers']} customers, {counts['loans']} loans, {counts['collections']} collections"


def main(force=False):
    t0 = time.time()
    now = dt.datetime.now().isoformat(timespec="seconds")
    cfg = sf.read_env()
    try:
        with sf.Lock(LOCK):
            conn = sf.connect(cfg)
            try:
                sig = signature(conn, cfg)
            finally:
                conn.close()
            (AUDIT / "snowflake_last_check.txt").write_text(now, encoding="utf-8")       # heartbeat for the dashboard
            old = json.loads(SIGNATURE.read_text(encoding="utf-8")) if SIGNATURE.exists() else {}
            if sig == old and not force and WAREHOUSE.exists():
                return                                         # nothing changed: no log line every 5 minutes
            changed = sorted(k for k in set(sig) | set(old) if sig.get(k) != old.get(k))
            detail = rebuild(cfg)
            SIGNATURE.write_text(json.dumps(sig, indent=1), encoding="utf-8")
            log(time=now, result="updated", seconds=round(time.time() - t0),
                detail=f"{detail}; changed: {', '.join(changed)[:300]}")
            print("updated:", detail)
    except RuntimeError as exc:
        if "already running" in str(exc):
            return
        log(time=now, result="failed", seconds=round(time.time() - t0), detail=str(exc)[:500])
        print("failed:", exc)
    except Exception as exc:                                    # network down, Snowflake suspended, ...
        log(time=now, result="failed", seconds=round(time.time() - t0), detail=f"{type(exc).__name__}: {str(exc)[:400]}")
        print("failed:", exc)


def install():
    cmd = f'"{PYW}" "{Path(__file__).resolve()}"'
    subprocess.run(["schtasks", "/Create", "/F", "/TN", TASK, "/SC", "MINUTE", "/MO", "5", "/TR", cmd], check=True)
    print(f"registered '{TASK}': every 5 minutes -> {cmd}")


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    a = ap.parse_args()
    if a.install:
        install()
    elif a.uninstall:
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK], check=True)
    else:
        main(a.force)
