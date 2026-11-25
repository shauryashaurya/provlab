# Spark SQL
SELECT o_orderpriority, SUM(l_extendedprice * (1 - l_discount)) AS total, COUNT(*) AS line_count
FROM orders JOIN lineitem ON o_orderkey = l_orderkey
WHERE o_orderstatus = 'F'
GROUP BY o_orderpriority
