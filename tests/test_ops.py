"""
Read + execute (2026-11-30): only roles with execute: true get the operations page and the user editor; jobs are fixed
command lists; one job at a time; every action is audited.

  .venv\\Scripts\\python -m pytest tests\\test_ops.py -q
"""
import json
import sys
import time
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "dashboard"
sys.path.insert(0, str(DASH))
import ops  # noqa: E402
from auth import build_user, load_access  # noqa: E402


def test_only_admin_role_executes():
    a = load_access()
    executors = [k for k, r in a["roles"].items() if r.get("execute")]
    assert executors == ["admin"]
    for k, r in a["roles"].items():
        assert ("operations" in r["pages"]) == bool(r.get("execute")), k


def test_user_flags():
    admin = build_user("t_admin", {"name": "A", "department": "data", "role": "admin"})
    exe = build_user("t_exec", {"name": "E", "department": "executive", "role": "executive"})
    assert admin.execute and admin.can("operations")
    assert not exe.execute and not exe.can("operations")


def test_jobs_are_fixed_argv_lists():
    for key, (label, steps) in ops.JOBS.items():
        assert label and steps
        for cwd, argv in steps:
            assert isinstance(argv, list) and all(isinstance(x, str) for x in argv)
            assert Path(argv[0]).name.lower() in ("python.exe", "dbt.exe"), argv[0]


def test_unknown_job_refused():
    with pytest.raises(ValueError):
        ops.run_job("rm -rf", "t")


def test_lock_blocks_second_job(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "LOCK", tmp_path / "ops.lock")
    monkeypatch.setattr(ops, "AUDIT", tmp_path / "audit.jsonl")
    monkeypatch.setattr(ops, "LOGS", tmp_path / "logs")
    ops.LOCK.write_text(json.dumps({"job": "gold", "user": "x", "started": time.time()}))
    with pytest.raises(RuntimeError):
        ops.run_job("tests", "t")
    ops.LOCK.write_text(json.dumps({"job": "gold", "user": "x", "started": time.time() - 4 * 3600}))   # stale
    assert ops.running() is None and not ops.LOCK.exists()


def test_audit_written(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "AUDIT", tmp_path / "audit.jsonl")
    ops.audit("shady", "user:add", "x1")
    rows = ops.read_audit()
    assert rows[0]["user"] == "shady" and rows[0]["action"] == "user:add" and rows[0]["result"] == "ok"
