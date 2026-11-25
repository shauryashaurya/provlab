def core_polars(pl, paths):
    orders = pl.scan_parquet(paths['orders'])
    lineitem = pl.scan_parquet(paths['lineitem'])
    valid = orders.filter(pl.col('o_orderstatus') == 'F')
    joined = valid.join(lineitem, left_on='o_orderkey', right_on='l_orderkey')
    core = joined.group_by('o_orderpriority').agg((pl.col('l_extendedprice') * (1 - pl.col('l_discount'))).sum().alias('total'), pl.len().alias('line_count'))
    return core
