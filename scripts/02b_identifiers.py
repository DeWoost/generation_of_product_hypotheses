"""02b / H1: диагностика идентификаторов и корректные сигналы мультиаккаунтинга."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


fill = q("""
SELECT count(*) AS users,
       count(*) FILTER (appmetrica_device_id IS NOT NULL AND appmetrica_device_id<>'') AS has_appmetrica,
       count(*) FILTER (appmetrica_profile_id IS NOT NULL AND appmetrica_profile_id<>'') AS has_appmetrica_profile,
       count(*) FILTER (ga4_client_id IS NOT NULL AND ga4_client_id<>'') AS has_ga4,
       count(*) FILTER (email IS NOT NULL AND email<>'') AS has_email
FROM users
""")
print("=== заполненность идентификаторов users ===")
print(fill.to_string(index=False))
save_df(fill, "02b_id_fill_rates")

# appmetrica_device_id, общий для нескольких аккаунтов
am = q("""
WITH x AS (
  SELECT appmetrica_device_id AS v, count(*) AS n_users
  FROM users WHERE appmetrica_device_id IS NOT NULL AND appmetrica_device_id<>''
  GROUP BY 1 HAVING count(*)>=2
)
SELECT n_users, count(*) AS n_ids FROM x GROUP BY 1 ORDER BY 1
""")
print("\n=== appmetrica_device_id: аккаунтов на один id ===")
print(am.to_string(index=False))
save_df(am, "02b_appmetrica_shared")

# device_code: одно устройство (devices.id) принято разными пользователями
dc = q("""
WITH x AS (
  SELECT device_id, count(DISTINCT accepted_by_user_id) AS n_users
  FROM device_code
  WHERE accepted_by_user_id IS NOT NULL AND device_id IS NOT NULL
  GROUP BY 1 HAVING count(DISTINCT accepted_by_user_id)>=2
)
SELECT n_users, count(*) AS n_devices FROM x GROUP BY 1 ORDER BY 1
""")
print("\n=== device_code: пользователей на одно устройство ===")
print(dc.to_string(index=False))
save_df(dc, "02b_device_code_shared")

# профили аккаунтов, деливших устройство через device_code
prof = q("""
WITH shared AS (
  SELECT device_id FROM device_code
  WHERE accepted_by_user_id IS NOT NULL AND device_id IS NOT NULL
  GROUP BY 1 HAVING count(DISTINCT accepted_by_user_id)>=2
),
acc AS (
  SELECT DISTINCT dc.accepted_by_user_id AS user_id
  FROM device_code dc JOIN shared s USING (device_id)
)
SELECT count(*) AS accounts,
       count(*) FILTER (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial_used,
       count(*) FILTER (u.deleted_at IS NOT NULL AND u.deleted_at NOT LIKE '1970%') AS deleted
FROM acc a JOIN users u ON u.id=a.user_id
""")
print("\n=== аккаунты на общих устройствах (device_code) ===")
print(prof.to_string(index=False))
save_df(prof, "02b_device_code_accounts_profile")

# цепочки триалов на устройствах из device_code
chains = q("""
WITH shared AS (
  SELECT device_id FROM device_code
  WHERE accepted_by_user_id IS NOT NULL AND device_id IS NOT NULL
  GROUP BY 1 HAVING count(DISTINCT accepted_by_user_id)>=2
),
acc AS (
  SELECT DISTINCT dc.device_id, dc.accepted_by_user_id AS user_id,
         TRY_CAST(u.created_at AS TIMESTAMP) AS reg,
         (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial
  FROM device_code dc JOIN shared s USING (device_id)
  JOIN users u ON u.id=dc.accepted_by_user_id
)
SELECT device_id, count(*) AS n_accounts, count(*) FILTER (trial) AS n_trials,
       min(reg) AS first_reg, max(reg) AS last_reg,
       date_diff('day', min(reg), max(reg)) AS span_days
FROM acc GROUP BY 1 HAVING count(*) FILTER (trial)>=2
ORDER BY n_trials DESC LIMIT 1000
""")
print(f"\n=== устройства (device_code) с >=2 триалами: {len(chains)} ===")
print(chains.head(15).to_string(index=False))
save_df(chains, "02b_device_code_trial_chains")

# email-домены: временные почты
dom = q("""
SELECT split_part(email,'@',2) AS domain, count(*) AS users,
       count(*) FILTER (trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%') AS trial_used
FROM users WHERE email LIKE '%@%'
GROUP BY 1 ORDER BY users DESC LIMIT 30
""")
print("\n=== топ-30 email-доменов ===")
print(dom.to_string(index=False))
save_df(dom, "02b_email_domains")

# сколько аккаунтов на одном device_identifier МОДЕЛИ+бренде (контроль: это не уникальные устройства)
# и пересечение advertising_ids с users.ga4_client_id / appmetrica
adv2 = q("""
SELECT
 (SELECT count(*) FROM advertising_ids a JOIN users u ON u.ga4_client_id=a.id) AS adv_x_ga4,
 (SELECT count(*) FROM advertising_ids a JOIN users u ON u.appmetrica_device_id=a.id) AS adv_x_appmetrica
""")
print("\n=== пересечения advertising_ids ===")
print(adv2.to_string(index=False))

con.close()