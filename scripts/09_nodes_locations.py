"""09 / H8: нагрузка на ноды/локации и поведение выбора серверов."""
from common import connect, save_df

con = connect(read_only=True)


def q(sql):
    return con.execute(sql).df()


loc = q("""
SELECT l.name AS location, l.country_code,
       count(*) AS connects_sept,
       count(DISTINCT c.user_id) AS users,
       count(*) FILTER (c.subscribe_id IS NULL OR c.subscribe_id='') AS free_connects,
       round(100.0*count(*) FILTER (c.subscribe_id IS NULL OR c.subscribe_id='')/count(*),1) AS free_pct
FROM user_connection_logs c
JOIN nodes n ON n.id=c.node_id
JOIN locations l ON l.id=n.location_id
WHERE c.created_at >= '2026-09-01'
GROUP BY 1,2 ORDER BY connects_sept DESC LIMIT 30
""")
print("=== топ-30 локаций по подключениям (сентябрь 2026) ===")
print(loc.to_string(index=False))
save_df(loc, "09_locations_load")

nodes = q("""
SELECT n.free_pool, count(*) AS nodes,
       (SELECT count(*) FROM user_connection_logs c WHERE c.node_id IN (SELECT id FROM nodes n2 WHERE n2.free_pool=n.free_pool) AND c.created_at>='2026-09-01') AS connects_sept
FROM nodes n GROUP BY 1
""")
print("\n=== ноды free_pool ===")
print(nodes.to_string(index=False))

saved = q("""
SELECT l.name AS location, count(*) AS saves, count(DISTINCT s.user_id) AS users
FROM save_location s JOIN locations l ON l.id=s.location_id
GROUP BY 1 ORDER BY saves DESC LIMIT 20
""")
print("\n=== топ сохранённых локаций ===")
print(saved.to_string(index=False))
save_df(saved, "09_saved_locations")

# подключения к одной ноде против нескольких: switching behavior
sw = q("""
WITH u AS (
  SELECT user_id, count(DISTINCT node_id) AS n_nodes
  FROM user_connection_logs WHERE created_at >= '2026-09-01'
  GROUP BY 1
)
SELECT CASE WHEN n_nodes=1 THEN '1' WHEN n_nodes<=3 THEN '2-3' WHEN n_nodes<=10 THEN '4-10' ELSE '10+' END AS bucket,
       count(*) AS users
FROM u GROUP BY 1 ORDER BY 1
""")
print("\n=== сколько разных нод использует пользователь за сентябрь ===")
print(sw.to_string(index=False))
save_df(sw, "09_node_switching")

con.close()