"""04 / H2: потребление free-тарифа и реклама для расширения лимита.
Прямого учёта байтов в дампе нет: используем прокси —
частота подключений (connection logs) и просмотры рекламы (adv_view_history)."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


# 0. Структура connection logs: доля записей без subscribe_id
share = q("""
SELECT count(*) AS total,
       count(*) FILTER (subscribe_id IS NULL OR subscribe_id='') AS no_subscribe,
       count(DISTINCT user_id) AS users
FROM user_connection_logs
""")
print("=== connection logs: всего / без subscribe_id ===")
print(share.to_string(index=False))
save_df(share, "04_connlogs_share")

# проверка: записи без subscribe_id принадлежат пользователям без платных подписок?
chk = q("""
WITH paid_users AS (SELECT DISTINCT user_id FROM subscribe)
SELECT (p.user_id IS NOT NULL) AS has_paid_subscribe,
       count(*) AS events
FROM user_connection_logs l
LEFT JOIN paid_users p ON p.user_id = l.user_id
WHERE l.subscribe_id IS NULL OR l.subscribe_id=''
GROUP BY 1
""")
print("\n=== события без subscribe_id: есть ли у пользователя платная подписка ===")
print(chk.to_string(index=False))

# 1. Интенсивность подключений free-пользователей в день (последние 30 дней дампа)
free_daily = q("""
WITH free_events AS (
  SELECT user_id, substr(created_at,1,10) AS day, count(*) AS connects
  FROM user_connection_logs
  WHERE (subscribe_id IS NULL OR subscribe_id='') AND created_at >= '2026-09-01'
  GROUP BY 1,2
)
SELECT count(*) AS user_days, count(DISTINCT user_id) AS users,
       round(avg(connects),1) AS avg_connects,
       median(connects) AS p50,
       quantile_cont(connects,0.75) AS p75,
       quantile_cont(connects,0.90) AS p90,
       quantile_cont(connects,0.95) AS p95,
       quantile_cont(connects,0.99) AS p99,
       max(connects) AS max_connects
FROM free_events
""")
print("\n=== free: подключений в день на пользователя (сентябрь 2026) ===")
print(free_daily.to_string(index=False))
save_df(free_daily, "04_free_connects_per_day")

hist = q("""
WITH free_events AS (
  SELECT user_id, substr(created_at,1,10) AS day, count(*) AS connects
  FROM user_connection_logs
  WHERE (subscribe_id IS NULL OR subscribe_id='') AND created_at >= '2026-09-01'
  GROUP BY 1,2
)
SELECT CASE WHEN connects<=5 THEN '01: 1-5' WHEN connects<=10 THEN '02: 6-10'
            WHEN connects<=20 THEN '03: 11-20' WHEN connects<=50 THEN '04: 21-50'
            WHEN connects<=100 THEN '05: 51-100' WHEN connects<=200 THEN '06: 101-200'
            ELSE '07: 200+' END AS bucket,
       count(*) AS user_days
FROM free_events GROUP BY 1 ORDER BY 1
""")
print("\n=== free: распределение подключений/день ===")
print(hist.to_string(index=False))
save_df(hist, "04_free_connects_hist")

# 2. Реклама: просмотров в день на пользователя (сентябрь 2026)
ads_daily = q("""
WITH a AS (
  SELECT user_id, substr(created_at,1,10) AS day, count(*) AS views
  FROM adv_view_history WHERE created_at >= '2026-09-01'
  GROUP BY 1,2
)
SELECT count(*) AS user_days, count(DISTINCT user_id) AS users,
       round(avg(views),2) AS avg_views, median(views) AS p50,
       quantile_cont(views,0.90) AS p90, quantile_cont(views,0.95) AS p95,
       quantile_cont(views,0.99) AS p99, max(views) AS max_views
FROM a
""")
print("\n=== просмотры рекламы в день на пользователя (сентябрь 2026) ===")
print(ads_daily.to_string(index=False))
save_df(ads_daily, "04_ads_per_day")

ads_hist = q("""
WITH a AS (
  SELECT user_id, substr(created_at,1,10) AS day, count(*) AS views
  FROM adv_view_history WHERE created_at >= '2026-09-01'
  GROUP BY 1,2
)
SELECT views, count(*) AS user_days FROM a GROUP BY 1 ORDER BY 1 LIMIT 40
""")
print("\n=== распределение просмотров рекламы/день ===")
print(ads_hist.to_string(index=False))
save_df(ads_hist, "04_ads_hist")

# 3. Активные free-пользователи: сколько дней в месяц подключаются
active = q("""
WITH free_events AS (
  SELECT user_id, substr(created_at,1,10) AS day
  FROM user_connection_logs
  WHERE (subscribe_id IS NULL OR subscribe_id='') AND created_at >= '2026-09-01'
  GROUP BY 1,2
)
SELECT count(DISTINCT user_id) AS free_active_users_september FROM free_events
""")
print("\n=== активные free в сентябре ===")
print(active.to_string(index=False))

# 4. Реклама среди платящих vs free (просмотры за всё время на пользователя)
ads_seg = q("""
WITH paid AS (SELECT DISTINCT user_id FROM orders WHERE status='paid'),
a AS (SELECT user_id, count(*) AS views FROM adv_view_history GROUP BY 1)
SELECT (p.user_id IS NOT NULL) AS ever_paid,
       count(*) AS users_with_ads, round(avg(a.views),1) AS avg_views_total,
       median(a.views) AS median_views_total
FROM a LEFT JOIN paid p ON p.user_id=a.user_id GROUP BY 1
""")
print("\n=== просмотры рекламы: платящие vs нет (за всё время) ===")
print(ads_seg.to_string(index=False))
save_df(ads_seg, "04_ads_by_payer_status")

con.close()