"""Actions for roles with execute: true (read + execute, 2026-11-30): run pipeline jobs and manage users.
Since 2026-12-09 a role can also list the jobs it may run (access.yaml "jobs"); users stay admin-only.

* Jobs are FIXED command lists (no free text from the page reaches a shell): ingest the day's extract into Bronze,
  rebuild Silver + Gold with tests, refresh Gold only, run the tests. One job at a time (lock file), output streamed to
  the page and kept in config/ops_logs/.
* Every action (job or user change) is appended to config/admin_audit.jsonl: who, what, when, result.
"""
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(__file__).resolve().parent / "config"
AUDIT = CONFIG / "admin_audit.jsonl"
LOGS = CONFIG / "ops_logs"
LOCK = CONFIG / "ops.lock"
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
DBT = str(ROOT / ".venv" / "Scripts" / "dbt.exe")
DBT_DIR = str(ROOT / "dbt")
P = ["--profiles-dir", "."]

# key -> (English label, steps); each step = (cwd, argv)
JOBS = {
    "ingest": ("Take the data from Snowflake into Bronze, then rebuild Silver and Gold", [
        (str(ROOT), [PY, "bronze/snowflake_extract.py", "--run"]),      # Snowflake = the source system (2026-12-08)
        (DBT_DIR, [DBT, "test", "--select", "marts", "tag:gold", *P]),
    ]),
    "rebuild": ("Rebuild Silver and Gold with all tests", [
        (DBT_DIR, [DBT, "build", *P]),
        (DBT_DIR, [DBT, "test", "--select", "marts", "tag:gold", *P]),
    ]),
    "gold": ("Refresh the Gold marts only", [
        (DBT_DIR, [DBT, "run", "--select", "marts", *P]),
        (DBT_DIR, [DBT, "test", "--select", "marts", "tag:gold", *P]),
    ]),
    "tests": ("Run all data tests (no rebuild)", [
        (DBT_DIR, [DBT, "test", *P]),
    ]),
    "snowflake": ("Copy the Snowflake Gold tables for the portfolio report", [
        (str(ROOT), [PY, "bronze/snowflake_sync.py"]),
    ]),
    # 2026-12-09: one job per team role (access.yaml "jobs"), so each role runs only its own checks
    "freshness": ("Check the source freshness SLA (24 h)", [
        (DBT_DIR, [DBT, "source", "freshness", *P]),
    ]),
    "dq": ("Data-quality checks: Bronze contract tests, all dbt tests and the KPI report", [
        (str(ROOT), [PY, "-m", "pytest", "tests/test_bronze.py", "-q", "-p", "no:cacheprovider"]),
        (DBT_DIR, [DBT, "test", *P]),
        (str(ROOT), [PY, "tests/kpi_report.py"]),
    ]),
    "kpi": ("Measure the four project KPIs (docs/test_and_dq_report.json)", [
        (str(ROOT), [PY, "tests/kpi_report.py"]),
    ]),
    "powerbi": ("Export the tested Gold tables for Power BI (then press Refresh in Power BI)", [
        (str(ROOT), [PY, "powerbi/export_gold.py"]),
    ]),
}
LOCK_STALE = 3 * 3600          # a lock older than 3 h is a crashed run


def audit(username: str, action: str, detail: str = "", result: str = "ok") -> None:
    CONFIG.mkdir(exist_ok=True)
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "user": username, "action": action,
           "detail": detail, "result": result}
    with AUDIT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_audit(limit: int = 200) -> list[dict]:
    if not AUDIT.exists():
        return []
    lines = AUDIT.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(x) for x in reversed(lines) if x.strip()]


def running() -> dict | None:
    """The job holding the lock, or None. A stale lock (crash) is removed."""
    try:
        info = json.loads(LOCK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if time.time() - info.get("started", 0) > LOCK_STALE:
        LOCK.unlink(missing_ok=True)
        return None
    return info


def run_job(key: str, username: str, on_line=None) -> tuple[bool, Path]:
    """Run a fixed job step by step; stop at the first failing step. Returns (success, log file)."""
    if key not in JOBS:
        raise ValueError(f"unknown job {key!r}")
    LOGS.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)     # atomic: two clicks never run two jobs
    except FileExistsError:
        if running() is not None:
            raise RuntimeError("busy")
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"job": key, "user": username, "started": time.time()}, f)
    log = LOGS / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{key}.log"
    ok = True
    env = dict(os.environ, PYTHONIOENCODING="utf-8", NO_COLOR="1", DBT_USE_COLORS="false")
    try:
        with log.open("w", encoding="utf-8") as out:
            for cwd, argv in JOBS[key][1]:
                head = f"$ {' '.join(Path(a).name if i == 0 else a for i, a in enumerate(argv))}"
                out.write(head + "\n")
                if on_line:
                    on_line(head)
                p = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace", env=env,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                for line in p.stdout:
                    out.write(line)
                    if on_line:
                        on_line(line.rstrip())
                if p.wait() != 0:
                    ok = False
                    out.write(f"-- step failed (exit {p.returncode})\n")
                    break
    finally:
        LOCK.unlink(missing_ok=True)
        audit(username, f"job:{key}", log.name, "ok" if ok else "failed")
    return ok, log
