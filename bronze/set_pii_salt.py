"""
Write the PII hashing salt into the warehouse table security.pii_salt (one row), OUTSIDE dbt, so the secret never
appears in dbt's compiled SQL, logs or artifacts (verifier 2026-11-29). dbt's hash_pii macro reads it from that table.

  .venv\\Scripts\\python bronze\\set_pii_salt.py            # salt from env PII_SALT, else from dbt\\local_env.bat
  .venv\\Scripts\\python bronze\\set_pii_salt.py --rotate   # new random salt -> dbt\\local_env.bat + table
                                                           #   (then rebuild staging: every hash changes)
On Synapse the platform team creates the same table from Key Vault:
  CREATE SCHEMA security;  CREATE TABLE security.pii_salt (salt VARCHAR(128) NOT NULL);
  INSERT INTO security.pii_salt VALUES ('<secret from Key Vault>');
  GRANT SELECT ON security.pii_salt TO [<dbt service principal>];   -- nobody else
"""
import argparse
import os
import re
import secrets
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
ENV_BAT = ROOT / "dbt" / "local_env.bat"
WAREHOUSE = ROOT / "warehouse" / "fintech.duckdb"


def read_salt() -> str:
    if os.getenv("PII_SALT"):
        return os.environ["PII_SALT"]
    if ENV_BAT.exists():
        m = re.search(r"^set PII_SALT=(\S+)\s*$", ENV_BAT.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    raise SystemExit("no PII salt: set PII_SALT or create dbt/local_env.bat (use --rotate)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rotate", action="store_true")
    a = ap.parse_args()
    if a.rotate:
        salt = secrets.token_hex(32)
        ENV_BAT.write_text("@echo off\r\nREM local PII salt (git-ignored); written into warehouse table security.pii_salt\r\n"
                           f"set PII_SALT={salt}\r\n", encoding="utf-8", newline="")
    else:
        salt = read_salt()
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)   # a fresh clone has no warehouse folder yet
    con = duckdb.connect(str(WAREHOUSE))
    con.execute("create schema if not exists security")
    con.execute("create or replace table security.pii_salt (salt varchar not null)")
    con.execute("insert into security.pii_salt values (?)", [salt])     # parameter: the value is not in the SQL text
    con.close()
    print("security.pii_salt written" + (" (rotated)" if a.rotate else ""))


if __name__ == "__main__":
    main()
