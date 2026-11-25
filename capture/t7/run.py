# Generates TPC-H, runs every baseline and candidate on Spark, writes measured results to results.json
import hashlib, json, os, platform, re, statistics, subprocess, sys, time, urllib.request
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from pyspark.sql import SparkSession, functions as F
import pyspark

HERE = Path(__file__).parent
CASE_DIR = HERE.parent.parent / 'data' / 'cases' / 't7_spark'
CASE = json.loads((CASE_DIR / 'case.json').read_text(encoding='ascii'))
sys.path.insert(0, str(CASE_DIR))
from scenarios import SCENARIOS, redundancy_pairs
DATA = Path(sys.argv[1])
SCALE = CASE['data']['scaleFactor']
ROUNDS = CASE['rounds']
TABLES = CASE['data']['tables']
CONF = CASE['isolatedConf']
DEFAULTS = CASE['defaultConf']
GEN = str(Path(sys.executable).parent / 'tpchgen-cli')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def ui(spark, path):
    url = f'http://localhost:4051/api/v1/applications/{spark.sparkContext.applicationId}/{path}'
    with urllib.request.urlopen(url) as r:
        return json.load(r)


def shuffle_bytes(spark, group):
    ids = spark.sparkContext.statusTracker().getJobIdsForGroup(group)
    for _ in range(100):
        jobs = [j for j in ui(spark, 'jobs') if j['jobId'] in ids]
        stages = [s for j in jobs for sid in j['stageIds'] for s in ui(spark, f'stages/{sid}')]
        done = [s for s in stages if s['status'] == 'COMPLETE']
        if len(jobs) == len(ids) and all(j['status'] == 'SUCCEEDED' for j in jobs) and done and all(s['status'] in ('COMPLETE', 'SKIPPED') for s in stages):
            return sum(s['shuffleWriteBytes'] for s in done)
        time.sleep(0.1)
    raise RuntimeError('stage metrics did not arrive for ' + group)


def execute(spark, df, group):
    spark.sparkContext.setJobGroup(group, group)
    start = time.perf_counter()
    df.write.format('noop').mode('overwrite').save()
    ms = (time.perf_counter() - start) * 1000
    return round(ms, 1), shuffle_bytes(spark, group)


def plan_of(df):
    # an adaptive plan prints its final and initial trees; only the final one ran
    text = df._jdf.queryExecution().executedPlan().toString().split('== Initial Plan ==')[0]
    return {'text': re.sub(r'#\d+L?|\[plan_id=\d+\]', '', text), 'exchanges': len(re.findall(r'Exchange', text)), 'scans': len(re.findall(r'FileScan|Scan parquet', text)), 'sortMerge': len(re.findall(r'SortMergeJoin', text)), 'broadcastHash': len(re.findall(r'BroadcastHashJoin', text)), 'pythonEval': len(re.findall(r'(Arrow|Batch)EvalPython', text))}


def rows_of(df):
    cols = sorted(df.columns)
    return sorted(([str(r[c]) for c in cols] for r in df.select(*cols).collect()))


def compare(a, b, tolerance):
    if len(a) != len(b):
        return {'exact': False, 'withinTolerance': False, 'maxAbsDiff': None}
    exact = a == b
    worst = Decimal(0)
    with localcontext() as ctx:
        ctx.prec = 60
        for ra, rb in zip(a, b):
            for x, y in zip(ra, rb):
                if x != y:
                    try:
                        worst = max(worst, abs(Decimal(x) - Decimal(y)))
                    except InvalidOperation:
                        return {'exact': False, 'withinTolerance': False, 'maxAbsDiff': None}
    return {'exact': exact, 'withinTolerance': worst <= Decimal(str(tolerance)), 'maxAbsDiff': round(float(worst), 6)}


# outputs must match, the plan must change, the slowest candidate run must beat the fastest baseline run; a type change needs approval
def decide(s, plans_same, cmp, base_ms, cand_ms, schema_same):
    if not cmp['exact'] and not (s['tolerance'] and cmp['withinTolerance']):
        return 'rejected', 'output_differs'
    if plans_same:
        return 'rejected', 'plan_unchanged'
    if max(cand_ms) >= min(base_ms):
        return 'rejected', 'no_measured_improvement'
    if not schema_same:
        return 'needs_approval', 'output_type_changes'
    return 'accepted', 'exact_match'


# same pipelines under Spark's default planner settings, to scope the claim made with AQE and auto-broadcast off
def measure_defaults(spark, s, tables):
    for k, v in DEFAULTS.items():
        spark.conf.set(k, v)
    base, cand = s['base'](tables), s['cand'](tables)
    execute(spark, base, f"{s['id']}-dwarm-b")
    execute(spark, cand, f"{s['id']}-dwarm-c")
    ms = {'base': [], 'cand': []}
    for i in range(ROUNDS):
        for side in (('base', 'cand') if i % 2 == 0 else ('cand', 'base')):
            ms[side].append(execute(spark, base if side == 'base' else cand, f"{s['id']}-d{side}-{i}")[0])
    joins = {}
    for side, df in (('base', base), ('cand', cand)):
        df.collect()
        p = plan_of(df)
        if 'isFinalPlan=true' not in p['text']:
            raise RuntimeError('no final adaptive plan for ' + s['id'])
        joins[side] = {'sortMerge': p['sortMerge'], 'broadcastHash': p['broadcastHash']}
    for k in DEFAULTS:
        spark.conf.set(k, CONF[k])
    return {'baseMs': ms['base'], 'candMs': ms['cand'], 'baseMedianMs': statistics.median(ms['base']), 'candMedianMs': statistics.median(ms['cand']), 'improved': max(ms['cand']) < min(ms['base']), 'baseJoins': joins['base'], 'candJoins': joins['cand']}


def partition_rows(df):
    counts = [r['n'] for r in df.groupBy(F.spark_partition_id().alias('p')).agg(F.count('*').alias('n')).collect()]
    return {'nonEmptyPartitions': len(counts), 'maxPartitionRows': max(counts), 'minPartitionRows': min(counts)}


DATA.mkdir(parents=True, exist_ok=True)
if not all((DATA / f'{x}.parquet').exists() for x in TABLES):
    subprocess.run([GEN, 'parquet', '-s', SCALE, '--tables=' + ','.join(TABLES), '--output-dir=' + str(DATA)], check=True)
os.environ['PYSPARK_PYTHON'] = sys.executable
os.environ['PYSPARK_DRIVER_PYTHON'] = sys.executable
b = SparkSession.builder.master('local[8]').appName('provlab-t7')
for k, v in CONF.items():
    b = b.config(k, v)
spark = b.getOrCreate()
spark.sparkContext.setLogLevel('ERROR')
tables = {x: spark.read.parquet(str(DATA / f'{x}.parquet')) for x in TABLES}
out = {
    'manifest': {
        'spark': pyspark.__version__, 'python': platform.python_version(), 'java': spark.sparkContext._jvm.java.lang.System.getProperty('java.version'),
        'generator': 'tpchgen-cli ' + subprocess.run([GEN, '--version'], capture_output=True, text=True).stdout.split()[-1], 'scaleFactor': SCALE, 'master': 'local[8]', 'rounds': ROUNDS, 'conf': CONF,
        'inputs': {x: {'sha256': sha(DATA / f'{x}.parquet'), 'bytes': (DATA / f'{x}.parquet').stat().st_size, 'rows': tables[x].count()} for x in TABLES},
        'code': {'scenarios.py': sha(CASE_DIR / 'scenarios.py'), 'run.py': sha(HERE / 'run.py')},
    },
    'scenarios': [], 'redundancy': [],
}
for s in SCENARIOS:
    print('running', s['id'], flush=True)
    base, cand = s['base'](tables), s['cand'](tables)
    execute(spark, base, f"{s['id']}-warm-b")
    execute(spark, cand, f"{s['id']}-warm-c")
    runs = {'base': [], 'cand': []}
    for i in range(ROUNDS):
        for side in (('base', 'cand') if i % 2 == 0 else ('cand', 'base')):
            ms, sb = execute(spark, base if side == 'base' else cand, f"{s['id']}-{side}-{i}")
            runs[side].append({'ms': ms, 'shuffleBytes': sb})
    ra, rb = rows_of(base), rows_of(cand)
    pa, pb = plan_of(base), plan_of(cand)
    cmp = compare(ra, rb, s['tolerance'])
    same = pa['text'] == pb['text']
    bms, cms = [r['ms'] for r in runs['base']], [r['ms'] for r in runs['cand']]
    schemas = [{f.name: f.dataType.simpleString() for f in x.schema.fields} for x in (base, cand)]
    status, reason = decide(s, same, cmp, bms, cms, schemas[0] == schemas[1])
    rec = {'id': s['id'], 'rule': s['rule'], 'tolerance': s['tolerance'], 'status': status, 'reason': reason, 'plansIdentical': same, 'baseSchema': schemas[0], 'candSchema': schemas[1], 'defaults': measure_defaults(spark, s, tables), 'comparison': cmp, 'outputRows': [len(ra), len(rb)], 'baseOutput': ra[:6], 'candOutput': rb[:6], 'basePlan': pa, 'candPlan': pb, 'baseRuns': runs['base'], 'candRuns': runs['cand'], 'baseMedianMs': statistics.median(bms), 'candMedianMs': statistics.median(cms)}
    if s['id'] == 'skew':
        rec['basePartitions'] = partition_rows(tables['orders'].repartition(8, 'o_orderstatus'))
        rec['candPartitions'] = partition_rows(tables['orders'].repartition(8, 'o_orderkey'))
    out['scenarios'].append(rec)
    print(' ', status, reason, rec['baseMedianMs'], rec['candMedianMs'], flush=True)
for name, x, y in redundancy_pairs(tables):
    out['redundancy'].append({'id': name, 'sameSemantics': x.sameSemantics(y), 'hashesEqual': x.semanticHash() == y.semanticHash(), 'optimizedSameResult': x._jdf.queryExecution().optimizedPlan().sameResult(y._jdf.queryExecution().optimizedPlan()), 'rows': [x.count(), y.count()]})
(HERE.parent.parent / 'data' / 'captures' / CASE['captureDir'] / 'raw' / 'results.json').write_text(json.dumps(out, indent=1), encoding='ascii')
spark.stop()
print('done')
