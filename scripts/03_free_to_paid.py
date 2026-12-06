"""03 / H3: путь free -> trial -> paid.
Сколько времени до покупки, всегда ли после триала, сколько покупают без триала."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


# базовая таблица: регистрация, триал, первая оплата
base = """
CREATE OR REPLACE TEMP TABLE user_path AS
WITH paid AS (
  SELECT user_id, min(TRY_CAST(created_at AS TIMESTAMP)) AS first_paid
  FROM orders WHERE status='paid' AND trial='f' GROUP BY 1
),
trial_ord AS (
  SELECT user_id, min(TRY_CAST(created_at AS TIMESTAMP)) AS first_trial_order
  FROM orders WHERE trial='t' GROUP BY 1
)
SELECT u.id AS user_id,
       TRY_CAST(u.created_at AS TIMESTAMP) AS reg,
       CASE WHEN u.trial_used_at IS NOT NULL AND u.trial_used_at NOT LIKE '1970%'
            THEN TRY_CAST(u.trial_used_at AS TIMESTAMP) END AS trial_used,
       t.first_trial_order, p.first_paid,
       (u.deleted_at IS NOT NULL AND u.deleted_at NOT LIKE '1970%') AS deleted
FROM users u
LEFT JOIN paid p ON p.user_id = u.id
LEFT JOIN trial_ord t ON t.user_id = u.id
"""
con.execute(base)

seg = q("""
SELECT CASE
         WHEN first_paid IS NOT NULL AND coalesce(trial_used, first_trial_order) IS NOT NULL THEN 'paid_after_trial'
         WHEN first_paid IS NOT NULL THEN 'paid_without_trial'
         WHEN coalesce(trial_used, first_trial_order) IS NOT NULL THEN 'trial_no_paid'
         ELSE 'free_only'
       END AS segment,
       count(*) AS users,
       round(100.0*count(*)/sum(count(*)) OVER (), 2) AS pct
FROM user_path GROUP BY 1 ORDER BY users DESC
""")
print("=== сегменты пользователей ===")
print(seg.to_string(index=False))
save_df(seg, "03_user_segments")

# время регистрация -> первая оплата
lag = q("""
SELECT date_diff('day', reg, first_paid) AS days_to_paid, count(*) AS users
FROM user_path WHERE first_paid IS NOT NULL AND first_paid >= reg
GROUP BY 1 ORDER BY 1
""")
save_df(lag, "03_days_to_paid_hist")
stats = q("""
SELECT count(*) AS payers,
       round(avg(date_diff('day', reg, first_paid)),1) AS avg_days,
       median(date_diff('day', reg, first_paid)) AS median_days,
       quantile_cont(date_diff('day', reg, first_paid), 0.25) AS p25,
       quantile_cont(date_diff('day', reg, first_paid), 0.75) AS p75,
       quantile_cont(date_diff('day', reg, first_paid), 0.90) AS p90,
       count(*) FILTER (date_diff('day', reg, first_paid) <= 1) AS within_1d,
       count(*) FILTER (date_diff('day', reg, first_paid) <= 7) AS within_7d,
       count(*) FILTER (date_diff('day', reg, first_paid) <= 30) AS within_30d
FROM user_path WHERE first_paid IS NOT NULL AND first_paid >= reg
""")
print("\n=== дни от регистрации до первой оплаты ===")
print(stats.to_string(index=False))
save_df(stats, "03_days_to_paid_stats")

# время триал -> оплата
tl = q("""
SELECT count(*) AS payers_after_trial,
       round(avg(date_diff('day', coalesce(trial_used, first_trial_order), first_paid)),1) AS avg_days,
       median(date_diff('day', coalesce(trial_used, first_trial_order), first_paid)) AS median_days,
       count(*) FILTER (date_diff('day', coalesce(trial_used, first_trial_order), first_paid) <= 3) AS within_3d,
       count(*) FILTER (date_diff('day', coalesce(trial_used, first_trial_order), first_paid) <= 7) AS within_7d
FROM user_path
WHERE first_paid IS NOT NULL AND coalesce(trial_used, first_trial_order) IS NOT NULL
  AND first_paid >= coalesce(trial_used, first_trial_order)
""")
print("\n=== дни от триала до оплаты ===")
print(tl.to_string(index=False))
save_df(tl, "03_trial_to_paid_stats")

# конверсия по когортам регистрации
coh = q("""
SELECT substr(CAST(reg AS VARCHAR),1,7) AS cohort,
       count(*) AS users,
       count(*) FILTER (coalesce(trial_used, first_trial_order) IS NOT NULL) AS trial_users,
       count(*) FILTER (first_paid IS NOT NULL) AS payers,
       round(100.0*count(*) FILTER (first_paid IS NOT NULL)/count(*),2) AS conv_pct,
       round(100.0*count(*) FILTER (first_paid IS NOT NULL AND coalesce(trial_used, first_trial_order) IS NULL)
             / nullif(count(*) FILTER (first_paid IS NOT NULL),0),1) AS payers_without_trial_pct
FROM user_path GROUP BY 1 ORDER BY 1
""")
print("\n=== когорты регистрации: триал и конверсия в оплату ===")
print(coh.to_string(index=False))
save_df(coh, "03_cohort_conversion")

# какой тариф покупают первым
first_prod = q("""
WITH fp AS (
  SELECT user_id, arg_min(product_id, TRY_CAST(created_at AS TIMESTAMP)) AS first_product
  FROM orders WHERE status='paid' AND trial='f' GROUP BY 1
)
SELECT fp.first_product, p.name, count(*) AS users
FROM fp JOIN product p ON p.id = fp.first_product
GROUP BY 1,2 ORDER BY users DESC
""")
print("\n=== первый купленный тариф ===")
print(first_prod.to_string(index=False))
save_df(first_prod, "03_first_paid_product")

con.close()