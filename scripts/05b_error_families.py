"""05b / H4: агрегация ошибок в семейства + связь инцидент-пользователей с БД."""
import pandas as pd
from common import connect, save_df, OUT_DIR
import os

et = pd.read_csv(os.path.join(OUT_DIR, "05_error_types.csv"), sep=";")


def family(t: str) -> str:
    t = str(t)
    if "cannot find the pending request" in t:
        return "DNS: pending request not found"
    if "failed to retrieve response" in t:
        return "DoH: failed to retrieve response (dns.google/cloudflare/quad9)"
    if "REALITY: received real certificate" in t:
        return "REALITY: real certificate (MITM/redirection)"
    if "connection was refused" in t:
        return "proxy/tun: connection refused"
    if "context deadline exceeded" in t:
        return "timeout: context deadline exceeded"
    if "no such host" in t:
        return "DNS: no such host"
    if "connection reset" in t:
        return "connection reset by peer"
    if "i/o timeout" in t:
        return "i/o timeout"
    if "EOF" in t:
        return "EOF"
    return "other: " + t[:80]


et["family"] = et["error_type"].map(family)
fam = et.groupby("family").agg(count=("count", "sum"), types=("error_type", "count")).sort_values("count", ascending=False)
# users per family — нижняя оценка: максимум users среди типов семейства
fam["users_max_single_type"] = et.groupby("family")["users"].max()
save_df(fam.reset_index(), "05b_error_families")
print("=== семейства ошибок (сумма событий; users — максимум по одному типу) ===")
print(fam.head(20).to_string())

con = connect(read_only=True)
pu = pd.read_csv(os.path.join(OUT_DIR, "05_per_user_logs.csv"), sep=";", dtype={"user_id": str})
ids = ",".join(f"'{x}'" for x in pu["user_id"].unique())
db = con.execute(f"""
SELECT u.id AS user_id,
       (u.email LIKE '%guest.user') AS is_guest,
       (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial_used,
       EXISTS(SELECT 1 FROM orders o WHERE o.user_id=u.id AND o.status='paid') AS ever_paid,
       substr(u.created_at,1,10) AS reg_date
FROM users u WHERE u.id IN ({ids})
""").df()
m = pu.merge(db, on="user_id", how="left")
save_df(m, "05b_incident_users_profile")
print("\n=== профиль пользователей, приславших логи (926) ===")
print(m[["is_guest", "trial_used", "ever_paid"]].sum(numeric_only=True).to_string())
print("всего:", len(m), "| найдено в users:", m["reg_date"].notna().sum())
print("\nраспределение ОС:")
print(m["os"].value_counts().to_string())

# пользователи с REALITY-ошибками
reality = et[et["family"].str.startswith("REALITY")]
print("\nREALITY-тип:", reality[["error_type", "count", "users"]].to_string(index=False))

con.close()