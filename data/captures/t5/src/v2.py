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
