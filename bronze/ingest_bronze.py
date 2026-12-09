"""
Phase 4 — Bronze ingestion: the day's extract (landing/<date>/) -> lake/bronze (Parquet), never overwritten.

Layout = the ADLS Gen2 layout of the architecture document (container "bronze"), so the same folders are uploaded
as-is by bronze/upload_adls.py:

    lake/bronze/<table>/extract_date=YYYY-MM-DD/<table>_<batch_id>.parquet

* Parquet compression = snappy (read by Synapse PolyBase external tables; zstd is not).
* The partition is the extract date (the document's "snapshot_date" partition). It is named extract_date because
  the customer_snapshots table already has a business column called snapshot_date.
* Audit columns: ingestion_time (UTC), source_file, batch_id, extract_date. extract_date is also written INSIDE the
  file (v1.1 architecture: the Synapse Dedicated SQL Pool reads Bronze through PolyBase external tables, which cannot
  read a value from the folder name).
* Zero transformation: values are parsed into the contract types (bronze/contract.py) only; a bad value fails.
* Immutable: an existing partition is never rewritten — the table is skipped and the log says so.
* Re-delivery (--supersede, explicit tables only): when the SOURCE re-sends a corrected extract for a day, the old
  partition is MOVED (never deleted) to lake/_superseded/<table>/extract_date=.../ and logged as "superseded", then the
  new file is loaded. Refused when the partition is already in ADLS (correct the remote lake by hand).
* Every load is written to lake/_audit/bronze_load_log.csv (rows in source, rows written, sha256 of the file).
* Afterwards the local warehouse (warehouse/fintech.duckdb, schema bronze) gets one view per table over all
  partitions — what dbt reads in the Silver phase (Synapse reads the same files through OPENROWSET).

Run:
Source = Snowflake since 2026-12-08: bronze/snowflake_extract.py --run writes landing/<as-of>/ and calls this script.
  .venv\\Scripts\\python bronze\\ingest_bronze.py --extract-date 2025-12-31 --source-dir landing\\2025-12-31
  .venv\\Scripts\\python bronze\\ingest_bronze.py --tables customers loans --extract-date 2025-12-31 --source-dir landing\\2025-12-31 --supersede
The first generated 100k extract (data/csv, 2026-11-22) is kept in _archive_local_100k/ and is no longer a default.
"""
import argparse
import csv
import hashlib
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contract import TABLES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "csv"          # first loads only (2026-11-29, log migration below); now _archive_local_100k/
LAKE = ROOT / "lake"
BRONZE = LAKE / "bronze"
LOG = LAKE / "_audit" / "bronze_load_log.csv"
WAREHOUSE = Path(os.getenv("FINTECH_WAREHOUSE", ROOT / "warehouse" / "fintech.duckdb"))   # autosync: a copy
LOG_FIELDS = ["batch_id", "table", "extract_date", "source_file", "source_sha256", "rows_source", "rows_written",
              "status", "seconds", "ingestion_time", "source_path"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def source_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.reader(f)) - 1          # minus the header; csv.reader handles quoted newlines


def log(row: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if LOG.exists():                      # older logs had no source_path column: add it (first loads came from data/csv)
        with LOG.open(encoding="utf-8", newline="") as f:
            old = list(csv.DictReader(f))
        if old and "source_path" not in old[0]:
            with LOG.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
                w.writeheader()
                for r in old:
                    r["source_path"] = str(SOURCE / r["source_file"]) if r["status"] == "loaded" else ""
                    w.writerow(r)
    new = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)


def _in_remote_lake(table: str, extract_date: str) -> bool:
    try:
        import upload_adls
    except ImportError:
        return False
    return upload_adls.configured() and upload_adls.partition_in_lake(table, extract_date)


def ingest(con, table: str, extract_date: str, batch_id: str, source: Path = SOURCE) -> dict:
    src = source / f"{table}.csv"
    part = BRONZE / table / f"extract_date={extract_date}"
    row = {"batch_id": batch_id, "table": table, "extract_date": extract_date, "source_file": src.name,
           "source_path": str(src.resolve()),
           "ingestion_time": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    # immutable: skip when the partition exists locally OR in ADLS (a retried / fresh Airflow pod has no local lake)
    if (part.exists() and any(part.glob("*.parquet"))) or _in_remote_lake(table, extract_date):
        row.update(status="skipped_exists", rows_source="", rows_written="", source_sha256="", seconds=0)
        log(row)
        return row
    t0 = time.time()
    cols = TABLES[table]
    # the header must be exactly the contract (same names, same order) — a changed source is stopped here
    with src.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    if header != list(cols):
        raise SystemExit(f"{table}: source header {header} != contract {list(cols)}")
    part.mkdir(parents=True, exist_ok=True)
    out = part / f"{table}_{batch_id}.parquet"
    tmp = out.with_suffix(".parquet.tmp")
    columns = ", ".join(f"'{c}': '{t}'" for c, t in cols.items())
    con.execute(f"""
        COPY (
            SELECT *,
                   TIMESTAMP '{row['ingestion_time'][:19].replace('T', ' ')}' AS ingestion_time,
                   '{src.name}' AS source_file,
                   '{batch_id}' AS batch_id,
                   DATE '{extract_date}' AS extract_date
            FROM read_csv('{src.as_posix()}', header = true, delim = ',', quote = '"', escape = '"',
                          columns = {{{columns}}}, dateformat = '%Y-%m-%d', timestampformat = '%Y-%m-%d %H:%M:%S',
                          nullstr = '', auto_detect = false, strict_mode = true)
        ) TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION snappy, ROW_GROUP_SIZE 250000)
    """)
    # count BEFORE publishing (audit 2026-11-29 #8): a wrong file must never become an "existing", immutable partition
    written = con.execute(f"SELECT count(*) FROM read_parquet('{tmp.as_posix()}')").fetchone()[0]
    expected = source_rows(src)
    row.update(rows_source=expected, rows_written=written, source_sha256=sha256(src),
               seconds=round(time.time() - t0, 1), status="loaded" if written == expected else "ROW_COUNT_MISMATCH")
    if written != expected:
        tmp.unlink(missing_ok=True)
        if not any(part.iterdir()):
            part.rmdir()
        log(row)
        raise SystemExit(f"{table}: {written} rows written but the source has {expected} - nothing published")
    tmp.rename(out)                                       # publish: a half-written file never looks like a partition
    log(row)
    return row


def supersede(table: str, extract_date: str) -> None:
    """Move the existing partition aside (kept for audit) and log it, so the corrected extract can be loaded."""
    part = BRONZE / table / f"extract_date={extract_date}"
    if _in_remote_lake(table, extract_date):
        raise SystemExit(f"{table} {extract_date}: partition is in ADLS - supersede it there by hand first")
    if not (part.exists() and any(part.glob("*.parquet"))):
        return
    dest = LAKE / "_superseded" / table / f"extract_date={extract_date}"
    dest.mkdir(parents=True, exist_ok=True)
    for f in part.glob("*.parquet"):
        old_batch = f.stem.split("_")[-1]
        shutil.move(str(f), str(dest / f.name))
        log({"batch_id": old_batch, "table": table, "extract_date": extract_date, "source_file": f.name,
             "source_sha256": "", "rows_source": "", "rows_written": "", "status": "superseded", "seconds": 0,
             "ingestion_time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source_path": str(dest / f.name)})
    part.rmdir()


def build_views() -> None:
    """warehouse/fintech.duckdb: schema bronze, one view per table over every extract_date partition."""
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE))
    con.execute("CREATE SCHEMA IF NOT EXISTS bronze")
    for table in TABLES:
        files = (BRONZE / table).as_posix() + "/*/*.parquet"
        if not list((BRONZE / table).glob("*/*.parquet")):
            continue
        # relative to the warehouse file would break when the folder moves -> absolute path, rebuilt on every run
        # (the Airflow container writes /opt/fintech paths: RUN_AIRFLOW.bat runs --views-only afterwards for Windows)
        con.execute(f"CREATE OR REPLACE VIEW bronze.{table} AS "
                    f"SELECT * FROM read_parquet('{files}', hive_partitioning = false)")   # extract_date is in the file
    con.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--tables", nargs="*", default=list(TABLES), choices=list(TABLES))
    ap.add_argument("--extract-date", help="the extract's as-of date (required to load)")
    ap.add_argument("--source-dir", type=Path, help="folder of the day's CSV extract, landing/<date> (required to load)")
    ap.add_argument("--supersede", action="store_true",
                    help="corrected re-delivery: move the existing partition of --tables aside, then load (tables required)")
    ap.add_argument("--views-only", action="store_true",
                    help="only rebuild the bronze views with this PC's paths (after the Airflow container ran, they "
                         "point at /opt/fintech)")
    a = ap.parse_args()
    if a.views_only:
        build_views()
        print(f"views: {WAREHOUSE} (schema bronze)")
        return
    if not (a.extract_date and a.source_dir):   # no default source any more: Snowflake is the source (2026-12-09)
        raise SystemExit("--extract-date and --source-dir are required (Snowflake extract: landing/<as-of>/)")
    if a.supersede and set(a.tables) == set(TABLES):
        raise SystemExit("--supersede needs an explicit --tables list")
    datetime.strptime(a.extract_date, "%Y-%m-%d")
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = true")
    print(f"batch {batch_id}, extract_date {a.extract_date}")
    for table in a.tables:
        if a.supersede:
            supersede(table, a.extract_date)
        r = ingest(con, table, a.extract_date, batch_id, a.source_dir)
        print(f"  {table:20s} {r['status']:15s} rows {r['rows_written'] or '-':>9} ({r['seconds']}s)")
    con.close()
    build_views()
    print(f"views: {WAREHOUSE} (schema bronze)\nlog:   {LOG}")


if __name__ == "__main__":
    main()
