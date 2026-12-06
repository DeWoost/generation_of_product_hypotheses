"""06 / H5: реклама как предиктор оплаты.
Сравниваем конверсию free-пользователей, смотревших рекламу, и не смотревших."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()

# когорты регистрации июнь-август 2026 (есть 30+ дней наблюдения)
res = q("""
WITH cohort AS (
  SELECT id AS user_id, TRY_CAST(created_at AS TIMESTAMP) AS reg
  FROM users
  WHERE created_at >= '2026-06-01' AND created_at < '2026-09-01'
    AND email NOT LIKE '%guest.user'
),
ads30 AS (
  SELECT DISTINCT a.user_id
  FROM adv_view_history a JOIN cohort c ON c.user_id=a.user_id
  WHERE TRY_CAST(a.created_at AS TIMESTAMP) < c.reg + INTERVAL 30 DAY
),
paid30 AS (
  SELECT DISTINCT o.user_id
  FROM orders o JOIN cohort c ON c.user_id=o.user_id
  WHERE o.status='paid' AND o.trial='f'
    AND TRY_CAST(o.created_at AS TIMESTAMP) < c.reg + INTERVAL 30 DAY
),
trial30 AS (
  SELECT DISTINCT o.user_id
  FROM orders o JOIN cohort c ON c.user_id=o.user_id
  WHERE o.trial='t' AND TRY_CAST(o.created_at AS TIMESTAMP) < c.reg + INTERVAL 30 DAY
)
SELECT (a.user_id IS NOT NULL) AS watched_ads_30d,
       count(*) AS users,
       count(*) FILTER (p.user_id IS NOT NULL) AS paid_30d,
       round(100.0*count(*) FILTER (p.user_id IS NOT NULL)/count(*),2) AS conv_pct,
       count(*) FILTER (t.user_id IS NOT NULL) AS trial_30d,
       round(100.0*count(*) FILTER (t.user_id IS NOT NULL)/count(*),2) AS trial_pct
FROM cohort c
LEFT JOIN ads30 a ON a.user_id=c.user_id
LEFT JOIN paid30 p ON p.user_id=c.user_id
LEFT JOIN trial30 t ON t.user_id=c.user_id
GROUP BY 1
""")
print("=== конверсия за 30 дней: смотрел рекламу vs нет (не-guest, когорты 06-08.2026) ===")
print(res.to_string(index=False))
save_df(res, "06_ads_vs_conversion")

# интенсивность рекламы и конверсия
res2 = q("""
WITH cohort AS (
  SELECT id AS user_id, TRY_CAST(created_at AS TIMESTAMP) AS reg
  FROM users
  WHERE created_at >= '2026-06-01' AND created_at < '2026-09-01'
    AND email NOT LIKE '%guest.user'
),
ads AS (
  SELECT c.user_id, count(*) AS views
  FROM cohort c JOIN adv_view_history a ON a.user_id=c.user_id
  WHERE TRY_CAST(a.created_at AS TIMESTAMP) < c.reg + INTERVAL 30 DAY
  GROUP BY 1
),
paid30 AS (
  SELECT DISTINCT o.user_id FROM orders o JOIN cohort c ON c.user_id=o.user_id
  WHERE o.status='paid' AND o.trial='f'
    AND TRY_CAST(o.created_at AS TIMESTAMP) < c.reg + INTERVAL 30 DAY
)
SELECT CASE WHEN a.views IS NULL THEN '0' WHEN a.views<=2 THEN '1-2'
            WHEN a.views<=5 THEN '3-5' WHEN a.views<=10 THEN '6-10'
            WHEN a.views<=30 THEN '11-30' ELSE '30+' END AS ads_bucket,
       count(*) AS users,
       count(*) FILTER (p.user_id IS NOT NULL) AS paid,
       round(100.0*count(*) FILTER (p.user_id IS NOT NULL)/count(*),2) AS conv_pct
FROM cohort c LEFT JOIN ads a ON a.user_id=c.user_id
LEFT JOIN paid30 p ON p.user_id=c.user_id
GROUP BY 1 ORDER BY 1
""")
print("\n=== интенсивность рекламы за 30 дней и конверсия ===")
print(res2.to_string(index=False))
save_df(res2, "06_ads_intensity_conversion")

con.close()