"""08 / H7: удержание и продления; эффективность триала с учётом failed-попыток."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


# триал: оплаченные попытки vs проваленные
tr = q("""
WITH t AS (
  SELECT user_id,
         max(CASE WHEN status='paid' THEN 1 ELSE 0 END) AS trial_paid,
         max(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS trial_failed
  FROM orders WHERE trial='t' GROUP BY 1
),
p AS (SELECT DISTINCT user_id FROM orders WHERE status='paid' AND trial='f')
SELECT CASE WHEN t.trial_paid=1 THEN 'trial_paid' ELSE 'trial_failed_only' END AS trial_outcome,
       count(*) AS users,
       count(*) FILTER (p.user_id IS NOT NULL) AS later_paid_full,
       round(100.0*count(*) FILTER (p.user_id IS NOT NULL)/count(*),1) AS conv_pct
FROM t LEFT JOIN p ON p.user_id=t.user_id GROUP BY 1
""")
print("=== исходы триал-попыток и конверсия в полный тариф ===")
print(tr.to_string(index=False))
save_df(tr, "08_trial_outcomes")

# продления: сколько платящих делают 2+ покупки
ren = q("""
WITH po AS (
  SELECT user_id, count(*) AS paid_orders
  FROM orders WHERE status='paid' AND trial='f' GROUP BY 1
)
SELECT CASE WHEN paid_orders=1 THEN '1' WHEN paid_orders=2 THEN '2'
            WHEN paid_orders<=5 THEN '3-5' ELSE '6+' END AS orders_bucket,
       count(*) AS users
FROM po GROUP BY 1 ORDER BY 1
""")
print("\n=== число оплаченных заказов на платящего ===")
print(ren.to_string(index=False))
save_df(ren, "08_repeat_purchases")

# длительность жизни Lite-подписки (первая подписка -> disabled/expired)
life = q("""
WITH s AS (
  SELECT user_id, product_id,
         TRY_CAST(created_at AS TIMESTAMP) AS start,
         TRY_CAST(coalesce(nullif(disabled_at,''), expired_time) AS TIMESTAMP) AS finish
  FROM subscribe WHERE product_id=5
)
SELECT count(*) AS subs,
       median(date_diff('day', start, finish)) AS median_life_days,
       quantile_cont(date_diff('day', start, finish),0.25) AS p25,
       quantile_cont(date_diff('day', start, finish),0.75) AS p75,
       count(*) FILTER (date_diff('day', start, finish) <= 35) AS life_le_35d
FROM s WHERE finish IS NOT NULL AND finish > start
""")
print("\n=== длительность жизни Lite-подписки, дней ===")
print(life.to_string(index=False))
save_df(life, "08_lite_subscription_life")

# динамика MRR/оттока из metric_values
mv = q("""
SELECT metric_name, substr(ended_at,1,7) AS month, round(avg(TRY_CAST(value AS DOUBLE)),2) AS avg_value
FROM metric_values
WHERE metric_name IN ('mrr','user_churn_rate_monthly','retention_rate_monthly','arppu') AND status='ok'
GROUP BY 1,2 ORDER BY 1,2
""")
print("\n=== метрики по месяцам (из metric_values) ===")
print(mv.to_string(index=False))
save_df(mv, "08_metrics_monthly")

con.close()