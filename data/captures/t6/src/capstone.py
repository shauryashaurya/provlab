def top_customers(tables):
    orders = tables['orders']
    customer = tables['customer']
    open_orders = orders.filter(F.col('o_orderstatus') == 'O')
    joined = open_orders.join(customer, F.col('o_custkey') == F.col('c_custkey'))
    spend = joined.groupBy('c_custkey', 'c_mktsegment').agg(F.sum('o_totalprice').alias('open_value'))
    top = spend.orderBy(F.col('open_value').desc(), F.col('c_custkey')).limit(10)
    return top
