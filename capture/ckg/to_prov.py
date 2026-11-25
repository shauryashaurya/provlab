# Turns raw/capture.json into the PROV Turtle files and manifests for tiers 5 and 6
import hashlib, json, re
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
CASE_DIR = ROOT / 'data' / 'cases' / 'revenue_pipeline'
CASE = json.loads((CASE_DIR / 'case.json').read_text(encoding='ascii'))
T5, T6 = ROOT / 'data' / 'captures' / 't5', ROOT / 'data' / 'captures' / 't6'
R = json.loads((T5 / 'raw' / 'capture.json').read_text(encoding='ascii'))
SOURCE = (CASE_DIR / CASE['pipelines']).read_text(encoding='ascii')
HEAD = '@prefix prov: <http://www.w3.org/ns/prov#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix pl: <urn:provlab:vocab#> .\n@prefix : <urn:provlab:ckg#> .\n\n'
ROLES = ['VALUE', 'AGGREGATE_INPUT', 'CARDINALITY', 'PREDICATE', 'JOIN_KEY', 'GROUP_KEY', 'ORDERING']
META = {v['id']: v for v in CASE['versions']}
ALL = {**R['versions'], 'cap': R['capstone'], 'cond': R['conditional']}


class Ref(str):
    pass


class Dec(str):
    pass


def lit(v):
    if isinstance(v, Ref):
        return v
    if isinstance(v, Dec):
        return json.dumps(str(v)) + '^^xsd:decimal'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, int):
        return str(v)
    return json.dumps(v, ensure_ascii=True)


def node(subject, types, props):
    parts = ['a ' + ', '.join(types)]
    for k, v in props.items():
        if v is None or v == []:
            continue
        parts.append(f'{k} ' + ', '.join(lit(x) for x in (v if isinstance(v, list) else [v])))
    return f':{subject} ' + ' ;\n  '.join(parts) + ' .\n'


def col_id(c):
    return 'col_' + c.replace('.', '_')


def df_id(vid, s):
    return f'{vid}_{s["target"]}_{s["version"]}'


def count(text):
    return int(text.replace(',', ''))


def common():
    m = R['manifest']
    out = [node('spark', ['prov:SoftwareAgent'], {'rdfs:label': 'Spark', 'pl:version': m['spark']}), node('extractor', ['prov:SoftwareAgent'], {'rdfs:label': 'extractor', 'pl:tool': 'Python ast and Spark plan JSON', 'pl:version': m['python']})]
    for t, x in m['inputs'].items():
        out.append(node(f'tbl_{t}', ['prov:Entity', 'pl:Table'], {'rdfs:label': t, 'pl:projection': 'G3', 'pl:rows': x['rows'], 'pl:sha256': x['sha256']}))
        for c, ty in x['columns'].items():
            out.append(node(col_id(f'{t}.{c}'), ['prov:Entity', 'pl:Column'], {'rdfs:label': f'{t}.{c}', 'pl:projection': 'G3', 'pl:columnName': c, 'pl:dataType': ty, 'pl:ofTable': Ref(f':tbl_{t}')}))
    out += [node(f'role_{r}', ['prov:Role'], {'rdfs:label': r}) for r in ROLES]
    return ''.join(out)


def pipeline(vid, v):
    meta = META.get(vid, {})
    out = [node(vid, ['prov:Plan', 'pl:PipelineVersion'], {'rdfs:label': f'pipeline {vid}', 'pl:function': v['function'], 'pl:change': meta.get('change'), 'prov:wasRevisionOf': Ref(':' + meta['parent']) if meta.get('parent') else None})]
    latest = {}
    for s in v['steps']:
        did, oid = df_id(vid, s), f'{vid}_op_{s["target"]}_{s["version"]}'
        inputs = [Ref(f':{vid}_{i}_{latest[i]}') for i in s['inputs'] if i in latest]
        if s['table']:
            inputs.append(Ref(f':tbl_{s["table"]}'))
        methods = [m for m in s['methods'] if m in ('filter', 'withColumn', 'join', 'groupBy', 'agg', 'orderBy', 'limit')]
        name = ' + '.join(methods) or ('read ' + s['table'] if s['table'] else 'assign')
        # an operation is a plan step; PROV history is asserted only for values that were really produced
        out.append(node(oid, ['prov:Plan', 'pl:Operation'], {'rdfs:label': f'{name} L{s["line"]}', 'pl:inPipeline': Ref(':' + vid), 'pl:line': s['line'], 'pl:method': methods, 'pl:logicalOp': s.get('logicalOps') or [], 'pl:sourceText': s['text'], 'pl:executed': s['executed'], 'pl:branchCondition': s['branch'], 'pl:inputValue': inputs}))
        out.append(node(did, ['prov:Entity', 'pl:DataFrameValue'] if s['executed'] else ['pl:PossibleValue', 'pl:DataFrameValue'], {'rdfs:label': f'{s["target"]} v{s["version"]}' + ('' if s['executed'] else ' (not run)'), 'pl:projection': 'G2', 'pl:inPipeline': Ref(':' + vid), 'pl:varName': s['target'], 'pl:version': s['version'], 'pl:line': s['line'], 'pl:producedBy': Ref(':' + oid), 'prov:wasDerivedFrom': inputs if s['executed'] else [], 'pl:mayDeriveFrom': [] if s['executed'] else inputs}))
        if s['executed'] or not s['branch']:
            latest[s['target']] = s['version']
    return ''.join(out)


def columns(vid, v):
    out = [node(f'{vid}_output', ['prov:Entity', 'pl:OutputTable'], {'rdfs:label': f'{vid} output', 'pl:projection': 'G3', 'pl:inPipeline': Ref(':' + vid)})]
    for c in v['columns']:
        cid = f'{vid}_out_{c["name"]}'
        derived, influenced, quals, inf_quals = [], [], [], []
        for i, d in enumerate(c['deps']):
            q = f'{cid}_dep{i}'
            src = Ref(':' + col_id(d['source']))
            if d['may']:
                influenced.append(src)
                inf_quals.append(Ref(':' + q))
                out.append(node(q, ['prov:EntityInfluence'], {'rdfs:label': f'{d["role"]} (may)', 'prov:entity': src, 'prov:hadRole': Ref(f':role_{d["role"]}'), 'pl:certainty': 'MAY'}))
            else:
                derived.append(src)
                quals.append(Ref(':' + q))
                out.append(node(q, ['prov:Derivation'], {'rdfs:label': d['role'], 'prov:entity': src, 'prov:hadRole': Ref(f':role_{d["role"]}'), 'pl:certainty': 'CONFIRMED'}))
        out.append(node(cid, ['prov:Entity', 'pl:OutputColumn'], {'rdfs:label': f'{vid}.{c["name"]}', 'pl:projection': 'G3', 'pl:columnName': c['name'], 'pl:dataType': c['type'], 'pl:columnOf': Ref(f':{vid}_output'), 'prov:wasDerivedFrom': derived, 'prov:wasInfluencedBy': influenced, 'prov:qualifiedDerivation': quals, 'prov:qualifiedInfluence': inf_quals}))
    srcs, quals = [], []
    for i, x in enumerate(v['influences']):
        q = f'{vid}_infl{i}'
        srcs.append(Ref(':' + col_id(x['source'])))
        quals.append(Ref(':' + q))
        out.append(node(q, ['prov:EntityInfluence'], {'rdfs:label': x['role'] + (' (may)' if x['may'] else ''), 'prov:entity': srcs[-1], 'prov:hadRole': Ref(f':role_{x["role"]}'), 'pl:viaOperation': x['op'], 'pl:certainty': 'MAY' if x['may'] else 'CONFIRMED'}))
    out.append(f':{vid}_output prov:wasInfluencedBy {", ".join(dict.fromkeys(srcs))} ;\n  prov:qualifiedInfluence {", ".join(quals)} .\n')
    return ''.join(out)


def run(vid, v):
    r = v['run']
    tables = sorted({s['table'] for s in v['steps'] if s['table']})
    last = [s for s in v['steps'] if s['executed']][-1]
    out = [node(f'run_{vid}', ['prov:Activity', 'pl:Run'], {'rdfs:label': f'Spark run {vid}', 'pl:durationMs': Dec(r['ms']), 'pl:jobs': r['jobs'], 'pl:stages': r['stages'], 'pl:shuffleWriteBytes': r['shuffleWriteBytes'], 'prov:used': [Ref(':' + vid)] + [Ref(f':tbl_{t}') for t in tables], 'prov:wasAssociatedWith': Ref(':spark')}),
           f':{vid}_output prov:wasGeneratedBy :run_{vid} ;\n  pl:realizes :{df_id(vid, last)} .\n',
           node(f'count_{vid}', ['prov:Activity', 'pl:CountRun'], {'rdfs:label': f'row counts {vid}', 'prov:used': Ref(':' + vid), 'prov:wasAssociatedWith': Ref(':spark')})]
    for s in v['steps']:
        if s['executed']:
            out.append(node(f'rc_{df_id(vid, s)}', ['prov:Entity', 'pl:RowCount'], {'rdfs:label': f'{s["target"]} v{s["version"]}: {s["rows"]} rows', 'pl:of': Ref(':' + df_id(vid, s)), 'pl:rows': s['rows'], 'prov:wasGeneratedBy': Ref(f':count_{vid}')}))
    if 'total' in v['output'][0] and 'band' in v['output'][0]:
        for i, x in enumerate(v['output']):
            out.append(node(f'{vid}_row{i}', ['prov:Entity', 'pl:OutputRow'], {'rdfs:label': f'{x["c_mktsegment"]} {x["band"]}', 'pl:rowOf': Ref(f':{vid}_output'), 'pl:rank': i + 1, 'pl:segment': x['c_mktsegment'], 'pl:band': x['band'], 'pl:total': Dec(x['total']), 'pl:lineCount': int(x['line_count']), 'pl:orderCount': int(x['order_count']), 'prov:wasGeneratedBy': Ref(f':run_{vid}')}))
    return ''.join(out)


def edges(v):
    return {(c['name'], d['source'], d['role']) for c in v['columns'] for d in c['deps']} | {('*', x['source'], x['role']) for x in v['influences']}


def diffs():
    out = []
    for vid in ('v2', 'v3'):
        a, b = R['versions']['v1'], R['versions'][vid]
        ta, tb = [s['text'] for s in a['steps']], [s['text'] for s in b['steps']]
        changed = [y for x, y in zip(ta, tb) if x != y]
        types = [f'{x["name"]}: {x["type"]} to {y["type"]}' for x, y in zip(a['columns'], b['columns']) if x['type'] != y['type']]
        rows = [(x['target'], x.get('rows'), y.get('rows')) for x, y in zip(a['steps'], b['steps']) if x.get('rows') != y.get('rows')]
        key = lambda r: (r['c_mktsegment'], r['band'])
        oa, ob = {key(r): r for r in a['output']}, {key(r): r for r in b['output']}
        out.append(node(f'diff_v1_{vid}', ['prov:Entity', 'pl:RevisionDiff'], {'rdfs:label': f'diff v1 to {vid}', 'pl:fromVersion': Ref(':v1'), 'pl:toVersion': Ref(':' + vid), 'pl:changedStatements': len(changed), 'pl:changedStatement': changed, 'pl:lineageEdgesAdded': len(edges(b) - edges(a)), 'pl:lineageEdgesRemoved': len(edges(a) - edges(b)), 'pl:typeChange': types, 'pl:stepsWithDifferentRows': len(rows), 'pl:outputGroupsChanged': sum(oa[k]['total'] != ob[k]['total'] for k in oa), 'pl:lineCountGroupsChanged': sum(oa[k]['line_count'] != ob[k]['line_count'] for k in oa), 'prov:wasDerivedFrom': [Ref(':v1'), Ref(':' + vid)]}))
    return ''.join(out)


def fanout():
    f = R['fanout']
    return node('fanout', ['prov:Entity', 'pl:FanoutCheck'], {'rdfs:label': 'join fan-out check', 'pl:orderRows': f['orders'], 'pl:joinedRows': f['joinedRows'], 'pl:sumOverJoined': Dec(f['sumOverJoined']), 'pl:sumOverOrders': Dec(f['sumOverOrders']), 'prov:wasDerivedFrom': [Ref(':tbl_orders'), Ref(':tbl_lineitem')]})


def audit():
    a = R['audit']
    return node('audit_query', ['prov:Activity', 'pl:AuditQuery'], {'rdfs:label': 'independent SQL recomputation', 'prov:used': [Ref(':tbl_orders'), Ref(':tbl_lineitem'), Ref(':tbl_customer')], 'prov:wasAssociatedWith': Ref(':spark')}) + node('audit_value', ['prov:Entity', 'pl:ValueAudit'], {'rdfs:label': f'audit of {a["segment"]} {a["band"]}', 'pl:segment': a['segment'], 'pl:band': a['band'], 'pl:reported': Dec(a['reported']), 'pl:recomputed': Dec(a['recomputed']), 'pl:matches': a['matches'], 'pl:contributingLines': a['lines'], 'pl:contributingOrders': a['orders'], 'pl:contributingCustomers': a['customers'], 'prov:wasGeneratedBy': Ref(':audit_query'), 'prov:wasDerivedFrom': Ref(':v3_output')})


def impact():
    m = R['impact']
    v1 = R['versions']['v1']
    targets = {'lineitem.l_extendedprice', 'lineitem.l_discount'}
    hit = [Ref(f':v1_out_{c["name"]}') for c in v1['columns'] if any(d['source'] in targets for d in c['deps'])]
    safe = [Ref(f':v1_out_{c["name"]}') for c in v1['columns'] if not any(d['source'] in targets for d in c['deps'])]
    ordering = any(x['source'] in targets and x['role'] == 'ORDERING' for x in v1['influences'])
    predicate = any(x['source'] in targets and x['role'] in ('PREDICATE', 'JOIN_KEY', 'GROUP_KEY') for x in v1['influences'])
    opaque = sum(1 for l in v1['logical'] if l['udf'])
    out = [node('impact', ['prov:Entity', 'pl:ImpactReport'], {'rdfs:label': 'FLOAT to DECIMAL impact', 'pl:about': Ref(':v3'), 'pl:valueAffected': hit, 'pl:valueUnaffected': safe, 'pl:orderingDependsOnChange': ordering, 'pl:rowSelectionDependsOnChange': predicate, 'pl:groupsCompared': len(m['groups']), 'pl:groupsDiffering': m['groupsDiffering'], 'pl:maxAbsDiff': Dec(m['maxAbsDiff']), 'pl:rankingSame': m['rankingSame'], 'prov:wasDerivedFrom': [Ref(':v1_output'), Ref(':v3_output')]}),
           node('coverage', ['prov:Entity', 'pl:Coverage'], {'rdfs:label': 'what this analysis covered', 'pl:about': Ref(':impact'), 'pl:pipelinesScanned': 1, 'pl:versionsCompared': len(R['versions']), 'pl:opaqueOperations': opaque, 'pl:externalConsumersScanned': False, 'pl:otherRepositoriesScanned': False, 'pl:inputSnapshots': 1})]
    for i, g in enumerate(m['groups']):
        out.append(node(f'impact_g{i}', ['prov:Entity', 'pl:ImpactGroup'], {'rdfs:label': f'{g["segment"]} {g["band"]}', 'pl:impactOf': Ref(':impact'), 'pl:segment': g['segment'], 'pl:band': g['band'], 'pl:floatTotal': Dec(g['floatTotal']), 'pl:decimalTotal': Dec(g['decimalTotal']), 'pl:absDiff': Dec(g['absDiff']), 'pl:lineCountSame': g['lineCountSame'], 'pl:orderCountSame': g['orderCountSame']}))
    return ''.join(out)


# ---- tier 6 ----
def calls(s):
    return [m for m in s['methods']]


def implements(v):
    return {(s['target'], s['version']): s.get('logicalIndexes', []) for s in v['steps']}


def g1(vid, v):
    out = [node('g1_file', ['prov:Entity', 'pl:SourceFile'], {'rdfs:label': 'pipeline.py', 'pl:projection': 'G1', 'pl:sha256': R['manifest']['code']['pipeline.py']}),
           node(f'g1_{vid}_fn', ['prov:Entity', 'pl:Function'], {'rdfs:label': v['function'], 'pl:projection': 'G1', 'pl:line': v['functionLine'], 'pl:inFile': Ref(':g1_file')})]
    impl = implements(v)
    for s in v['steps']:
        sid = f'g1_{vid}_s{s["line"]}'
        out.append(node(sid, ['prov:Entity', 'pl:Statement'], {'rdfs:label': f'L{s["line"]}: {s["target"]} =', 'pl:projection': 'G1', 'pl:line': s['line'], 'pl:sourceText': s['text'], 'pl:inFunction': Ref(f':g1_{vid}_fn'), 'pl:assigns': Ref(':' + df_id(vid, s)), 'pl:implementsOperator': [Ref(f':g2_{vid}_n{i}') for i in impl.get((s['target'], s['version']), [])]}))
        for j, m in enumerate(calls(s)):
            out.append(node(f'{sid}_c{j}', ['prov:Entity', 'pl:CallSite'], {'rdfs:label': m, 'pl:projection': 'G1', 'pl:method': m, 'pl:inStatement': Ref(':' + sid)}))
    return ''.join(out)


def g2(vid, v):
    out = []
    kids = {}
    for l in v['logical']:
        if l['parent'] is not None:
            kids.setdefault(l['parent'], []).append(l['index'])
    for l in v['logical']:
        label = f'{l["kind"]} {l["table"]}' if l['table'] else l['kind']
        out.append(node(f'g2_{vid}_n{l["index"]}', ['prov:Entity', 'pl:LogicalOperator'], {'rdfs:label': label, 'pl:projection': 'G2', 'pl:inPipeline': Ref(':' + vid), 'pl:kind': l['kind'], 'pl:readsColumn': l['columns'], 'pl:expressionKind': l['expressions'], 'pl:opaque': l['udf'], 'prov:wasDerivedFrom': [Ref(f':g2_{vid}_n{k}') for k in kids.get(l['index'], [])] + ([Ref(f':tbl_{l["table"]}')] if l['table'] else [])}))
    return ''.join(out)


def g4(vid, v):
    out = []
    kids, low = {}, {}
    for p in v['physical']:
        if p['parent'] is not None:
            kids.setdefault(p['parent'], []).append(p['index'])
    for a, b in v['lowering']:
        low.setdefault(b, []).append(a)
    for p in v['physical']:
        out.append(node(f'g4_{vid}_p{p["index"]}', ['prov:Entity', 'pl:PhysicalOperator'], {'rdfs:label': p['kind'].replace('Exec', ''), 'pl:projection': 'G4', 'pl:inPipeline': Ref(':' + vid), 'pl:kind': p['kind'], 'pl:introducedByPlanner': p['index'] not in low, 'pl:loweredFrom': [Ref(f':g2_{vid}_n{a}') for a in low.get(p['index'], [])], 'prov:wasDerivedFrom': [Ref(f':g4_{vid}_p{k}') for k in kids.get(p['index'], [])]}))
    return ''.join(out)


# a metric links to a physical operator only when its name identifies exactly one operator in the plan
def g6(vid, v):
    r = v['run']
    out = [node(f'g6_{vid}_{m}', ['prov:Entity', 'pl:Measurement'], {'rdfs:label': f'{m}: {val}', 'pl:projection': 'G6', 'pl:scope': 'whole run', 'pl:metric': m, 'pl:value': Dec(val), 'prov:wasGeneratedBy': Ref(f':run_{vid}')}) for m, val in (('durationMs', r['ms']), ('shuffleWriteBytes', r['shuffleWriteBytes']))]
    names = {}
    for p in v['physical']:
        names.setdefault(p['kind'].replace('Exec', ''), []).append(p['index'])
    seen = {}
    for o in r['operators']:
        val = o['metrics'].get('number of output rows')
        if val is None or o['name'] == 'ColumnarToRow':
            continue
        seen[o['name']] = seen.get(o['name'], 0) + 1
        phys = names.get('FileSourceScan' if o['name'] == 'Scan parquet' else o['name'], [])
        link = Ref(f':g4_{vid}_p{phys[0]}') if len(phys) == 1 else None
        out.append(node(f'g6_{vid}_rows{o["nodeId"]}', ['prov:Entity', 'pl:Measurement'], {'rdfs:label': f'{o["name"]}: {val} rows', 'pl:projection': 'G6', 'pl:scope': 'operator', 'pl:metric': 'number of output rows', 'pl:value': Dec(count(val)), 'pl:operatorName': o['name'], 'pl:measures': link, 'prov:wasGeneratedBy': Ref(f':run_{vid}')}))
    for o in r['operators']:
        val = o['metrics'].get('shuffle bytes written')
        if val:
            size = re.search(r'[\d.,]+ ?[KMGT]?i?B', val).group(0)
            out.append(node(f'g6_{vid}_shuffle{o["nodeId"]}', ['prov:Entity', 'pl:Measurement'], {'rdfs:label': f'{o["name"]}: {size}', 'pl:projection': 'G6', 'pl:scope': 'operator', 'pl:metric': 'shuffle bytes written', 'pl:valueText': size, 'pl:operatorName': o['name'], 'prov:wasGeneratedBy': Ref(f':run_{vid}')}))
    return ''.join(out)


def claim(i, level, certainty, text, about, source):
    return node(f'claim_{i}', ['prov:Entity', 'pl:Claim'], {'rdfs:label': f'{level} {certainty}', 'pl:level': level, 'pl:certainty': certainty, 'pl:statement': text, 'pl:about': Ref(':' + about), 'prov:wasAttributedTo': Ref(':' + source)})


# each claim is emitted only when the capture recorded the fact it states
def evidence():
    v = R['versions']['v1']
    s = next(x for x in v['steps'] if x['target'] == 'valid')
    d = df_id('v1', s)
    out = []
    if 'filter' in s['methods']:
        out.append(claim('l1', 'L1', 'CONFIRMED', f'line {s["line"]} contains a call to filter', f'g1_v1_s{s["line"]}', 'extractor'))
    if s['executed']:
        out.append(claim('l2', 'L2', 'CONFIRMED', f'the value assigned on line {s["line"]} was a Spark DataFrame when the function was traced', d, 'extractor'))
    impl = [i for i in s['logicalIndexes'] if v['logical'][i]['kind'] == 'Filter']
    if impl:
        out.append(claim('l3', 'L3', 'CONFIRMED', 'the statement describes a relational Filter', f'g2_v1_n{impl[0]}', 'spark'))
        for c in v['logical'][impl[0]]['columns']:
            source = next(x['source'] for x in v['influences'] if x['role'] == 'PREDICATE' and x['source'].endswith('.' + c))
            out.append(claim('l4', 'L4', 'CONFIRMED', f'the predicate reads {source}', col_id(source), 'spark'))
        phys = sorted(b for a, b in v['lowering'] if a == impl[0])
        if phys:
            out.append(claim('l5', 'L5', 'CONFIRMED', 'the Filter is planned as ' + ' and '.join(v['physical'][b]['kind'] for b in phys), f'g4_v1_p{phys[0]}', 'spark'))
    out.append(claim('l6', 'L6', 'OBSERVED', f'the filtered value had {s["rows"]} rows in the count job', d, 'spark'))
    band = next(c for c in v['columns'] if c['name'] == 'band')
    for dep in band['deps']:
        if dep['may']:
            out.append(claim('udf', 'L4', 'MAY', f'band may depend on {dep["source"].split(".")[1]}; the Python function body is not analyzed', 'v1_out_band', 'spark'))
    c = R['conditional']
    for s in c['steps']:
        if s['branch']:
            out.append(claim('branch', 'L1', 'MAY', f'line {s["line"]} runs when {s["branch"]} is true', f'cond_op_{s["target"]}_{s["version"]}', 'extractor'))
            out.append(node('branch_observation', ['prov:Entity', 'pl:BranchObservation'], {'rdfs:label': 'branch not taken', 'pl:about': Ref(f':cond_op_{s["target"]}_{s["version"]}'), 'pl:parameter': CASE['conditional']['parameter'], 'pl:parameterValue': CASE['conditional']['observedValue'], 'pl:executed': s['executed'], 'prov:wasGeneratedBy': Ref(':run_cond')}))
    return ''.join(out)


def engines():
    e = R['engines']
    out = []
    for k, x in e['engines'].items():
        out.append(node(f'ir_{k}', ['prov:Plan', 'pl:NormalizedPlan'], {'rdfs:label': f'{k} plan', 'pl:engine': k, 'pl:engineVersion': x['version'], 'pl:normalizedOp': x['ops']}))
    same = len({tuple(x['ops']) for x in e['engines'].values()}) == 1
    out.append(node('engine_comparison', ['prov:Entity', 'pl:EngineComparison'], {'rdfs:label': 'engine comparison', 'pl:normalizedPlansEqual': same, 'pl:sparkSameSemantics': e['sameSemantics'], 'pl:dataframeEqualsSql': e['dfEqualsSql'], 'pl:dataframeEqualsPolars': e['dfEqualsPolars'], 'pl:lineCountsEqual': e['linesEqualPolars'], 'pl:sparkTotalType': e['totalTypes']['spark'], 'pl:polarsTotalType': e['totalTypes']['polars'], 'pl:maxAbsDiff': Dec(e['maxAbsDiffPolars']), 'prov:wasDerivedFrom': [Ref(f':ir_{k}') for k in e['engines']]}))
    for i, g in enumerate(e['perGroup']):
        out.append(node(f'engine_g{i}', ['prov:Entity', 'pl:EngineGroup'], {'rdfs:label': g['group'], 'pl:groupOf': Ref(':engine_comparison'), 'pl:group': g['group'], 'pl:sparkTotal': Dec(g['spark']), 'pl:polarsTotal': Dec(g['polars']), 'pl:absDiff': Dec(g['absDiff'])}))
    return ''.join(out)


def contracts():
    m, c = CASE['meaning'], CASE['contract']
    out = [node('meaning', ['prov:Entity', 'pl:BusinessTerm'], {'rdfs:label': m['term'], 'pl:definition': m['definition'], 'pl:note': m['note']}), node('contract_total', ['prov:Entity', 'pl:Contract'], {'rdfs:label': 'contract on total', 'pl:onOutput': c['output'], 'pl:expectedType': c['expectedType'], 'pl:statement': c['statement']})]
    for i, p in enumerate(m['requiredPredicates']):
        out.append(node(f'req{i}', ['prov:Entity', 'pl:RequiredPredicate'], {'rdfs:label': p['statement'], 'pl:ofTerm': Ref(':meaning'), 'pl:onColumn': Ref(':' + col_id(p['column'])), 'pl:statement': p['statement']}))
        for vid, v in R['versions'].items():
            held = any(x['source'] == p['column'] and x['role'] == 'PREDICATE' for x in v['influences'])
            out.append(node(f'req{i}_{vid}', ['prov:Entity', 'pl:IntentCheck'], {'rdfs:label': f'{vid}: {"present" if held else "missing"}', 'pl:requirement': Ref(f':req{i}'), 'pl:checksVersion': Ref(':' + vid), 'pl:satisfied': held}))
    for vid, v in R['versions'].items():
        ty = next(x['type'] for x in v['columns'] if x['name'] == c['output'])
        out.append(node(f'contract_{vid}', ['prov:Entity', 'pl:ContractCheck'], {'rdfs:label': f'{vid}: {ty}', 'pl:contract': Ref(':contract_total'), 'pl:checksVersion': Ref(':' + vid), 'pl:observedType': ty, 'pl:satisfied': ty == c['expectedType']}))
    g = R['meaning']
    out.append(node('meaning_gap', ['prov:Entity', 'pl:IntentGap'], {'rdfs:label': 'returned lines counted', 'pl:ofTerm': Ref(':meaning'), 'pl:includedTotal': Dec(g['includedTotal']), 'pl:returnedTotal': Dec(g['returnedTotal']), 'pl:returnedLines': g['returnedLines'], 'pl:returnedPercent': Dec(g['returnedPercent'])}))
    return ''.join(out)


NAMES = ['Shared entities, separate projections', 'Operation and value are both first class', 'Every claim has a scope and provenance', 'Logical and physical plans are distinct', 'Code, artifact and run identity differ', 'Unknown is a legitimate result', 'Dependency roles matter', 'Business intent differs from observed code', 'A recommendation is not a result', 'Tests are scoped evidence', 'Metrics have attribution scope', 'The graph is multiresolution and federated', 'Extraction is incremental, idempotent and versioned', 'Security and retention are built in']


# structural checks read the generated graph and can only catch extractor bugs; author assessments are judgments, labeled as such
def invariants(t):
    v = R['capstone']
    typed = lambda c: set(re.findall(r'^:(\S+) a [^\n]*\b' + c + r'\b', t, re.M))
    logical, physical, values, stmts, runs, meas = (typed(x) for x in ('pl:LogicalOperator', 'pl:PhysicalOperator', 'pl:DataFrameValue', 'pl:Statement', 'pl:Run', 'pl:Measurement'))
    tables = {'tbl_' + s['table'] for s in v['steps'] if s['table']}
    impl = set(re.findall(r':(g2_cap_n\d+)', ' '.join(re.findall(r'pl:implementsOperator ([^;\n]+)', t))))
    low = set(re.findall(r':(g2_cap_n\d+)', ' '.join(re.findall(r'pl:loweredFrom ([^;\n]+)', t))))
    gen = all(re.search(rf'^:{x} a (?:(?! \.\n).)*?pl:producedBy', t, re.M | re.S) for x in values)
    scoped = len(re.findall(r'pl:scope "', t)) == len(meas)
    roles = all(d['role'] for c in v['columns'] for d in c['deps']) and all(x['role'] for x in v['influences'])
    S, A = 'structural check', 'author assessment'
    out = [
        ('holds' if impl == logical and low == logical else 'partly', S, f'{len(logical)} logical operators, {len(impl)} linked from source statements and {len(low)} linked to physical operators'),
        ('holds' if gen and values else 'fails', S, f'{len(values)} DataFrame values, each produced by an operation'),
        ('partly', A, f'{len(meas)} measurements are generated by a run; static statements record their source line, but this graph has no claim records'),
        ('holds' if not logical & physical else 'fails', S, f'{len(logical)} logical and {len(physical)} physical operators have separate identities'),
        ('holds' if not (stmts & tables or stmts & runs or tables & runs) else 'fails', S, f'{len(stmts)} statements, {len(tables)} tables and {len(runs)} run have separate identities'),
        ('not_applicable', A, 'this pipeline has no opaque operation'),
        ('holds' if roles else 'fails', S, f'{sum(len(c["deps"]) for c in v["columns"]) + len(v["influences"])} column dependencies all carry a role'),
        ('not_applicable', A, 'no business definition was written for this pipeline'),
        ('not_applicable', A, 'this pipeline has no change proposal'),
        ('not_applicable', A, 'no differential test was run on this pipeline'),
        ('holds' if scoped else 'fails', S, f'{len(meas)} measurements all state whether they cover one operator or the whole run'),
        ('not_exercised', A, 'one small graph in one store; federation is not implemented'),
        ('partly', A, 'tool versions and input hashes are recorded; incremental extraction is not implemented'),
        ('partly', A, 'local paths are removed from the capture; no access control or retention policy is implemented'),
    ]
    return ''.join(node(f'inv{i + 1}', ['prov:Entity', 'pl:InvariantCheck'], {'rdfs:label': f'{i + 1}. {NAMES[i]}: {st}', 'pl:number': i + 1, 'pl:invariant': NAMES[i], 'pl:status': st, 'pl:method': m, 'pl:evidence': e, 'pl:checksVersion': Ref(':cap')}) for i, (st, m, e) in enumerate(out))


# small graphs for drawing only: direct edges without qualification nodes or plan steps
def view_pipeline(vid, v):
    out, latest = [], {}
    for s in v['steps']:
        inputs = [Ref(f':{vid}_{i}_{latest[i]}') for i in s['inputs'] if i in latest]
        if s['table']:
            inputs.append(Ref(f':tbl_{s["table"]}'))
            out.append(node(f'tbl_{s["table"]}', ['prov:Entity', 'pl:Table'], {'rdfs:label': s['table']}))
        rows = f': {s["rows"]:,} rows' if s['executed'] else ' (not run)'
        out.append(node(df_id(vid, s), ['prov:Entity'] if s['executed'] else ['pl:PossibleValue'], {'rdfs:label': f'{s["target"]} v{s["version"]}{rows}', 'prov:wasDerivedFrom': inputs if s['executed'] else [], 'pl:mayDeriveFrom': [] if s['executed'] else inputs}))
        if s['executed']:
            latest[s['target']] = s['version']
    return ''.join(dict.fromkeys(out))


def view_columns(vid, v):
    sources = sorted({d['source'] for c in v['columns'] for d in c['deps']} | {x['source'] for x in v['influences']})
    out = [node(col_id(x), ['prov:Entity', 'pl:Column'], {'rdfs:label': x}) for x in sources]
    for c in v['columns']:
        out.append(node(f'{vid}_out_{c["name"]}', ['prov:Entity', 'pl:OutputColumn'], {'rdfs:label': c['name'], 'prov:wasDerivedFrom': [Ref(':' + col_id(d['source'])) for d in c['deps'] if not d['may']], 'prov:wasInfluencedBy': [Ref(':' + col_id(d['source'])) for d in c['deps'] if d['may']]}))
    only = sorted({x['source'] for x in v['influences']})
    out.append(node(f'{vid}_output', ['prov:Entity', 'pl:OutputTable'], {'rdfs:label': 'all output rows', 'prov:wasInfluencedBy': [Ref(':' + col_id(x)) for x in only]}))
    return ''.join(out)


def view_lowering(vid, v):
    out = []
    used = {b for _, b in v['lowering']}
    for l in v['logical']:
        out.append(node(f'g2_{vid}_n{l["index"]}', ['prov:Plan'], {'rdfs:label': 'logical ' + (f'{l["kind"]} {l["table"]}' if l['table'] else l['kind']).replace('LogicalRelation', 'read')}))
    for p in v['physical']:
        if p['index'] in used:
            out.append(node(f'g4_{vid}_p{p["index"]}', ['prov:Entity'], {'rdfs:label': p['kind'].replace('Exec', ''), 'prov:wasDerivedFrom': [Ref(f':g2_{vid}_n{a}') for a, b in v['lowering'] if b == p['index']]}))
    return ''.join(out)


def write(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'src').mkdir(exist_ok=True)
    hashes = {}
    for name, body in files.items():
        data = body.encode('ascii')
        (folder / name).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    return hashes


def function_source(name):
    import ast
    tree = ast.parse(SOURCE)
    return next(ast.get_source_segment(SOURCE, n) for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name) + '\n'


t5 = {'common.ttl': HEAD + common()}
for vid in ('v1', 'v2', 'v3'):
    v = R['versions'][vid]
    t5[f'pipeline-{vid}.ttl'] = HEAD + pipeline(vid, v)
    t5[f'columns-{vid}.ttl'] = HEAD + columns(vid, v)
    t5[f'run-{vid}.ttl'] = HEAD + run(vid, v)
t5['view-pipeline-v1.ttl'] = HEAD + view_pipeline('v1', R['versions']['v1'])
t5['view-columns-v1.ttl'] = HEAD + view_columns('v1', R['versions']['v1'])
t5.update({'diff.ttl': HEAD + diffs(), 'fanout.ttl': HEAD + fanout(), 'audit.ttl': HEAD + audit(), 'impact.ttl': HEAD + impact()})
cap = R['capstone']
cap_text = pipeline('cap', cap) + columns('cap', cap) + run('cap', cap) + g1('cap', cap) + g2('cap', cap) + g4('cap', cap) + g6('cap', cap)
t6 = {'g1-source.ttl': HEAD + g1('v1', R['versions']['v1']), 'g2-semantic.ttl': HEAD + g2('v1', R['versions']['v1']), 'g4-physical.ttl': HEAD + g4('v1', R['versions']['v1']), 'g6-runtime.ttl': HEAD + g6('v1', R['versions']['v1']),
      'control.ttl': HEAD + pipeline('cond', R['conditional']) + run('cond', R['conditional']) + columns('cond', R['conditional']), 'evidence.ttl': HEAD + evidence(), 'engines.ttl': HEAD + engines(), 'contracts.ttl': HEAD + contracts(),
      'capstone.ttl': HEAD + cap_text, 'invariants.ttl': HEAD + invariants(cap_text), 'view-lowering.ttl': HEAD + view_lowering('v1', R['versions']['v1']), 'view-control.ttl': HEAD + view_pipeline('cond', R['conditional'])}
h5, h6 = {}, {}
for folder, files, store in ((T5, t5, h5), (T6, t6, h6)):
    store.update(write(folder, files))
codes = {'v1': 'revenue_v1', 'v2': 'revenue_v2', 'v3': 'revenue_v3'}
for folder, store, ids in ((T5, h5, codes), (T6, h6, {'v1': 'revenue_v1', 'conditional': 'revenue_conditional', 'capstone': 'top_customers', 'core_dataframe': 'core_dataframe', 'core_polars': 'core_polars'})):
    for k, fn in ids.items():
        data = function_source(fn).encode('ascii')
        (folder / 'src' / f'{k}.py').write_bytes(data)
        store[f'src/{k}.py'] = hashlib.sha256(data).hexdigest()
(T6 / 'src' / 'core_sql.py').write_bytes(('# Spark SQL\n' + re.search(r"CORE_SQL = '''\n(.*?)'''", SOURCE, re.S).group(1)).encode('ascii'))
h6['src/core_sql.py'] = hashlib.sha256((T6 / 'src' / 'core_sql.py').read_bytes()).hexdigest()
polars_plan = R['engines']['engines']['polars']['plan']
if re.search(r'Users|AppData|akku', polars_plan):
    raise SystemExit('local path left in the Polars plan')
for folder, store in ((T5, h5), (T6, h6)):
    (folder / 'manifest.json').write_text(json.dumps({'run': R['manifest'], 'files': store}, indent=1) + '\n', encoding='ascii')
print('t5', len(h5), 't6', len(h6))
