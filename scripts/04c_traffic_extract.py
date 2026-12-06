"""04c / H2: извлечение реального потребления трафика из TrafficLimitBloc-строк логов.
Строки: 'Traffic info changed: <limit> bytes limit, <used> bytes used',
'Updating traffic: spent=<X> GB, max=<Y> GB, limitReached=<bool>', 'Ad reward granted'.
Единица 'GB' в логах = 1048576000 байт (1000 MiB); реклама даёт +200 MB (200e6 байт)."""
import io
import os
import re
import zipfile
from collections import defaultdict

import pandas as pd

from common import DB_DIR, save_df

RE_INFO = re.compile(
    r"(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}.*Traffic info changed: (\d+) bytes limit, (\d+) bytes used"
)
RE_UPD = re.compile(
    r"(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}.*Updating traffic: spent=([\d.]+) GB, max=([\d.]+) GB, limitReached=(\w+)"
)
RE_AD = re.compile(r"(\d{4}-\d{2}-\d{2})T.*Ad reward granted: true")

GB = 1048576000.0

# user -> day -> {max_used, max_limit, reached, ads}
data = defaultdict(lambda: defaultdict(lambda: {"used": 0, "limit": 0, "reached": 0, "ads": 0}))
limits_seen = defaultdict(int)

z = zipfile.ZipFile(os.path.join(DB_DIR, "logs.zip"))
inner_names = [n for n in z.namelist() if n.endswith(".zip")]
for i, name in enumerate(inner_names):
    user_id = name.split("/")[1]
    try:
        inner = zipfile.ZipFile(io.BytesIO(z.read(name)))
    except Exception:
        continue
    for fn in inner.namelist():
        if not fn.endswith(".log"):
            continue
        try:
            blob = inner.read(fn)
        except Exception:
            continue
        if b"TrafficLimitBloc" not in blob:
            continue
        txt = blob.decode("utf-8", errors="replace")
        ud = data[user_id]
        for m in RE_INFO.finditer(txt):
            day, lim, used = m.group(1), int(m.group(2)), int(m.group(3))
            rec = ud[day]
            rec["used"] = max(rec["used"], used)
            rec["limit"] = max(rec["limit"], lim)
            limits_seen[lim] += 1
        for m in RE_UPD.finditer(txt):
            day, spent, mx, reached = m.group(1), float(m.group(2)), float(m.group(3)), m.group(4)
            rec = ud[day]
            rec["used"] = max(rec["used"], int(spent * GB))
            rec["limit"] = max(rec["limit"], int(mx * GB))
            if reached == "true":
                rec["reached"] = 1
        for m in RE_AD.finditer(txt):
            ud[m.group(1)]["ads"] += 1
    if (i + 1) % 100 == 0:
        print(f"processed {i+1}/{len(inner_names)}", flush=True)

rows = [
    {"user_id": u, "day": d, "used_bytes": r["used"], "limit_bytes": r["limit"],
     "limit_reached": r["reached"], "ad_rewards": r["ads"]}
    for u, days in data.items() for d, r in days.items()
]
df = pd.DataFrame(rows)
save_df(df, "04c_traffic_per_user_day")
print(f"\nusers with traffic data: {df['user_id'].nunique()}, user-days: {len(df)}")

print("\n=== значения дневного лимита (байт -> сколько раз встретилось) ===")
for lim, n in sorted(limits_seen.items(), key=lambda x: -x[1])[:15]:
    print(f"{lim:>12,} bytes = {lim/1e6:8.1f} MB  x{n}")

base = df[df["limit_bytes"] <= 560_000_000]  # базовый free-лимит ~500 MiB
print(f"\n=== потребление при базовом лимите (~500 МБ): {len(base)} user-days, {base['user_id'].nunique()} users ===")
if len(base):
    mb = base["used_bytes"] / 1e6
    print(mb.describe(percentiles=[.5, .75, .9, .95, .99]).round(1).to_string())
    print("доля user-days с достигнутым лимитом:", round(base["limit_reached"].mean() * 100, 1), "%")
    buckets = pd.cut(mb, [-1, 50, 100, 200, 300, 400, 500, 700, 1000, 1e9],
                     labels=["<50", "50-100", "100-200", "200-300", "300-400", "400-500", "500-700", "700-1000", "1000+"])
    print(buckets.value_counts().sort_index().to_string())

ext = df[df["limit_bytes"] > 560_000_000]
print(f"\n=== расширенный лимит (после рекламы): {len(ext)} user-days ===")
if len(ext):
    mb = ext["used_bytes"] / 1e6
    print(mb.describe(percentiles=[.5, .9, .99]).round(1).to_string())
    print("доля достигнутых лимитов:", round(ext["limit_reached"].mean() * 100, 1), "%")