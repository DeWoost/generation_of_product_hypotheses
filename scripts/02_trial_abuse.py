"""02 / H1: мультиаккаунтинг и абьюз триала.
Сигналы: один device_identifier у нескольких user_id, общие OAuth-аккаунты,
общие appmetrica/ga4 id, цепочки регистраций на одном устройстве."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


# 1. Устройства, общие для нескольких аккаунтов
dev = q("""
WITH d AS (
  SELECT device_identifier, count(DISTINCT user_id) AS n_users
  FROM devices
  WHERE device_identifier IS NOT NULL AND device_identifier <> ''
  GROUP BY 1
)
SELECT n_users, count(*) AS n_devices, sum(n_users) AS n_accounts
FROM d GROUP BY 1 ORDER BY 1
""")
print("=== распределение: аккаунтов на один device_identifier ===")
print(dev.to_string(index=False))
save_df(dev, "02_accounts_per_device")

# 2. Профиль аккаунтов на общих устройствах (>=2 аккаунта)
prof = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE device_identifier IS NOT NULL AND device_identifier <> ''
  GROUP BY 1 HAVING count(DISTINCT user_id) >= 2
),
acc AS (
  SELECT DISTINCT d.user_id FROM devices d JOIN multi m USING (device_identifier)
)
SELECT count(*) AS accounts_on_shared_devices,
       count(*) FILTER (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial_used,
       count(*) FILTER (u.deleted_at IS NOT NULL AND u.deleted_at NOT LIKE '1970%') AS deleted
FROM acc a JOIN users u ON u.id = a.user_id
""")
print("\n=== аккаунты на общих устройствах ===")
print(prof.to_string(index=False))
save_df(prof, "02_shared_device_accounts_profile")

# 3. Цепочки: >=3 аккаунта на устройстве, интервалы регистраций, триалы
chains = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE device_identifier IS NOT NULL AND device_identifier <> ''
  GROUP BY 1 HAVING count(DISTINCT user_id) >= 3
),
acc AS (
  SELECT DISTINCT d.device_identifier, d.user_id,
         TRY_CAST(u.created_at AS TIMESTAMP) AS reg,
         (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial
  FROM devices d JOIN multi m USING (device_identifier)
  JOIN users u ON u.id = d.user_id
)
SELECT device_identifier, count(*) AS n_accounts,
       count(*) FILTER (trial) AS n_trial,
       min(reg) AS first_reg, max(reg) AS last_reg,
       date_diff('day', min(reg), max(reg)) AS span_days
FROM acc GROUP BY 1
HAVING count(*) FILTER (trial) >= 2
ORDER BY n_trial DESC, n_accounts DESC
LIMIT 5000
""")
print(f"\n=== устройства с >=3 аккаунтов и >=2 триалами: {len(chains)} (топ-5000 сохранён) ===")
print(chains.head(15).to_string(index=False))
save_df(chains, "02_trial_chain_devices")

summary = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE device_identifier IS NOT NULL AND device_identifier <> ''
  GROUP BY 1 HAVING count(DISTINCT user_id) >= 3
),
acc AS (
  SELECT DISTINCT d.device_identifier, d.user_id,
         (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial
  FROM devices d JOIN multi m USING (device_identifier)
  JOIN users u ON u.id = d.user_id
),
per_dev AS (
  SELECT device_identifier, count(*) AS n_acc, count(*) FILTER (trial) AS n_trial
  FROM acc GROUP BY 1
)
SELECT count(*) FILTER (n_trial >= 2) AS devices_2plus_trials,
       count(*) FILTER (n_trial >= 3) AS devices_3plus_trials,
       sum(n_trial) FILTER (n_trial >= 2) AS trials_in_chains
FROM per_dev
""")
print("\n=== сводка по цепочкам (>=3 аккаунта на устройстве) ===")
print(summary.to_string(index=False))
save_df(summary, "02_trial_chain_summary")

# 4. Общие OAuth-аккаунты
oauth = q("""
WITH e AS (
  SELECT service_name, account_id, count(DISTINCT user_id) AS n_users
  FROM external_accounts
  WHERE account_id IS NOT NULL AND account_id <> ''
  GROUP BY 1,2 HAVING count(DISTINCT user_id) >= 2
)
SELECT service_name, count(*) AS shared_accounts, sum(n_users) AS linked_users, max(n_users) AS max_users
FROM e GROUP BY 1 ORDER BY shared_accounts DESC
""")
print("\n=== OAuth-аккаунты, привязанные к нескольким пользователям ===")
print(oauth.to_string(index=False))
save_df(oauth, "02_shared_oauth")

# 5. Общие appmetrica_device_id / ga4_client_id
for col in ["appmetrica_device_id", "ga4_client_id"]:
    r = q(f"""
    WITH x AS (
      SELECT {col} AS v, count(*) AS n_users
      FROM users WHERE {col} IS NOT NULL AND {col} <> ''
      GROUP BY 1 HAVING count(*) >= 2
    )
    SELECT count(*) AS shared_ids, sum(n_users) AS users_in_groups, max(n_users) AS max_group
    FROM x
    """)
    print(f"\n=== общие {col} ===")
    print(r.to_string(index=False))
    save_df(r, f"02_shared_{col}")

# 6. Пересечение device_identifier с advertising_ids (рекламный ID устройства)
adv = q("""
SELECT count(DISTINCT d.device_identifier) AS device_ids_in_advertising
FROM devices d JOIN advertising_ids a ON a.id = d.device_identifier
""")
print("\n=== device_identifier, найденные в advertising_ids ===")
print(adv.to_string(index=False))

# 7. Топ IP по числу аккаунтов (осторожно: NAT/CGNAT)
ips = q("""
SELECT ip_address, count(DISTINCT user_id) AS n_users
FROM sessions
WHERE ip_address IS NOT NULL AND ip_address <> ''
GROUP BY 1 HAVING count(DISTINCT user_id) >= 20
ORDER BY n_users DESC LIMIT 30
""")
print("\n=== топ-30 IP по числу аккаунтов (>=20) ===")
print(ips.to_string(index=False))
save_df(ips, "02_top_ips")

con.close()