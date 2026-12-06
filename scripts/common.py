"""Общие утилиты: подключение к DuckDB-кэшу дампа, пути, схемы."""
import os
import re
import duckdb

ROOT = r"D:\education\a_practice_1\case_3"
DB_DIR = os.path.join(ROOT, "db")
STRUCT_DIR = os.path.join(DB_DIR, "db_structure")
OUT_DIR = os.path.join(ROOT, "analysis", "output")
CACHE_PATH = os.path.join(ROOT, "analysis", "cache.duckdb")

# данные без заголовка; колонки берём из db_structure
MONTHLY_RE = re.compile(r"^(user_connection_logs)_\d{2}(_\d{2})?_26$")


def schema_columns(table: str) -> list[str]:
    with open(os.path.join(STRUCT_DIR, table + ".csv"), encoding="utf-8-sig") as f:
        return f.readline().strip().split(";")


def data_files() -> dict[str, list[str]]:
    """table -> список csv-файлов данных (месячные партиции объединяются)."""
    result: dict[str, list[str]] = {}
    for fn in sorted(os.listdir(DB_DIR)):
        if not fn.endswith(".csv"):
            continue
        stem = fn[:-4]
        m = MONTHLY_RE.match(stem)
        table = m.group(1) if m else stem
        result.setdefault(table, []).append(os.path.join(DB_DIR, fn))
    return result


def has_header(table: str, path: str) -> bool:
    # месячные партиции connection logs содержат заголовок
    return table == "user_connection_logs"


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(CACHE_PATH, read_only=read_only)


def read_csv_sql(table: str, paths: list[str]) -> str:
    cols = schema_columns(table)
    colspec = ", ".join(f"'{c}': 'VARCHAR'" for c in cols)
    files = ", ".join(f"'{p}'" for p in paths)
    header = "true" if has_header(table, paths[0]) else "false"
    return (
        f"read_csv([{files}], delim=';', header={header}, "
        f"columns={{{colspec}}}, nullstr='', quote='\"', escape='\"', "
        f"ignore_errors=false)"
    )


def save_df(df, name: str):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name + ".csv")
    df.to_csv(path, index=False, sep=";")
    print(f"[saved] {path} ({len(df)} rows)")
    return path