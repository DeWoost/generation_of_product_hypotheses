"""04b / H2: поиск данных о трафике/лимитах в клиентских логах (все .log файлы)."""
import io
import os
import re
import zipfile
from collections import Counter

from common import DB_DIR, OUT_DIR, save_df
import pandas as pd

z = zipfile.ZipFile(os.path.join(DB_DIR, "logs.zip"))
inner_names = [n for n in z.namelist() if n.endswith(".zip")]
pat = re.compile(rb"[Tt]raffic|[Ll]imit|[Qq]uota|[Uu]sage")
hits = Counter()
samples = {}
n_scanned = 0
for i, name in enumerate(inner_names):
    try:
        inner = zipfile.ZipFile(io.BytesIO(z.read(name)))
    except Exception:
        continue
    for fn in inner.namelist():
        if not fn.endswith(".log"):
            continue
        try:
            data = inner.read(fn)
        except Exception:
            continue
        n_scanned += 1
        for line in data.splitlines():
            if pat.search(line):
                s = line.decode("utf-8", errors="replace")
                # нормализация: убираем timestamp и числа
                key = re.sub(r"\d", "#", s)[:160]
                hits[key] += 1
                if key not in samples:
                    samples[key] = s[:300]
    if (i + 1) % 100 == 0:
        print(f"scanned {i+1}/{len(inner_names)} zips, {n_scanned} log files, {len(hits)} patterns", flush=True)

rows = [{"pattern": k, "count": v, "sample": samples[k]} for k, v in hits.most_common(300)]
save_df(pd.DataFrame(rows), "04b_traffic_log_patterns")
print("\n=== топ-40 паттернов traffic/limit/usage в клиентских логах ===")
for r in rows[:40]:
    print(r["count"], "|", r["sample"][:200])