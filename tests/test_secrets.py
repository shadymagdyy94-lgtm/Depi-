"""
The PII salt must never leave its two places (dbt/local_env.bat locally / Key Vault on Azure, and the table
security.pii_salt): not in dbt's compiled SQL, run SQL, manifest or logs, and not readable from the dashboard.

  .venv\Scripts\python -m pytest tests\test_secrets.py -q
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def salt():
    p = ROOT / "dbt" / "local_env.bat"
    if not p.exists():
        pytest.skip("no local salt file")
    return re.search(r"^set PII_SALT=(\S+)", p.read_text(encoding="utf-8"), re.M).group(1)


def test_salt_not_in_dbt_artifacts_or_logs():
    s = salt().encode()
    hits = [str(f) for d in ("target", "logs") for f in (ROOT / "dbt" / d).rglob("*") if f.is_file() and s in f.read_bytes()]
    assert not hits, hits


def test_salt_not_in_dbt_sources():
    s = salt()
    hits = [str(f) for f in (ROOT / "dbt").rglob("*") if f.is_file() and f.suffix in (".sql", ".yml", ".yaml")
            and "dbt_packages" not in f.parts and s in f.read_text(encoding="utf-8", errors="ignore")]
    assert not hits, hits


def test_dashboard_cannot_read_security_schema():
    sys.path.insert(0, str(ROOT / "dashboard"))
    from auth import build_user
    from data import q
    admin = build_user("t_admin", {"name": "t", "department": "data", "role": "admin"})
    with pytest.raises(PermissionError):
        q(admin, "select salt from security.pii_salt", unscoped=True)
