def core_dataframe(tables):
    orders = tables['orders']
    lineitem = tables['lineitem']
    valid = orders.filter(F.col('o_orderstatus') == 'F')
    joined = valid.join(lineitem, F.col('o_orderkey') == F.col('l_orderkey'))
    core = joined.groupBy('o_orderpriority').agg(F.sum(F.col('l_extendedprice') * (1 - F.col('l_discount'))).alias('total'), F.count('*').alias('line_count'))
    return core
