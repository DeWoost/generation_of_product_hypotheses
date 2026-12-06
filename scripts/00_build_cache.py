"""Строит DuckDB-кэш из CSV дампа (все колонки VARCHAR, приведение типов в запросах)."""
import time
from common import connect, data_files, read_csv_sql, schema_columns

def is_empty(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(4).lstrip(b"\xef\xbb\xbf") == b""


t0 = time.time()
con = connect()
con.execute("SET preserve_insertion_order=false")
for table, paths in data_files().items():
    t = time.time()
    if all(is_empty(p) for p in paths):
        cols = ", ".join(f"{c} VARCHAR" for c in schema_columns(table))
        con.execute(f"CREATE OR REPLACE TABLE {table} ({cols})")
    else:
        con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM {read_csv_sql(table, paths)}")
    n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    print(f"{table:35s} {n:>12,} rows  {time.time()-t:6.1f}s", flush=True)
con.close()
print(f"TOTAL {time.time()-t0:.1f}s")