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
    for k, r in a["roles"].items():           # the operations page = execute (every job) or a list of own jobs
        assert ("operations" in r["pages"]) == bool(r.get("execute") or r.get("jobs")), k


def test_user_flags():
    admin = build_user("t_admin", {"name": "A", "department": "data", "role": "admin"})
    exe = build_user("t_exec", {"name": "E", "department": "executive", "role": "executive"})
    assert admin.execute and admin.can("operations") and set(admin.jobs) == set(ops.JOBS)
    assert not exe.execute and not exe.can("operations") and exe.jobs == ()


TEAM = {"ingestion_engineer": {"ingest", "snowflake", "freshness"}, "analytics_engineer": {"rebuild", "gold", "tests"},
        "qa_engineer": {"dq", "tests", "freshness", "kpi"}, "bi_analyst": {"powerbi", "gold"}}


@pytest.mark.parametrize("role", sorted(TEAM))
def test_team_roles_run_only_their_jobs(role):
    """2026-12-09: four different team roles; each runs its own jobs, none manages users or sees the users page."""
    u = build_user(f"t_{role}", {"name": "T", "department": "data", "role": role})
    assert set(u.jobs) == TEAM[role] and u.can("operations")
    assert not u.execute and not u.admin and not u.can("admin")
    assert all(u.can_run(j) == (j in TEAM[role]) for j in ops.JOBS)


def test_team_roles_differ():
    a = load_access()["roles"]
    shapes = {(tuple(sorted(a[r]["pages"])), tuple(sorted(a[r]["jobs"])), a[r]["pii"]) for r in TEAM}
    assert len(shapes) == len(TEAM)


def test_unknown_job_in_config_stops_the_app(monkeypatch):
    import auth
    import yaml
    a = yaml.safe_load(auth.ACCESS.read_text(encoding="utf-8"))
    a["roles"]["qa_engineer"]["jobs"].append("rm -rf")
    monkeypatch.setattr(auth.yaml, "safe_load", lambda _: a)
    with pytest.raises(ValueError):
        auth.load_access()


def test_jobs_are_fixed_argv_lists():
    for key, (label, steps) in ops.JOBS.items():
        assert label and steps
        for cwd, argv in steps:
            assert isinstance(argv, list) and all(isinstance(x, str) for x in argv)
            assert Path(cwd).exists() and all((Path(cwd) / a).exists() for a in argv[1:2] if a.endswith(".py"))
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
