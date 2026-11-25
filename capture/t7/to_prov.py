# Turns measured results.json into the PROV Turtle files and manifest that tier 7 loads
import ast, hashlib, json, re, statistics
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASE_DIR = ROOT / 'data' / 'cases' / 't7_spark'
CASE = json.loads((CASE_DIR / 'case.json').read_text(encoding='ascii'))
OUT = ROOT / 'data' / 'captures' / CASE['captureDir']
RESULTS = OUT / 'raw' / 'results.json'
# Spark plans embed the local data path, which must not be published
clean = re.sub(r'file:/[^\],"\\ ]*', 'file:/DATA', RESULTS.read_text(encoding='ascii'))
if re.search(r'Users|AppData|Temp', clean):
    raise SystemExit('local path left in results')
RESULTS.write_text(clean, encoding='ascii')
R = json.loads(clean)
S = R['scenarios']
HEAD = '''@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix pl: <urn:provlab:vocab#> .
@prefix : <urn:provlab:t7#> .

'''
INPUTS = {x['id']: x['inputs'] for x in CASE['scenarios']}
RULES = {k: v['preconditions'] for k, v in CASE['rules'].items()}
SRC = (CASE_DIR / CASE['pipelines']).read_text(encoding='ascii')
FUNCS = {n.name: ast.get_source_segment(SRC, n) for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef)}


def text(v):
    return '"""' + v.replace('\\', '\\\\').replace('"', '\\"') + '"""'


def val(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return repr(v) if isinstance(v, int) or v % 1 else str(int(v))
    return text(str(v))


def node(subject, types, props):
    parts = ['a ' + ', '.join(types)] + [f'{k} {", ".join(x if k.startswith("prov:") else val(x) for x in (v if isinstance(v, list) else [v]))}' for k, v in props.items() if v is not None]
    return f'{subject} ' + ' ;\n  '.join(parts) + ' .\n'


def common():
    out = [node(':spark', ['prov:SoftwareAgent'], {'pl:version': R['manifest']['spark']})]
    for t, m in R['manifest']['inputs'].items():
        out.append(node(f':tpch_{t}', ['prov:Entity', 'pl:InputTable'], {'pl:rows': m['rows'], 'pl:sha256': m['sha256']}))
    return ''.join(out)


def plans(s):
    i = s['id']
    return node(f':{i}_baseline', ['prov:Plan', 'pl:PipelineVersion'], {}) + node(f':{i}_candidate', ['prov:Plan', 'pl:ChangeProposal'], {'prov:wasRevisionOf': f':{i}_baseline', 'pl:appliesRule': None}).replace(' .\n', f' ;\n  pl:appliesRule :rule_{s["rule"]} .\n')


def decision(s):
    i = s['id']
    saved = round(s['baseMedianMs'] - s['candMedianMs'], 1)
    d = s['defaults']
    return node(f':{i}_decide', ['prov:Activity', 'pl:DecisionStep'], {'prov:used': [f':{i}_candidate'], 'prov:wasAssociatedWith': ':decision_rule'}) + node(f':{i}_decision', ['prov:Entity', 'pl:Decision'], {'prov:wasGeneratedBy': f':{i}_decide', 'pl:status': s['status'], 'pl:reason': s['reason'], 'pl:savedMedianMs': saved, 'pl:savedMedianMsDefaults': round(d['baseMedianMs'] - d['candMedianMs'], 1), 'pl:holdsUnderDefaults': d['improved']}).replace(' .\n', f' ;\n  pl:about :{i}_candidate .\n')


def bench(s, side, scope, links=True):
    i = s['id']
    tag = '' if scope == 'isolated' else '_default'
    plan = 'baseline' if side == 'base' else 'candidate'
    if scope == 'isolated':
        runs = [r['ms'] for r in s[side + 'Runs']]
        p = s[side + 'Plan']
        extra = {'pl:medianShuffleBytes': int(statistics.median(r['shuffleBytes'] for r in s[side + 'Runs'])), 'pl:exchanges': p['exchanges'], 'pl:scans': p['scans'], 'pl:sortMergeJoins': p['sortMerge'], 'pl:broadcastJoins': p['broadcastHash'], 'pl:pythonEvals': p['pythonEval']}
    else:
        j = s['defaults'][side + 'Joins']
        runs, extra = s['defaults'][side + 'Ms'], {'pl:sortMergeJoins': j['sortMerge'], 'pl:broadcastJoins': j['broadcastHash']}
    b = f':{i}_{side}{tag}_bench'
    a = f':{i}_{side}{tag}_assoc'
    wiring = {'prov:used': [f':tpch_{t}' for t in INPUTS[i]], 'prov:wasAssociatedWith': ':spark'} if links else {}
    props = {**wiring, 'prov:qualifiedAssociation': a, 'pl:scope': scope, 'pl:runs': len(runs), 'pl:medianMs': statistics.median(runs), 'pl:minMs': min(runs), 'pl:maxMs': max(runs), **extra}
    return node(b, ['prov:Activity', 'pl:Benchmark'], props) + node(a, ['prov:Association'], {'prov:agent': ':spark', 'prov:hadPlan': f':{i}_{plan}'})


def outputs(s):
    i = s['id']
    c = s['comparison']
    typed = s['baseSchema'] != s['candSchema']
    return ''.join(node(f':{i}_{x}_output', ['prov:Entity', 'pl:OutputSnapshot'], {'pl:rowCount': s['outputRows'][k], 'pl:schema': json.dumps(s[x + 'Schema'], sort_keys=True)}) for k, x in enumerate(('base', 'cand'))) + node(f':{i}_difftest', ['prov:Activity', 'pl:DifferentialTest'], {'prov:used': [f':{i}_base_output', f':{i}_cand_output']}) + node(f':{i}_evidence', ['prov:Entity', 'pl:ValidationResult'], {'prov:wasGeneratedBy': f':{i}_difftest', 'pl:exactMatch': c['exact'], 'pl:withinTolerance': c['withinTolerance'], 'pl:tolerance': s['tolerance'], 'pl:maxAbsDiff': c['maxAbsDiff'], 'pl:typeChanged': typed})


def scenario(s):
    i = s['id']
    body = plans(s) + decision(s) + outputs(s) + bench(s, 'base', 'isolated') + bench(s, 'cand', 'isolated')
    # benchmarks discard their rows, so the compared outputs come from a separate collect of the same plan
    for side, plan in (('base', 'baseline'), ('cand', 'candidate')):
        body += node(f':{i}_{side}_collect', ['prov:Activity', 'pl:OutputCollection'], {'prov:used': [f':tpch_{t}' for t in INPUTS[i]], 'prov:wasAssociatedWith': ':spark', 'prov:qualifiedAssociation': f':{i}_{side}_collect_assoc'})
        body += node(f':{i}_{side}_collect_assoc', ['prov:Association'], {'prov:agent': ':spark', 'prov:hadPlan': f':{i}_{plan}'})
        body += f':{i}_{side}_output prov:wasGeneratedBy :{i}_{side}_collect .\n'
    body += node(f':{i}_base_measurement', ['prov:Entity', 'pl:Measurement'], {'prov:wasGeneratedBy': f':{i}_base_bench'}) + node(f':{i}_cand_measurement', ['prov:Entity', 'pl:Measurement'], {'prov:wasGeneratedBy': f':{i}_cand_bench'})
    body += f':{i}_decide prov:used :{i}_evidence, :{i}_base_measurement, :{i}_cand_measurement .\n:{i}_decision prov:wasDerivedFrom :{i}_evidence .\n'
    body += f':{i}_baseline pl:sourceCode {text(FUNCS[i + "_base"])} ;\n  pl:physicalPlan {text(s["basePlan"]["text"])} .\n'
    body += f':{i}_candidate pl:sourceCode {text(FUNCS[i + "_cand"])} ;\n  pl:physicalPlan {text(s["candPlan"]["text"])} .\n'
    if 'basePartitions' in s:
        for side in ('base', 'cand'):
            p = s[side + 'Partitions']
            # partition counts come from their own Spark job, not from the benchmark runs
            body += node(f':{i}_{side}_partition_check', ['prov:Activity', 'pl:PartitionCheck'], {'prov:used': [f':tpch_{t}' for t in INPUTS[i]], 'prov:wasAssociatedWith': ':spark'}).replace(' .\n', f' ;\n  pl:profilesRepartitionOf :{i}_{"baseline" if side == "base" else "candidate"} .\n')
            body += node(f':{i}_{side}_partitions', ['prov:Entity', 'pl:PartitionProfile'], {'prov:wasGeneratedBy': f':{i}_{side}_partition_check', 'pl:nonEmptyPartitions': p['nonEmptyPartitions'], 'pl:maxPartitionRows': p['maxPartitionRows'], 'pl:minPartitionRows': p['minPartitionRows']})
    return body + node(':decision_rule', ['prov:SoftwareAgent'], {})


def overview():
    body = ''.join(plans(s) + decision(s) for s in S) + node(':decision_rule', ['prov:SoftwareAgent'], {})
    # read from the recorded plan: a filter for nulls above a left outer join depends on the rows the join preserves
    plan = next(s for s in S if s['id'] == 'pushdown_invalid')['basePlan']['text']
    if 'LeftOuter' not in plan or 'Filter isnull(o_orderkey)' not in plan:
        raise SystemExit('pushdown_invalid plan no longer shows the left join null filter')
    body += ':pushdown_invalid_candidate pl:failedPrecondition "join_type_and_null_semantics_permit_rewrite" .\n'
    # a hand-written idea that was never run: it names a target but has no code, so it is not a revision
    body += node(':shuffle_partitions_candidate', ['prov:Plan', 'pl:ChangeProposal'], {}).replace(' .\n', ' ;\n  pl:proposedFor :join_strategy_baseline ;\n  pl:appliesRule :rule_tune_shuffle_partitions .\n')
    return body


def rules():
    return ''.join(node(f':rule_{r}', ['prov:Entity', 'pl:RewriteRule'], {'pl:precondition': p}) for r, p in RULES.items())


def validation():
    return ''.join(outputs(s) for s in S)


def benchmarks():
    # input and agent edges are left out here: repeated on 28 benchmarks they hide the plan structure
    body = node(':spark', ['prov:SoftwareAgent'], {'pl:version': R['manifest']['spark']})
    for s in S:
        body += node(f':{s["id"]}_baseline', ['prov:Plan'], {}) + node(f':{s["id"]}_candidate', ['prov:Plan', 'pl:ChangeProposal'], {'prov:wasRevisionOf': f':{s["id"]}_baseline'})
        body += ''.join(bench(s, side, scope, links=False) for side in ('base', 'cand') for scope in ('isolated', 'defaults'))
    return body


def redundancy():
    body = node(':spark', ['prov:SoftwareAgent'], {'pl:version': R['manifest']['spark']}) + node(':tpch_lineitem', ['prov:Entity', 'pl:InputTable'], {'pl:rows': R['manifest']['inputs']['lineitem']['rows']})
    body += node(':query_a', ['prov:Plan', 'pl:Query'], {'pl:rowCount': R['redundancy'][0]['rows'][0]})
    for p in R['redundancy']:
        i = p['id']
        body += node(f':query_{i}', ['prov:Plan', 'pl:Query'], {'pl:rowCount': p['rows'][1]})
        body += node(f':check_{i}', ['prov:Activity', 'pl:PlanComparison'], {'prov:used': [':query_a', f':query_{i}', ':tpch_lineitem'], 'prov:wasAssociatedWith': ':spark'})
        body += node(f':result_{i}', ['prov:Entity', 'pl:ComparisonResult'], {'prov:wasGeneratedBy': f':check_{i}', 'pl:sameSemantics': p['sameSemantics'], 'pl:semanticHashEqual': p['hashesEqual'], 'pl:optimizedSameResult': p['optimizedSameResult']})
    return body


FILES = {'common.ttl': common(), 'overview.ttl': overview(), 'rules.ttl': rules(), 'validation.ttl': validation(), 'benchmarks.ttl': benchmarks(), 'redundancy.ttl': redundancy(), **{f'scenario-{s["id"]}.ttl': scenario(s) for s in S}}
OUT.mkdir(parents=True, exist_ok=True)
hashes = {}
for name, body in FILES.items():
    data = (HEAD + body).encode('ascii')
    (OUT / name).write_bytes(data)
    hashes[name] = hashlib.sha256(data).hexdigest()
(OUT / 'manifest.json').write_text(json.dumps({'run': R['manifest'], 'files': hashes}, indent=1) + '\n', encoding='ascii')
print('wrote', len(FILES), 'files')
