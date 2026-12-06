"""10: дополнительные срезы — guest-конверсия, реклама vs интенсивность подключений."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


g = q("""
WITH paid AS (SELECT DISTINCT user_id FROM orders WHERE status='paid')
SELECT (u.email LIKE '%guest.user') AS is_guest, count(*) AS users,
       count(*) FILTER (p.user_id IS NOT NULL) AS payers,
       round(100.0*count(*) FILTER (p.user_id IS NOT NULL)/count(*),3) AS conv_pct
FROM users u LEFT JOIN paid p ON p.user_id=u.id GROUP BY 1
""")
print("=== конверсия guest vs зарегистрированных ===")
print(g.to_string(index=False))
save_df(g, "10_guest_conversion")

# связь: подключения/день и просмотры рекламы/день (сентябрь, per user-day)
corr = q("""
WITH c AS (
  SELECT user_id, substr(created_at,1,10) AS day, count(*) AS connects
  FROM user_connection_logs
  WHERE (subscribe_id IS NULL OR subscribe_id='') AND created_at >= '2026-09-01'
  GROUP BY 1,2
),
a AS (
  SELECT user_id, substr(created_at,1,10) AS day, count(*) AS views
  FROM adv_view_history WHERE created_at >= '2026-09-01'
  GROUP BY 1,2
)
SELECT CASE WHEN c.connects<=2 THEN '1-2' WHEN c.connects<=5 THEN '3-5'
            WHEN c.connects<=10 THEN '6-10' ELSE '10+' END AS connects_bucket,
       count(*) AS user_days,
       count(*) FILTER (a.views IS NOT NULL) AS days_with_ads,
       round(100.0*count(*) FILTER (a.views IS NOT NULL)/count(*),1) AS pct_days_with_ads,
       round(avg(coalesce(a.views,0)),2) AS avg_views
FROM c LEFT JOIN a ON a.user_id=c.user_id AND a.day=c.day
GROUP BY 1 ORDER BY 1
""")
print("\n=== просмотры рекламы по интенсивности подключений (free, сентябрь) ===")
print(corr.to_string(index=False))
save_df(corr, "10_ads_vs_connects")

# доля активных free, смотрящих рекламу хотя бы раз в сентябре
share = q("""
WITH free_users AS (
  SELECT DISTINCT user_id FROM user_connection_logs
  WHERE (subscribe_id IS NULL OR subscribe_id='') AND created_at >= '2026-09-01'
),
ad_users AS (
  SELECT DISTINCT user_id FROM adv_view_history WHERE created_at >= '2026-09-01'
)
SELECT count(*) AS free_active,
       count(*) FILTER (a.user_id IS NOT NULL) AS with_ads,
       round(100.0*count(*) FILTER (a.user_id IS NOT NULL)/count(*),1) AS pct
FROM free_users f LEFT JOIN ad_users a ON a.user_id=f.user_id
""")
print("\n=== доля активных free, смотрящих рекламу в сентябре ===")
print(share.to_string(index=False))
save_df(share, "10_free_ad_share")

con.close()