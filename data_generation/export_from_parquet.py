"""Re-export Excel + SQLite from the generated Parquet files (no regeneration). Same output as generate_data.py."""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_data as g

names = ["customers", "accounts", "cards", "loans", "installments", "collections", "limits", "customer_snapshots", "transactions"]
only_excel = [a for a in sys.argv[1:] if not a.startswith("--")] or names
tables = {n: pd.read_parquet(g.DATA / "parquet" / f"{n}.parquet") for n in names}
import time; t0 = time.time()
for n in only_excel:
    df = tables[n]
    g.write_excel(df, g.DATA / "excel" / f"{n}.xlsx", n)
    print(f"excel {n}: {len(df):,} rows, {time.time()-t0:,.0f}s", flush=True)
if "--no-db" in sys.argv:
    print(f"Done in {time.time()-t0:,.0f}s"); sys.exit()
import sqlite3
db = g.DATA / "db" / "fintech_source.db"
if db.exists(): db.unlink()
con = sqlite3.connect(db)
con.executescript((g.DATA / "sql" / "sqlite_schema.sql").read_text(encoding="utf-8"))
for n, df in tables.items():
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d %H:%M:%S")
    out.to_sql(n, con, if_exists="append", index=False, chunksize=50_000)
    print(f"db {n}: {len(df):,}", flush=True)
con.executescript((g.DATA / "sql" / "sqlite_indexes.sql").read_text(encoding="utf-8"))
con.commit(); con.close()
print(f"Done in {time.time()-t0:,.0f}s")
