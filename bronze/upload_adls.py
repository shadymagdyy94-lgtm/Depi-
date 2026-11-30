"""
Phase 3/4 — copy lake/bronze to Azure Data Lake Storage Gen2 (container "bronze"), same folder layout.

Needs (in .env at the project root, never committed):
  AZURE_STORAGE_ACCOUNT=<account name>
  AZURE_STORAGE_KEY=<account key>              (or AZURE_STORAGE_CONNECTION_STRING=...)
The container is created when missing. Files already in the lake with the same size are skipped (Bronze is
immutable: a file is never overwritten — a different size for the same path stops the run).

  .venv\\Scripts\\python bronze\\upload_adls.py            # upload
  .venv\\Scripts\\python bronze\\upload_adls.py --dry-run  # list what would be uploaded
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "lake" / "bronze"
CONTAINER = "bronze"


def client():
    from azure.storage.filedatalake import DataLakeServiceClient
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    conn = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    if conn:
        return DataLakeServiceClient.from_connection_string(conn)
    account, key = os.getenv("AZURE_STORAGE_ACCOUNT"), os.getenv("AZURE_STORAGE_KEY")
    if not (account and key):
        sys.exit("No Azure credentials: set AZURE_STORAGE_ACCOUNT + AZURE_STORAGE_KEY (or a connection string) in .env")
    return DataLakeServiceClient(f"https://{account}.dfs.core.windows.net", credential=key)


def configured() -> bool:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return bool(os.getenv("AZURE_STORAGE_CONNECTION_STRING") or (os.getenv("AZURE_STORAGE_ACCOUNT") and os.getenv("AZURE_STORAGE_KEY")))


def partition_in_lake(table: str, extract_date: str) -> bool:
    """True when ADLS already holds a Parquet file for this table + day (used by ingest_bronze before writing, so a
    retried / fresh Airflow pod never adds a second batch file to an existing partition — verifier 2026-11-29)."""
    fs = client().get_file_system_client(CONTAINER)
    if not fs.exists():
        return False
    path = f"{table}/extract_date={extract_date}"
    if not fs.get_directory_client(path).exists():
        return False
    return any(p.name.endswith(".parquet") for p in fs.get_paths(path=path))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    files = sorted(p for p in LOCAL.rglob("*.parquet"))
    if not files:
        sys.exit("lake/bronze is empty: run bronze/ingest_bronze.py first")
    if a.dry_run:
        for p in files:
            print(f"{CONTAINER}/{p.relative_to(LOCAL).as_posix()}  {p.stat().st_size:,} bytes")
        return
    fs = client().get_file_system_client(CONTAINER)
    if not fs.exists():
        fs.create_file_system()
    up = skip = 0
    for p in files:
        path = p.relative_to(LOCAL).as_posix()
        f = fs.get_file_client(path)
        size = p.stat().st_size
        if f.exists():
            remote = f.get_file_properties().size
            if remote != size:
                sys.exit(f"{path}: already in the lake with {remote} bytes, local has {size} — Bronze is never overwritten")
            skip += 1
            continue
        with p.open("rb") as data:
            f.upload_data(data, overwrite=False)
        up += 1
        print(f"uploaded {path}")
    print(f"done: {up} uploaded, {skip} already there")


if __name__ == "__main__":
    main()
