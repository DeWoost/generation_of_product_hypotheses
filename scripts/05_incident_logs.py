"""05 / H4: разбор клиентских логов инцидентов из logs.zip.
Извлекаем: ОС/версию приложения, типы ошибок Xray и приложения, частоты, связь с ОС/версией."""
import io
import os
import re
import zipfile
from collections import Counter, defaultdict

import pandas as pd

from common import DB_DIR, save_df

LOGS_ZIP = os.path.join(DB_DIR, "logs.zip")

RE_RUNNING = re.compile(r"Running on Os\.(\w+); OS version ([^;]+); App version (\S+)")
RE_ERR = re.compile(r"^(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})\.\d+ \[(\w+)\] (.*)$")
RE_APP_ERR = re.compile(r"\[E\]\s+(.*)$")


def normalize(msg: str) -> str:
    msg = re.sub(r"\d+\.\d+\.\d+\.\d+(:\d+)?", "<IP>", msg)
    msg = re.sub(r"\b\d{2,}\b", "<N>", msg)
    msg = re.sub(r"0x[0-9a-fA-F]+", "<HEX>", msg)
    return msg.strip()[:200]


err_type_users = defaultdict(set)
err_type_count = Counter()
err_hour = Counter()
app_err_count = Counter()
app_err_users = defaultdict(set)
per_user = []

z = zipfile.ZipFile(LOGS_ZIP)
inner_names = [n for n in z.namelist() if n.endswith(".zip")]
print(f"inner zips: {len(inner_names)}")

for i, name in enumerate(inner_names):
    user_id = name.split("/")[1]
    try:
        inner = zipfile.ZipFile(io.BytesIO(z.read(name)))
    except Exception as e:
        print(f"[skip] {name}: {e}")
        continue
    os_name = os_ver = app_ver = None
    n_err = 0
    user_types = Counter()
    for fn in inner.namelist():
        base = os.path.basename(fn)
        try:
            if base == "vpn_error_log.txt":
                txt = inner.read(fn).decode("utf-8", errors="replace")
                for line in txt.splitlines():
                    m = RE_ERR.match(line.strip())
                    if not m:
                        continue
                    ts, lvl, msg = m.groups()
                    if lvl.lower() not in ("error", "warning"):
                        continue
                    t = normalize(msg)
                    n_err += 1
                    user_types[t] += 1
                    err_type_count[t] += 1
                    err_type_users[t].add(user_id)
                    err_hour[ts[11:13]] += 1
            elif base.endswith(".log") and os_name is None:
                head = inner.read(fn).decode("utf-8", errors="replace")[:20000]
                m = RE_RUNNING.search(head)
                if m:
                    os_name, os_ver, app_ver = m.groups()
                for line in head.splitlines():
                    m = RE_APP_ERR.search(line)
                    if m:
                        t = normalize(m.group(1))
                        app_err_count[t] += 1
                        app_err_users[t].add(user_id)
        except Exception:
            continue
    top = user_types.most_common(1)[0][0] if user_types else ""
    per_user.append({
        "user_id": user_id, "device_zip": os.path.basename(name),
        "os": os_name or "", "os_version": os_ver or "", "app_version": app_ver or "",
        "n_errors": n_err, "top_error": top,
    })
    if (i + 1) % 200 == 0:
        print(f"processed {i+1}/{len(inner_names)}", flush=True)

pu = pd.DataFrame(per_user)
save_df(pu, "05_per_user_logs")

et = pd.DataFrame([
    {"error_type": t, "count": c, "users": len(err_type_users[t])}
    for t, c in err_type_count.most_common()
])
save_df(et, "05_error_types")
print("\n=== топ-25 типов ошибок (vpn_error_log) ===")
print(et.head(25).to_string(index=False))

ae = pd.DataFrame([
    {"error_type": t, "count": c, "users": len(app_err_users[t])}
    for t, c in app_err_count.most_common(200)
])
save_df(ae, "05_app_error_types")
print("\n=== топ-20 ошибок приложения ([E] в .log) ===")
print(ae.head(20).to_string(index=False))

by_os = pu.groupby("os").agg(users=("user_id", "nunique"), errors=("n_errors", "sum"),
                             users_with_errors=("n_errors", lambda s: (s > 0).sum()))
by_os["errors_per_user"] = (by_os["errors"] / by_os["users"]).round(1)
save_df(by_os.reset_index(), "05_errors_by_os")
print("\n=== ошибки по ОС ===")
print(by_os.to_string())

by_ver = pu.groupby(["os", "app_version"]).agg(users=("user_id", "nunique"), errors=("n_errors", "sum"))
by_ver["errors_per_user"] = (by_ver["errors"] / by_ver["users"]).round(1)
by_ver = by_ver.sort_values("errors", ascending=False)
save_df(by_ver.reset_index(), "05_errors_by_app_version")
print("\n=== ошибки по версии приложения (топ-20) ===")
print(by_ver.head(20).to_string())

hr = pd.DataFrame(sorted(err_hour.items()), columns=["hour", "errors"])
save_df(hr, "05_errors_by_hour")
print("\n=== ошибки по часам (топ-10) ===")
print(hr.sort_values("errors", ascending=False).head(10).to_string(index=False))