"""02c / H1: оставшиеся сигналы мультиаккаунтинга —
одноразовые email-домены, IP-кластеры регистраций с триалами, iOS-идентификаторы."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


# 1. Одноразовые/подозрительные домены: мало пользователей, но много триалов или странные имена
susp = q("""
WITH d AS (
  SELECT split_part(email,'@',2) AS domain, count(*) AS users,
         count(*) FILTER (trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%') AS trials,
         min(TRY_CAST(created_at AS TIMESTAMP)) AS first_reg,
         max(TRY_CAST(created_at AS TIMESTAMP)) AS last_reg
  FROM users WHERE email LIKE '%@%' AND email NOT LIKE '%guest.user'
  GROUP BY 1
)
SELECT * FROM d
WHERE domain NOT IN ('gmail.com','yandex.ru','mail.ru','bk.ru','inbox.ru','list.ru','internet.ru',
  'yandex.com','rambler.ru','icloud.com','privaterelay.appleid.com','ya.ru','vk.com','yahoo.com',
  'qq.com','yandex.by','yandex.kz','petalmail.com','xmail.ru','hotmail.com','outlook.com','me.com',
  'mail.ua','ukr.net','i.ua','meta.ua','email.ua','proton.me','protonmail.com','gmx.com','web.de',
  'naver.com','hanmail.net','daum.net','163.com','126.com','foxmail.com','mail.com','aol.com',
  'zoho.com','yandex.ua','googlemail.com','msn.com','live.com','msk.ru','spb.ru','list inbox.ru')
  AND users >= 30
ORDER BY users DESC LIMIT 60
""")
print("=== подозрительные домены (>=30 аккаунтов, вне белого списка) ===")
print(susp.to_string(index=False))
save_df(susp, "02c_suspicious_domains")

# 2. IP-кластеры: >=3 аккаунта с триалом, регистрации в пределах 7 дней
ipcl = q("""
WITH s AS (
  SELECT DISTINCT ip_address, user_id FROM sessions
  WHERE ip_address IS NOT NULL AND ip_address <> '' AND ip_address NOT LIKE '172.%'
),
u AS (
  SELECT id, TRY_CAST(created_at AS TIMESTAMP) AS reg
  FROM users WHERE trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%'
),
j AS (
  SELECT s.ip_address, u.id AS user_id, u.reg FROM s JOIN u ON u.id = s.user_id
),
per_ip AS (
  SELECT ip_address, count(*) AS trial_users,
         min(reg) AS first_reg, max(reg) AS last_reg,
         date_diff('day', min(reg), max(reg)) AS span_days
  FROM j GROUP BY 1 HAVING count(*) >= 3
)
SELECT count(*) AS ips_3plus_trials,
       count(*) FILTER (span_days <= 7) AS ips_within_7d,
       count(*) FILTER (span_days <= 1) AS ips_within_1d,
       sum(trial_users) AS trials_in_clusters,
       sum(trial_users) FILTER (span_days <= 7) AS trials_in_7d_clusters
FROM per_ip
""")
print("\n=== IP-кластеры триал-аккаунтов (>=3 триала на IP) ===")
print(ipcl.to_string(index=False))
save_df(ipcl, "02c_ip_trial_clusters_summary")

top = q("""
WITH s AS (
  SELECT DISTINCT ip_address, user_id FROM sessions
  WHERE ip_address IS NOT NULL AND ip_address <> '' AND ip_address NOT LIKE '172.%'
),
u AS (
  SELECT id, TRY_CAST(created_at AS TIMESTAMP) AS reg
  FROM users WHERE trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%'
),
j AS (SELECT s.ip_address, u.id AS user_id, u.reg FROM s JOIN u ON u.id=s.user_id)
SELECT ip_address, count(*) AS trial_users, min(reg) AS first_reg, max(reg) AS last_reg,
       date_diff('day', min(reg), max(reg)) AS span_days
FROM j GROUP BY 1 HAVING count(*)>=3 AND date_diff('day', min(reg), max(reg))<=7
ORDER BY trial_users DESC LIMIT 200
""")
print("\n=== топ IP: >=3 триала за <=7 дней ===")
print(top.head(20).to_string(index=False))
save_df(top, "02c_ip_trial_clusters_fast")

# 3. iOS device_identifier: похож ли на уникальный IDFV/UUID?
ios = q("""
SELECT device_identifier, count(*) AS n
FROM devices WHERE os='ios' AND device_identifier IS NOT NULL AND device_identifier<>''
GROUP BY 1 ORDER BY n DESC LIMIT 10
""")
print("\n=== топ device_identifier для ios ===")
print(ios.to_string(index=False))

# 4. guest-аккаунты: конверсия в оплату и триал
guest = q("""
SELECT (email LIKE '%guest.user') AS is_guest, count(*) AS users,
       count(*) FILTER (trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%') AS trial_used
FROM users GROUP BY 1
""")
print("\n=== guest vs registered ===")
print(guest.to_string(index=False))
save_df(guest, "02c_guest_accounts")

con.close()