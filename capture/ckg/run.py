# Runs the revenue pipeline on Spark and records source, plans, lineage, runtime metrics and comparisons in raw/capture.json
import ast, hashlib, importlib.util, json, os, platform, re, subprocess, sys, time, urllib.request
from decimal import Decimal
from pathlib import Path
import polars as pl
import pyspark
from pyspark.sql import DataFrame, SparkSession, functions as F
from plans import lowering, logical_nodes, output_columns, physical_nodes, short, table_columns, tree

ROOT = Path(__file__).parent.parent.parent
CASE_DIR = ROOT / 'data' / 'cases' / 'revenue_pipeline'
CASE = json.loads((CASE_DIR / 'case.json').read_text(encoding='ascii'))
DATA = Path(sys.argv[1])
OUT = ROOT / 'data' / 'captures' / 't5' / 'raw'
SOURCE = (CASE_DIR / CASE['pipelines']).read_text(encoding='ascii')
spec = importlib.util.spec_from_file_location('pipeline', CASE_DIR / CASE['pipelines'])
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
GEN = str(Path(sys.executable).parent / 'tpchgen-cli')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def ui(path):
    url = f'http://localhost:{CASE["conf"]["spark.ui.port"]}/api/v1/applications/{spark.sparkContext.applicationId}/{path}'
    with urllib.request.urlopen(url) as r:
        return json.load(r)


# statements of a function from its syntax tree, without running it
def statements(name):
    fn = next(n for n in ast.parse(SOURCE).body if isinstance(n, ast.FunctionDef) and n.name == name)
    out, seen = [], {}
    frames = set(a.arg for a in fn.args.args)
    def visit(body, branch):
        for s in body:
            if isinstance(s, ast.If):
                if s.orelse:
                    raise ValueError(f'else is not modeled, line {s.lineno}')
                visit(s.body, ast.unparse(s.test))
            elif isinstance(s, ast.Assign):
                target = s.targets[0].id
                calls = [n.func.attr for n in ast.walk(s.value) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and not (isinstance(n.func.value, ast.Name) and n.func.value.id == 'F')]
                names = [n.id for n in ast.walk(s.value) if isinstance(n, ast.Name)]
                inputs = sorted(set(n for n in names if n in seen))
                base = next((n.value.id for n in ast.walk(s.value) if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == 'tables'), None)
                table = s.value.slice.value if base else None
                seen[target] = seen.get(target, -1) + 1
                out.append({'line': s.lineno, 'target': target, 'version': seen[target], 'methods': list(reversed(calls)), 'inputs': inputs, 'table': table, 'text': SOURCE.splitlines()[s.lineno - 1].strip(), 'branch': branch})
            elif not isinstance(s, ast.Return):
                raise ValueError(f'unsupported statement at line {s.lineno}')
    visit(fn.body, None)
    return {'line': fn.lineno, 'params': sorted(frames), 'statements': out}


# runs a pipeline function and keeps each DataFrame value as it is assigned, with the line that assigned it
def trace(fn, *args):
    frames, code, last, seen = [], fn.__code__, {}, {}
    def snapshot(frame):
        for k, v in frame.f_locals.items():
            if isinstance(v, DataFrame) and seen.get(k) is not v:
                seen[k] = v
                frames.append({'name': k, 'line': last.get('line'), 'df': v})
    def local(frame, event, arg):
        if event in ('line', 'return'):
            snapshot(frame)
            last['line'] = frame.f_lineno
        return local
    def tracer(frame, event, arg):
        return local if frame.f_code is code else None
    sys.settrace(tracer)
    try:
        result = fn(*args)
    finally:
        sys.settrace(None)
    return result, frames


def classes(df):
    return [short(n['class']) for n in json.loads(df._jdf.queryExecution().analyzed().toJSON())]


def node_key(n):
    return (n['kind'], tuple(sorted(k for k in n['keys'] if k is not None)))


# the logical nodes a statement added, identified by kind and expression ids
def new_nodes(df, inputs):
    before = {node_key(n) for x in inputs for n in logical_nodes(x, SOURCES)}
    return [node_key(n) for n in logical_nodes(df, SOURCES) if node_key(n) not in before]


def execute(df, label):
    spark.sparkContext.setLocalProperty('spark.job.description', label)
    start = time.perf_counter()
    rows = df.collect()
    ms = round((time.perf_counter() - start) * 1000, 1)
    spark.sparkContext.setLocalProperty('spark.job.description', None)
    for _ in range(100):
        ex = [x for x in ui('sql?details=true&planDescription=false&length=500') if x.get('description') == label and x.get('status') == 'COMPLETED']
        if ex and any(m for n in ex[-1]['nodes'] for m in n.get('metrics', [])):
            break
        time.sleep(0.1)
    x = ex[-1]
    metrics = [{'nodeId': n['nodeId'], 'name': n['nodeName'], 'metrics': {m['name']: m['value'] for m in n.get('metrics', [])}} for n in x['nodes']]
    jobs = x.get('successJobIds', [])
    stages = sorted({s for j in jobs for s in ui(f'jobs/{j}')['stageIds']})
    shuffle = sum(a['shuffleWriteBytes'] for s in stages for a in ui(f'stages/{s}') if a['status'] == 'COMPLETE')
    return rows, {'ms': ms, 'jobs': len(jobs), 'stages': len(stages), 'shuffleWriteBytes': shuffle, 'operators': metrics}


def row_json(r):
    return {k: str(v) for k, v in r.asDict().items()}


def capture_version(fn_name, label, args=()):
    fn = getattr(P, fn_name)
    result, frames = trace(fn, tables, *args)
    static = statements(fn_name)
    steps, known = [], {}
    by_target = {}
    for f in frames:
        by_target.setdefault(f['name'], []).append(f)
    used = {}
    for s in static['statements']:
        got = by_target.get(s['target'], [])
        idx = used.get(s['target'], 0)
        if idx >= len(got):
            steps.append({**s, 'executed': False})
            continue
        used[s['target']] = idx + 1
        df = got[idx]['df']
        inputs = [known[i] for i in s['inputs'] if i in known]
        spark.sparkContext.setLocalProperty('spark.job.description', f'{label}-count-{s["target"]}-{s["version"]}')
        steps.append({**s, 'executed': True, 'opKeys': new_nodes(df, inputs), 'rows': df.count(), 'columns': len(df.columns)})
        spark.sparkContext.setLocalProperty('spark.job.description', None)
        known[s['target']] = df
    cols, influences = output_columns(result, SOURCES)
    rows, run = execute(result, label + '-run')
    logical, physical = logical_nodes(result, SOURCES), physical_nodes(result)
    for st in steps:
        keys = st.pop('opKeys', [])
        st['logicalIndexes'] = [n['index'] for n in logical if node_key(n) in keys]
        st['logicalOps'] = [logical[i]['kind'] for i in st['logicalIndexes']]
    return {'function': fn_name, 'functionLine': static['line'], 'steps': steps, 'columns': cols, 'influences': influences, 'output': [row_json(r) for r in rows], 'run': run,
            'logical': [{k: n[k] for k in ('index', 'kind', 'table', 'parent', 'udf', 'columns', 'expressions')} for n in logical], 'physical': [{k: n[k] for k in ('index', 'kind', 'parent')} for n in physical], 'lowering': lowering(logical, physical)}, result


def normalized_spark(df):
    t, _ = tree(json.loads(df._jdf.queryExecution().analyzed().toJSON()))
    ops = []
    names = {}
    def collect(x):
        for fl in ('output',):
            for f in x['node'].get(fl, []) or []:
                names[f[0]['exprId']['id']] = f[0]['name']
        for k in x['kids']:
            collect(k)
    collect(t)
    def refs(flat):
        return sorted({names.get(e['exprId']['id'], e['name']) for e in flat if short(e['class']) == 'AttributeReference'})
    def walk(x):
        n = x['node']
        for k in x['kids']:
            walk(k)
        if x['kind'] == 'LogicalRelation':
            ops.append('read:' + ('orders' if any(f[0]['name'] == 'o_orderkey' for f in n['output']) else 'lineitem'))
        elif x['kind'] == 'Filter':
            ops.append('filter:' + ','.join(refs(n['condition'])))
        elif x['kind'] == 'Join':
            ops.append('join:' + ','.join(refs(n['condition'])))
        elif x['kind'] == 'Aggregate':
            keys = sorted(r for g in n['groupingExpressions'] for r in refs(g))
            measures = sorted(r for a in n['aggregateExpressions'] if short(a[0]['class']) == 'Alias' for r in refs(a))
            ops.append('aggregate:' + ','.join(keys) + ':' + ','.join(measures))
    walk(t)
    return sorted(ops)


# reads the unoptimized Polars plan: scans, filter columns, join keys, grouping keys and measure columns
def normalized_polars(plan):
    text = plan.explain(optimized=False)
    cols = lambda x: sorted(set(re.findall(r'col\("([^"]+)"\)', x)))
    ops = ['read:' + m for m in re.findall(r'Parquet SCAN \[[^\]]*?(orders|lineitem)\.parquet\]', text)]
    ops += ['filter:' + ','.join(cols(m)) for m in re.findall(r'^\s*FILTER (.*)$', text, re.M)]
    left, right = re.findall(r'LEFT PLAN ON: \[(.*)\]', text), re.findall(r'RIGHT PLAN ON: \[(.*)\]', text)
    ops += ['join:' + ','.join(sorted(cols(a) + cols(b))) for a, b in zip(left, right)]
    agg = re.search(r'AGGREGATE\[[^\]]*\]\s*\n\s*\[(.*)\] BY \[(.*)\]', text)
    if agg:
        ops.append('aggregate:' + ','.join(cols(agg.group(2))) + ':' + ','.join(cols(agg.group(1))))
    return sorted(ops), text


def core_compare():
    df = P.core_dataframe(tables)
    for name in ('orders', 'lineitem'):
        tables[name].createOrReplaceTempView(name)
    sql = spark.sql(P.CORE_SQL)
    plan = P.core_polars(pl, {x: str(DATA / f'{x}.parquet') for x in ('orders', 'lineitem')})
    frame = plan.collect()
    ops_polars, text = normalized_polars(plan)
    # the normalizer must tell a different query apart
    other = plan_other = pl.scan_parquet(str(DATA / 'orders.parquet')).filter(pl.col('o_custkey') > 5).join(pl.scan_parquet(str(DATA / 'lineitem.parquet')), left_on='o_custkey', right_on='l_partkey').group_by('o_orderstatus').agg(pl.col('l_quantity').max().alias('total'))
    if normalized_polars(other)[0] == ops_polars:
        raise RuntimeError('the Polars normalizer cannot distinguish a different query')
    canon = lambda rows: sorted((str(a), Decimal(str(b)).normalize(), int(c)) for a, b, c in rows)
    rdf = canon([(r['o_orderpriority'], r['total'], r['line_count']) for r in df.collect()])
    rsql = canon([(r['o_orderpriority'], r['total'], r['line_count']) for r in sql.collect()])
    rpl = canon(frame.select('o_orderpriority', 'total', 'line_count').rows())
    per_group = [{'group': x[0], 'spark': str(x[1]), 'polars': str(y[1]), 'absDiff': str(abs(x[1] - y[1]))} for x, y in zip(rdf, rpl)]
    types = {'spark': next(f.dataType.simpleString() for f in df.schema.fields if f.name == 'total'), 'polars': str(frame.schema['total'])}
    return {'perGroup': per_group, 'totalTypes': types, 'maxAbsDiffPolars': str(max(Decimal(g['absDiff']) for g in per_group)), 'linesEqualPolars': [x[2] for x in rdf] == [y[2] for y in rpl], 'engines': {'spark_dataframe': {'ops': normalized_spark(df), 'version': pyspark.__version__}, 'spark_sql': {'ops': normalized_spark(sql), 'version': pyspark.__version__}, 'polars': {'ops': ops_polars, 'version': pl.__version__, 'plan': text.replace(str(DATA).replace('\\', '/'), 'DATA').replace(str(DATA), 'DATA')}},
            'sameSemantics': df.sameSemantics(sql), 'dfEqualsSql': rdf == rsql, 'dfEqualsPolars': rdf == rpl, 'groups': len(rdf), 'output': [[a, str(b), c] for a, b, c in rdf]}


def float_vs_decimal(v1, v3):
    key = lambda r: (r['c_mktsegment'], r['band'])
    a, b = {key(r): r for r in v1}, {key(r): r for r in v3}
    diffs = [{'segment': k[0], 'band': k[1], 'floatTotal': a[k]['total'], 'decimalTotal': b[k]['total'], 'absDiff': str(abs(Decimal(a[k]['total']) - Decimal(b[k]['total']))), 'lineCountSame': a[k]['line_count'] == b[k]['line_count'], 'orderCountSame': a[k]['order_count'] == b[k]['order_count']} for k in sorted(a)]
    order_a, order_b = [key(r) for r in v1], [key(r) for r in v3]
    return {'groups': diffs, 'rankingSame': order_a == order_b, 'maxAbsDiff': str(max(Decimal(d['absDiff']) for d in diffs)), 'groupsDiffering': sum(Decimal(d['absDiff']) != 0 for d in diffs)}


# recomputes one output value from the input tables with an independent SQL query
def audit_value(v3):
    row = max(v3, key=lambda r: Decimal(r['total']))
    for name in ('orders', 'lineitem', 'customer'):
        tables[name].createOrReplaceTempView(name)
    band = "CASE WHEN l_quantity >= 30 THEN 'bulk' ELSE 'regular' END"
    q = f"""SELECT SUM(l_extendedprice * (1 - l_discount)) AS total, COUNT(*) AS line_count, COUNT(DISTINCT o_orderkey) AS order_count, COUNT(DISTINCT c_custkey) AS customers
    FROM orders JOIN lineitem ON o_orderkey = l_orderkey JOIN customer ON o_custkey = c_custkey
    WHERE o_orderstatus = 'F' AND c_mktsegment = '{row['c_mktsegment']}' AND {band} = '{row['band']}'"""
    r = spark.sql(q).collect()[0]
    return {'segment': row['c_mktsegment'], 'band': row['band'], 'reported': row['total'], 'recomputed': str(r['total']), 'matches': Decimal(row['total']) == r['total'], 'lines': r['line_count'], 'orders': r['order_count'], 'customers': r['customers'], 'reportedLines': row['line_count'], 'reportedOrders': row['order_count']}


def join_fanout():
    valid = tables['orders'].filter(F.col('o_orderstatus') == 'F')
    joined = valid.join(tables['lineitem'], F.col('o_orderkey') == F.col('l_orderkey'))
    n_orders, n_join = valid.count(), joined.count()
    wrong = joined.groupBy('o_orderpriority').agg(F.sum('o_totalprice').alias('x')).agg(F.sum('x')).collect()[0][0]
    right = valid.agg(F.sum('o_totalprice')).collect()[0][0]
    return {'orders': n_orders, 'joinedRows': n_join, 'sumOverJoined': str(wrong), 'sumOverOrders': str(right)}


def meaning_gap():
    joined = tables['orders'].filter(F.col('o_orderstatus') == 'F').join(tables['lineitem'], F.col('o_orderkey') == F.col('l_orderkey'))
    net = F.col('l_extendedprice') * (1 - F.col('l_discount'))
    total = joined.agg(F.sum(net)).collect()[0][0]
    returned = joined.filter(F.col('l_returnflag') == 'R').agg(F.sum(net), F.count('*')).collect()[0]
    return {'includedTotal': str(total), 'returnedTotal': str(returned[0]), 'returnedLines': returned[1], 'returnedPercent': str(round(returned[0] / total * 100, 2))}


os.environ['PYSPARK_PYTHON'] = sys.executable
os.environ['PYSPARK_DRIVER_PYTHON'] = sys.executable
b = SparkSession.builder.master('local[8]').appName('provlab-ckg')
for k, v in CASE['conf'].items():
    b = b.config(k, v)
spark = b.getOrCreate()
spark.sparkContext.setLogLevel('ERROR')
TABLES = CASE['data']['tables']
tables = {x: spark.read.parquet(str(DATA / f'{x}.parquet')) for x in TABLES}
SOURCES = {}
for x in TABLES:
    SOURCES.update(table_columns(tables[x], x))

out = {'manifest': {'spark': pyspark.__version__, 'polars': pl.__version__, 'python': platform.python_version(), 'java': spark.sparkContext._jvm.java.lang.System.getProperty('java.version'),
                    'generator': 'tpchgen-cli ' + subprocess.run([GEN, '--version'], capture_output=True, text=True).stdout.split()[-1], 'scaleFactor': CASE['data']['scaleFactor'], 'master': 'local[8]', 'conf': CASE['conf'],
                    'inputs': {x: {'sha256': sha(DATA / f'{x}.parquet'), 'rows': tables[x].count(), 'columns': {f.name: f.dataType.simpleString() for f in tables[x].schema.fields}} for x in TABLES},
                    'code': {'pipeline.py': sha(CASE_DIR / CASE['pipelines']), 'run.py': sha(Path(__file__)), 'plans.py': sha(Path(__file__).parent / 'plans.py')}}, 'versions': {}}
for v in CASE['versions']:
    print('running', v['id'], flush=True)
    out['versions'][v['id']], _ = capture_version(v['function'], v['id'])
print('running capstone', flush=True)
out['capstone'], _ = capture_version(CASE['capstone']['function'], 'cap')
print('running conditional', flush=True)
c = CASE['conditional']
out['conditional'], _ = capture_version(c['function'], 'cond', (c['observedValue'],))
print('comparing engines', flush=True)
out['engines'] = core_compare()
out['impact'] = float_vs_decimal(out['versions']['v1']['output'], out['versions']['v3']['output'])
out['audit'] = audit_value(out['versions']['v3']['output'])
out['fanout'] = join_fanout()
out['meaning'] = meaning_gap()
OUT.mkdir(parents=True, exist_ok=True)
(OUT / 'capture.json').write_text(json.dumps(out, indent=1), encoding='ascii')
spark.stop()
print('done')
