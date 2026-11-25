# Revenue pipeline for tiers 5 and 6, following the shape of section 7 of the design document, on generated TPC-H tables
from pyspark.sql import functions as F
from pyspark.sql.types import StringType


@F.udf(returnType=StringType())
def size_band(quantity):
    if quantity is None:
        return None
    return 'bulk' if quantity >= 30 else 'regular'


def revenue_v1(tables):
    orders = tables['orders']
    lineitem = tables['lineitem']
    customer = tables['customer']
    valid = orders.filter(F.col('o_orderstatus') == 'F')
    lines = lineitem.withColumn('net', F.col('l_extendedprice').cast('float') * (1 - F.col('l_discount').cast('float')))
    joined = valid.join(lines, F.col('o_orderkey') == F.col('l_orderkey'))
    joined = joined.join(customer, F.col('o_custkey') == F.col('c_custkey'))
    joined = joined.withColumn('band', size_band(F.col('l_quantity')))
    revenue = joined.groupBy('c_mktsegment', 'band').agg(F.sum('net').alias('total'), F.count('*').alias('line_count'), F.countDistinct('o_orderkey').alias('order_count'))
    ranked = revenue.orderBy(F.col('total').desc())
    return ranked


def revenue_v2(tables):
    orders = tables['orders']
    lineitem = tables['lineitem']
    customer = tables['customer']
    valid = orders.filter(F.col('o_orderstatus').isin('F', 'P'))
    lines = lineitem.withColumn('net', F.col('l_extendedprice').cast('float') * (1 - F.col('l_discount').cast('float')))
    joined = valid.join(lines, F.col('o_orderkey') == F.col('l_orderkey'))
    joined = joined.join(customer, F.col('o_custkey') == F.col('c_custkey'))
    joined = joined.withColumn('band', size_band(F.col('l_quantity')))
    revenue = joined.groupBy('c_mktsegment', 'band').agg(F.sum('net').alias('total'), F.count('*').alias('line_count'), F.countDistinct('o_orderkey').alias('order_count'))
    ranked = revenue.orderBy(F.col('total').desc())
    return ranked


def revenue_v3(tables):
    orders = tables['orders']
    lineitem = tables['lineitem']
    customer = tables['customer']
    valid = orders.filter(F.col('o_orderstatus') == 'F')
    lines = lineitem.withColumn('net', F.col('l_extendedprice') * (1 - F.col('l_discount')))
    joined = valid.join(lines, F.col('o_orderkey') == F.col('l_orderkey'))
    joined = joined.join(customer, F.col('o_custkey') == F.col('c_custkey'))
    joined = joined.withColumn('band', size_band(F.col('l_quantity')))
    revenue = joined.groupBy('c_mktsegment', 'band').agg(F.sum('net').alias('total'), F.count('*').alias('line_count'), F.countDistinct('o_orderkey').alias('order_count'))
    ranked = revenue.orderBy(F.col('total').desc())
    return ranked


def revenue_conditional(tables, exclude_returns):
    orders = tables['orders']
    lineitem = tables['lineitem']
    valid = orders.filter(F.col('o_orderstatus') == 'F')
    lines = lineitem
    if exclude_returns:
        lines = lines.filter(F.col('l_returnflag') != 'R')
    joined = valid.join(lines, F.col('o_orderkey') == F.col('l_orderkey'))
    revenue = joined.groupBy('o_orderpriority').agg(F.sum(F.col('l_extendedprice') * (1 - F.col('l_discount'))).alias('total'))
    return revenue


def top_customers(tables):
    orders = tables['orders']
    customer = tables['customer']
    open_orders = orders.filter(F.col('o_orderstatus') == 'O')
    joined = open_orders.join(customer, F.col('o_custkey') == F.col('c_custkey'))
    spend = joined.groupBy('c_custkey', 'c_mktsegment').agg(F.sum('o_totalprice').alias('open_value'))
    top = spend.orderBy(F.col('open_value').desc(), F.col('c_custkey')).limit(10)
    return top


def core_dataframe(tables):
    orders = tables['orders']
    lineitem = tables['lineitem']
    valid = orders.filter(F.col('o_orderstatus') == 'F')
    joined = valid.join(lineitem, F.col('o_orderkey') == F.col('l_orderkey'))
    core = joined.groupBy('o_orderpriority').agg(F.sum(F.col('l_extendedprice') * (1 - F.col('l_discount'))).alias('total'), F.count('*').alias('line_count'))
    return core


CORE_SQL = '''
SELECT o_orderpriority, SUM(l_extendedprice * (1 - l_discount)) AS total, COUNT(*) AS line_count
FROM orders JOIN lineitem ON o_orderkey = l_orderkey
WHERE o_orderstatus = 'F'
GROUP BY o_orderpriority
'''


def core_polars(pl, paths):
    orders = pl.scan_parquet(paths['orders'])
    lineitem = pl.scan_parquet(paths['lineitem'])
    valid = orders.filter(pl.col('o_orderstatus') == 'F')
    joined = valid.join(lineitem, left_on='o_orderkey', right_on='l_orderkey')
    core = joined.group_by('o_orderpriority').agg((pl.col('l_extendedprice') * (1 - pl.col('l_discount'))).sum().alias('total'), pl.len().alias('line_count'))
    return core
