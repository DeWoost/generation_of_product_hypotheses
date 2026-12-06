"""01: обзор данных — каталог тарифов, пользователи, заказы, подписки, метрики."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


print("=== product ===")
print(q("SELECT id, name, amount, currency, limit_id FROM product ORDER BY id").to_string(index=False))
print("\n=== product_periods ===")
print(q("SELECT * FROM product_periods ORDER BY id").to_string(index=False))
print("\n=== product_trial ===")
print(q("SELECT * FROM product_trial").to_string(index=False))
print("\n=== payment_providers ===")
print(q("SELECT * FROM payment_providers").to_string(index=False))

users = q("""
SELECT count(*) AS total,
       count(*) FILTER (deleted_at IS NOT NULL AND deleted_at NOT LIKE '1970%') AS deleted,
       count(*) FILTER (trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%') AS trial_used,
       count(*) FILTER (is_was_guest='t') AS was_guest,
       count(*) FILTER (is_verified='t') AS verified,
       count(*) FILTER (referrer_user_id IS NOT NULL) AS referred,
       min(created_at) AS first_reg, max(created_at) AS last_reg
FROM users
""")
print("\n=== users summary ===")
print(users.to_string(index=False))
save_df(users, "01_users_summary")

regs = q("""
SELECT substr(created_at,1,7) AS month, count(*) AS registrations,
       count(*) FILTER (trial_used_at IS NOT NULL AND trial_used_at NOT LIKE '1970%') AS trial_used
FROM users GROUP BY 1 ORDER BY 1
""")
print("\n=== registrations by month ===")
print(regs.to_string(index=False))
save_df(regs, "01_registrations_by_month")

orders = q("""
SELECT status, trial, pre_payment, count(*) AS n, count(DISTINCT user_id) AS users
FROM orders GROUP BY 1,2,3 ORDER BY n DESC
""")
print("\n=== orders by status/trial/pre_payment ===")
print(orders.to_string(index=False))
save_df(orders, "01_orders_status")

ord_prod = q("""
SELECT o.product_id, p.name, o.status, count(*) AS n
FROM orders o LEFT JOIN product p ON p.id=o.product_id
GROUP BY 1,2,3 ORDER BY 1,3
""")
print("\n=== orders by product/status ===")
print(ord_prod.to_string(index=False))
save_df(ord_prod, "01_orders_by_product")

subs = q("""
SELECT s.product_id, p.name, count(*) AS n, count(DISTINCT s.user_id) AS users,
       count(*) FILTER (s.disabled_at IS NOT NULL) AS disabled
FROM subscribe s LEFT JOIN product p ON p.id=s.product_id
GROUP BY 1,2 ORDER BY 1
""")
print("\n=== subscribe by product ===")
print(subs.to_string(index=False))
save_df(subs, "01_subscribe_by_product")

blocks = q("SELECT block_reason, type, count(*) AS n, count(DISTINCT user_id) AS users FROM user_blocks GROUP BY 1,2 ORDER BY n DESC")
print("\n=== user_blocks ===")
print(blocks.to_string(index=False))
save_df(blocks, "01_user_blocks")

metrics = q("""
SELECT metric_name, max(ended_at) AS last_window,
       arg_max(value, ended_at) AS last_value
FROM metric_values WHERE status='ok' GROUP BY 1 ORDER BY 1
""")
print("\n=== metric_values (latest) ===")
print(metrics.to_string(index=False))
save_df(metrics, "01_metrics_latest")

con.close()