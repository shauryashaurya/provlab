# Baseline and candidate pipelines for tier 7, written for this tutorial and run on generated TPC-H tables
from decimal import Decimal
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType


def in_1995():
    return F.col('o_orderdate').between('1995-01-01', '1995-12-31')


@F.udf(returnType=DoubleType())
def net_price(price, discount):
    if price is None or discount is None:
        return None
    return float(price * (Decimal(1) - discount))


def pushdown_valid_base(t):
    return t['lineitem'].join(t['orders'], F.col('l_orderkey') == F.col('o_orderkey')).filter(in_1995()).groupBy('o_orderpriority').agg(F.sum('l_extendedprice').alias('revenue'))


def pushdown_valid_cand(t):
    return t['lineitem'].join(t['orders'].filter(in_1995()), F.col('l_orderkey') == F.col('o_orderkey')).groupBy('o_orderpriority').agg(F.sum('l_extendedprice').alias('revenue'))


def pushdown_invalid_base(t):
    return t['customer'].join(t['orders'], F.col('c_custkey') == F.col('o_custkey'), 'left').filter(F.col('o_orderkey').isNull()).groupBy('c_mktsegment').agg(F.count('*').alias('customers'))


def pushdown_invalid_cand(t):
    return t['customer'].join(t['orders'].filter(F.col('o_orderkey').isNull()), F.col('c_custkey') == F.col('o_custkey'), 'left').groupBy('c_mktsegment').agg(F.count('*').alias('customers'))


def repartition_base(t):
    return t['lineitem'].repartition(64).groupBy('l_suppkey').agg(F.sum('l_quantity').alias('qty'))


def repartition_cand(t):
    return t['lineitem'].groupBy('l_suppkey').agg(F.sum('l_quantity').alias('qty'))


def repeated_scan_base(t):
    keys = ['l_returnflag', 'l_linestatus']
    live = t['lineitem'].filter(F.col('l_shipdate') <= '1998-09-02')
    return live.groupBy(keys).agg(F.sum('l_quantity').alias('qty')).join(live.groupBy(keys).agg(F.sum('l_extendedprice').alias('price')), keys)


def repeated_scan_cand(t):
    live = t['lineitem'].filter(F.col('l_shipdate') <= '1998-09-02')
    return live.groupBy('l_returnflag', 'l_linestatus').agg(F.sum('l_quantity').alias('qty'), F.sum('l_extendedprice').alias('price'))


def join_strategy_base(t):
    return t['orders'].join(t['customer'], F.col('o_custkey') == F.col('c_custkey')).groupBy('c_mktsegment').agg(F.sum('o_totalprice').alias('total'))


def join_strategy_cand(t):
    return t['orders'].join(F.broadcast(t['customer']), F.col('o_custkey') == F.col('c_custkey')).groupBy('c_mktsegment').agg(F.sum('o_totalprice').alias('total'))


def _hash_work(df):
    return df.withColumn('h', F.length(F.sha2(F.repeat('o_comment', 40), 512))).groupBy('o_orderstatus').agg(F.sum('h').alias('hashed'))


def skew_base(t):
    return _hash_work(t['orders'].repartition(8, 'o_orderstatus'))


def skew_cand(t):
    return _hash_work(t['orders'].repartition(8, 'o_orderkey'))


def udf_base(t):
    return t['lineitem'].groupBy('l_returnflag').agg(F.sum(net_price('l_extendedprice', 'l_discount')).alias('net'))


def udf_cand(t):
    return t['lineitem'].groupBy('l_returnflag').agg(F.sum(F.col('l_extendedprice') * (F.lit(1) - F.col('l_discount'))).alias('net'))


# tolerance is declared before running: only the UDF rewrite changes numeric type on purpose
SCENARIOS = [
    {'id': 'pushdown_valid', 'rule': 'push_filter_before_join', 'base': pushdown_valid_base, 'cand': pushdown_valid_cand, 'tolerance': 0},
    {'id': 'pushdown_invalid', 'rule': 'push_filter_before_join', 'base': pushdown_invalid_base, 'cand': pushdown_invalid_cand, 'tolerance': 0},
    {'id': 'repartition', 'rule': 'remove_redundant_exchange', 'base': repartition_base, 'cand': repartition_cand, 'tolerance': 0},
    {'id': 'repeated_scan', 'rule': 'merge_aggregates_over_same_input', 'base': repeated_scan_base, 'cand': repeated_scan_cand, 'tolerance': 0},
    {'id': 'join_strategy', 'rule': 'broadcast_small_join_side', 'base': join_strategy_base, 'cand': join_strategy_cand, 'tolerance': 0},
    {'id': 'skew', 'rule': 'repartition_on_high_cardinality_key', 'base': skew_base, 'cand': skew_cand, 'tolerance': 0},
    {'id': 'udf', 'rule': 'replace_row_udf_with_expression', 'base': udf_base, 'cand': udf_cand, 'tolerance': 0.01},
]


# two pipelines written differently, compared by Spark itself rather than by their source text
def redundancy_pairs(t):
    l = t['lineitem']
    big = F.col('l_quantity') > 45
    a = l.filter(big).select('l_orderkey', 'l_extendedprice')
    same = l.select('l_orderkey', 'l_extendedprice', 'l_quantity').filter(big).select('l_orderkey', 'l_extendedprice')
    other = l.filter(F.col('l_quantity') > 44).select('l_orderkey', 'l_extendedprice')
    return [('reordered_projection', a, same), ('different_threshold', a, other)]
