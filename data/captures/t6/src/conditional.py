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
