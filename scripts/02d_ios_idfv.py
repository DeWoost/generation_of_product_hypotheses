"""02d / H1: iOS IDFV (device_identifier-UUID) как сигнал мультиаккаунтинга."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


dist = q("""
WITH d AS (
  SELECT device_identifier, count(DISTINCT user_id) AS n_users
  FROM devices
  WHERE os='ios' AND device_identifier LIKE '________-____-____-____-____________'
  GROUP BY 1
)
SELECT CASE WHEN n_users=1 THEN '1' WHEN n_users=2 THEN '2' WHEN n_users<=5 THEN '3-5'
            WHEN n_users<=10 THEN '6-10' WHEN n_users<=50 THEN '11-50' ELSE '50+' END AS bucket,
       count(*) AS n_idfv, sum(n_users) AS accounts
FROM d GROUP BY 1 ORDER BY 1
""")
print("=== iOS: аккаунтов на один IDFV ===")
print(dist.to_string(index=False))
save_df(dist, "02d_ios_idfv_distribution")

prof = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE os='ios' AND device_identifier LIKE '________-____-____-____-____________'
  GROUP BY 1 HAVING count(DISTINCT user_id)>=2
),
acc AS (
  SELECT DISTINCT d.user_id FROM devices d JOIN multi m USING(device_identifier)
)
SELECT count(*) AS accounts_on_shared_idfv,
       count(*) FILTER (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial_used,
       count(*) FILTER (u.deleted_at IS NOT NULL AND u.deleted_at NOT LIKE '1970%') AS deleted,
       count(*) FILTER (u.email LIKE '%guest.user') AS guests
FROM acc a JOIN users u ON u.id=a.user_id
""")
print("\n=== аккаунты на общих iOS IDFV ===")
print(prof.to_string(index=False))
save_df(prof, "02d_ios_shared_profile")

chains = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE os='ios' AND device_identifier LIKE '________-____-____-____-____________'
  GROUP BY 1 HAVING count(DISTINCT user_id)>=3
),
acc AS (
  SELECT DISTINCT d.device_identifier, d.user_id,
         TRY_CAST(u.created_at AS TIMESTAMP) AS reg,
         (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial
  FROM devices d JOIN multi m USING(device_identifier) JOIN users u ON u.id=d.user_id
)
SELECT device_identifier, count(*) AS n_accounts, count(*) FILTER (trial) AS n_trials,
       min(reg) AS first_reg, max(reg) AS last_reg,
       date_diff('day', min(reg), max(reg)) AS span_days
FROM acc GROUP BY 1 HAVING count(*) FILTER (trial)>=2
ORDER BY n_trials DESC, n_accounts DESC LIMIT 2000
""")
print(f"\n=== iOS IDFV с >=3 аккаунтов и >=2 триалами: {len(chains)} ===")
print(chains.head(15).to_string(index=False))
save_df(chains, "02d_ios_trial_chains")

summ = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE os='ios' AND device_identifier LIKE '________-____-____-____-____________'
  GROUP BY 1 HAVING count(DISTINCT user_id)>=3
),
acc AS (
  SELECT DISTINCT d.device_identifier, d.user_id,
         (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial
  FROM devices d JOIN multi m USING(device_identifier) JOIN users u ON u.id=d.user_id
),
per_dev AS (
  SELECT device_identifier, count(*) AS n_acc, count(*) FILTER (trial) AS n_trial
  FROM acc GROUP BY 1
)
SELECT count(*) AS devices_3plus_acc,
       count(*) FILTER (n_trial>=2) AS devices_2plus_trials,
       count(*) FILTER (n_trial>=3) AS devices_3plus_trials,
       sum(n_trial) FILTER (n_trial>=2) AS trials_in_chains,
       sum(n_acc) AS accounts_in_chains
FROM per_dev
""")
print("\n=== сводка iOS-цепочек ===")
print(summ.to_string(index=False))
save_df(summ, "02d_ios_chain_summary")

# интервалы между регистрациями в цепочках (признак конвейера)
gaps = q("""
WITH multi AS (
  SELECT device_identifier FROM devices
  WHERE os='ios' AND device_identifier LIKE '________-____-____-____-____________'
  GROUP BY 1 HAVING count(DISTINCT user_id)>=3
),
acc AS (
  SELECT DISTINCT d.device_identifier, d.user_id, TRY_CAST(u.created_at AS TIMESTAMP) AS reg,
         (u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%') AS trial
  FROM devices d JOIN multi m USING(device_identifier) JOIN users u ON u.id=d.user_id
  WHERE u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%'
),
ordered AS (
  SELECT device_identifier, reg,
         lag(reg) OVER (PARTITION BY device_identifier ORDER BY reg) AS prev_reg
  FROM acc
)
SELECT count(*) AS trial_pairs,
       median(date_diff('hour', prev_reg, reg)) AS median_gap_hours,
       quantile_cont(date_diff('hour', prev_reg, reg),0.25) AS p25_hours,
       count(*) FILTER (date_diff('hour', prev_reg, reg) <= 24) AS pairs_within_24h,
       count(*) FILTER (date_diff('hour', prev_reg, reg) BETWEEN 48 AND 120) AS pairs_2_5_days
FROM ordered WHERE prev_reg IS NOT NULL
""")
print("\n=== интервалы между триал-регистрациями на одном IDFV ===")
print(gaps.to_string(index=False))
save_df(gaps, "02d_ios_trial_gaps")

con.close()