"""07 / H6: воронка платежей и сбои провайдеров."""
import re
from collections import Counter

from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


st = q("SELECT status, count(*) AS n FROM transactions GROUP BY 1 ORDER BY n DESC")
print("=== transactions statuses ===")
print(st.to_string(index=False))
save_df(st, "07_transaction_statuses")

# воронка по провайдерам
fun = q("""
SELECT pp.name AS provider, o.status, count(*) AS orders, count(DISTINCT o.user_id) AS users
FROM orders o JOIN payment_providers pp ON pp.id=o.provider_id
GROUP BY 1,2 ORDER BY 1,2
""")
print("\n=== заказы по провайдерам и статусам ===")
print(fun.to_string(index=False))
save_df(fun, "07_orders_by_provider")

# доля failed по месяцам
mon = q("""
SELECT substr(created_at,1,7) AS month,
       count(*) AS orders,
       count(*) FILTER (status='paid') AS paid,
       count(*) FILTER (status='failed') AS failed,
       round(100.0*count(*) FILTER (status='failed')/count(*),1) AS failed_pct
FROM orders GROUP BY 1 ORDER BY 1
""")
print("\n=== заказы по месяцам: доля failed ===")
print(mon.to_string(index=False))
save_df(mon, "07_orders_monthly")

# повторные попытки: failed -> paid у того же пользователя
retry = q("""
WITH f AS (SELECT DISTINCT user_id FROM orders WHERE status='failed'),
p AS (SELECT DISTINCT user_id FROM orders WHERE status='paid')
SELECT count(*) AS users_with_failed,
       count(*) FILTER (p.user_id IS NOT NULL) AS later_paid,
       round(100.0*count(*) FILTER (p.user_id IS NOT NULL)/count(*),1) AS recovery_pct
FROM f LEFT JOIN p ON p.user_id=f.user_id
""")
print("\n=== пользователи с failed-заказом: доля впоследствии оплативших ===")
print(retry.to_string(index=False))
save_df(retry, "07_failed_recovery")

# причины отказов из raw_response_payment (агрегируем только коды/сообщения)
rows = con.execute("""
SELECT raw_response_payment FROM transactions
WHERE status='failed' AND raw_response_payment IS NOT NULL AND raw_response_payment <> ''
""").fetchall()
print(f"\nfailed transactions with raw response: {len(rows)}")
codes = Counter()
for (raw,) in rows:
    m = re.findall(r'"(?:error_code|errorCode|code|reason|message|error|description|status)"\s*:\s*"([^"]{1,120})"', raw, re.IGNORECASE)
    if m:
        codes[" | ".join(sorted(set(m))[:3])] += 1
    else:
        codes["<unparsed>"] += 1
top = [{"reason": k[:200], "count": v} for k, v in codes.most_common(40)]
import pandas as pd
save_df(pd.DataFrame(top), "07_failure_reasons")
print("\n=== топ причин отказов (из ответов провайдеров) ===")
for t in top[:25]:
    print(t["count"], t["reason"][:150])

con.close()