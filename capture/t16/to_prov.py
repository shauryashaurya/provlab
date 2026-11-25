# Writes the static model, proofs and audit as Turtle plus a hash manifest in public/captures/t16
import hashlib, json, os, shutil
from model import Model
from programs import CASE, OUT, RAW, RULES, STEPS, FINAL, versions

HEAD = '@prefix prov: <http://www.w3.org/ns/prov#> .\n@prefix pl: <urn:provlab:vocab#> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix : <urn:provlab:t16#> .\n\n'
ASSUMPTIONS = {a['id']: a['statement'] for a in CASE['assumptions']}
SLICES = CASE['slices']
SYMBOL = {'add': '+', 'sub': '-', 'mul': '*', 'floordiv': '//', 'gt': '>', 'lt': '<', 'ne': '!='}


# which assumptions each proof really relies on
def assumed(r):
    has_rows = 'rows' in Model(r['parent'], versions()[r['parent']]).params
    out = [a for a in CASE['assumptions'] if a['scope'] == 'all' or (a['scope'] == 'rows' and has_rows) or a['scope'] == 'rule:' + r['rule']]
    return [a['id'] for a in sorted(out, key=lambda a: a['scope'].startswith('rule:'))]


def q(s):
    return json.dumps(s, ensure_ascii=True)


def boolean(x):
    return 'true' if x else 'false'


def value_ttl(m, v, keep=None):
    ok = lambda x: keep is None or x in keep
    kinds = 'prov:Entity, pl:Value' + (', pl:Parameter' if v['kind'] == 'param' else ', pl:Intermediate' if v['kind'] == 'temp' else '')
    shown = v['name'] if v['kind'] == 'param' else f"temp L{v['line']}" if v['kind'] == 'temp' else f"{v['name']} v{v['version']}"
    out = [f":{v['id']} a {kinds} ; rdfs:label {q(shown)} ; pl:inProgram :v_{m.pid} ; pl:varName {q(v['name'])} ; pl:version {v['version']} ; pl:line {v['line']}"]
    if v['op'] and ok(v['op']):
        out.append(f"prov:wasGeneratedBy :{v['op']}")
    out += [f'prov:wasDerivedFrom :{x}' for x in v['derived'] if ok(x)]
    out += [f'prov:wasInfluencedBy :{x}' for x in v['influenced'] if ok(x)]
    if v['back'] and ok(v['back']):
        out.append(f"pl:loopBackFrom :{v['back']}")
    return ' ;\n  '.join(out) + ' .\n'


def op_ttl(m, o, keep=None):
    ok = lambda x: keep is None or x in keep
    kind = o['op'].replace('field:', 'read ')
    out = [f":{o['id']} a prov:Activity, pl:Operation ; rdfs:label {q(SYMBOL.get(kind, kind) + ' L' + str(o['line']))} ; pl:inProgram :v_{m.pid} ; pl:op {q(o['op'])} ; pl:line {o['line']} ; pl:canonical {q(o['canonical'])} ; pl:mayRaise {boolean(o['raises'])}"]
    if o['loop']:
        out.append(f"pl:inLoop :{o['loop']}")
    out += [f'prov:used :{x}' for x in o['inputs'] if ok(x)]
    out += [f'pl:guardedBy :{x}' for x in o['guards'] if ok(x)]
    return ' ;\n  '.join(out) + ' .\n'


def model_ttl(m):
    body = [f":model_{m.pid} a prov:Bundle, pl:StaticModel ; prov:wasDerivedFrom :v_{m.pid} ; prov:wasGeneratedBy :extract_{m.pid} .\n",
            f":extract_{m.pid} a prov:Activity, pl:StaticExtraction ; prov:used :v_{m.pid} ; prov:wasAssociatedWith :extractor .\n"]
    for l in m.loops:
        body.append(f":{l['id']} a pl:Loop ; pl:inProgram :v_{m.pid} ; pl:line {l['line']} .\n")
    body += [value_ttl(m, v) for v in m.values.values()] + [op_ttl(m, o) for o in m.ops]
    body += [f':v_{m.pid} pl:returns :{x} .\n' for x in m.returned if isinstance(x, str)]
    return HEAD + ''.join(body)


# a small readable part of the model, used only for drawing the graph
def slice_ttl(m, names):
    ops = {o['id']: o for o in m.ops}
    keep, stack = set(), [v['id'] for v in m.values.values() if v['name'] in names]
    core = set(stack)
    while stack:
        vid = stack.pop()
        if vid in keep:
            continue
        keep.add(vid)
        v = m.values[vid]
        if v['op'] and (vid in core or v['kind'] == 'temp'):
            keep.add(v['op'])
            stack += ops[v['op']]['inputs']
    return HEAD + ''.join(value_ttl(m, v, keep) for v in m.values.values() if v['id'] in keep) + ''.join(op_ttl(m, o, keep) for o in m.ops if o['id'] in keep)


def version_ttl(pid, src, cost, step=None):
    out = [f':v_{pid} a prov:Plan, pl:ProgramVersion ; pl:source {q(src)} ; pl:opsPerRow {cost["perRow"]} ; pl:fixedOps {cost["fixed"]} ; pl:passes {cost["passes"]} ; pl:divisionsPerRow {cost["divisionsPerRow"]}']
    if step:
        out += [f":v_{pid} pl:appliesRule :rule_{step['rule']}".split(f':v_{pid} ')[1], f"prov:wasRevisionOf :v_{step['parent']}"]
    return ' ;\n  '.join(out) + ' .\n'


def proof_ttl(r):
    c = r['id']
    out = [f":proof_{c} a prov:Activity, pl:ProofRun ; rdfs:label {q('solver run: ' + c)} ; prov:used :v_{r['parent']}, :v_{c} ; prov:wasAssociatedWith :z3 .\n",
           f":verdict_{c} a prov:Entity, pl:Verdict ; rdfs:label {q(c + ': ' + r['status'])} ; pl:about :v_{c} ; pl:status {q(r['status'])} ; prov:wasGeneratedBy :proof_{c} ; prov:wasDerivedFrom :v_{r['parent']}, :v_{c}"]
    if r['counterexample']:
        cx = r['counterexample']
        out[-1] += f" ;\n  pl:counterexample {q(json.dumps(cx, sort_keys=True))} ; pl:counterexampleRows {len(cx['rows'])}"
    if r['status'] == 'proved':
        out[-1] += ''.join(f' ;\n  pl:assumes :assumption_{a}' for a in assumed(r))
    out[-1] += ' .\n'
    for o in r['obligations']:
        oid = f":ob_{c}_{o['name']}"
        kind = 'base_case' if 'base_case' in o['name'] else 'inductive_step' if 'inductive' in o['name'] else 'commutation' if 'commute' in o['name'] else 'final_result'
        out.append(f"{oid} a prov:Entity, pl:Obligation ; rdfs:label {q(o['name'].replace('_', ' ') + ': ' + o['result'])} ; pl:kind {q(kind)} ; pl:result {q(o['result'])} ; prov:wasGeneratedBy :proof_{c} .\n:verdict_{c} prov:wasDerivedFrom {oid} .\n")
    for name, held in r['preconditions'].items():
        out.append(f":check_{c}_{name} a prov:Entity, pl:PreconditionCheck ; rdfs:label {q(name.replace('_', ' ') + (': holds' if held else ': fails'))} ; prov:wasDerivedFrom :v_{c} ; pl:about :v_{c} ; pl:precondition :pre_{name} ; pl:holds {boolean(held)} .\n")
    return ''.join(out)


def main():
    src = versions()
    data = json.load(open(os.path.join(RAW, 'results.json')))
    audit = json.load(open(os.path.join(RAW, 'audit.json')))
    for name in os.listdir(OUT):
        if name != 'raw':
            path = os.path.join(OUT, name)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    os.makedirs(os.path.join(OUT, 'src'))
    files = {}
    def put(name, text):
        with open(os.path.join(OUT, name), 'w', encoding='ascii', newline='\n') as f:
            f.write(text)
        files[name] = hashlib.sha256(text.encode('ascii')).hexdigest()

    for k, v in src.items():
        put(f'src/{k}.py', v)
    common = [":extractor a prov:SoftwareAgent ; pl:tool \"Python ast\" ; pl:version " + q(data['env']['python']) + " .\n",
              ":z3 a prov:SoftwareAgent ; pl:tool \"Z3\" ; pl:version " + q(data['env']['z3']) + " .\n",
              ":auditor a prov:SoftwareAgent ; pl:tool \"Python interpreter\" ; pl:version " + q(data['env']['python']) + " .\n"]
    for rid, (label, pres) in RULES.items():
        common.append(f':rule_{rid} a prov:Plan, pl:RewriteRule ; pl:label {q(label)}' + ''.join(f' ;\n  pl:precondition :pre_{p}' for p in pres) + ' .\n')
        common += [f':pre_{p} a pl:Precondition ; pl:label {q(p)} .\n' for p in pres]
    common += [f':assumption_{k} a prov:Entity, pl:Assumption ; pl:statement {q(v)} .\n' for k, v in ASSUMPTIONS.items()]
    put('common.ttl', HEAD + ''.join(common))

    steps = {s['id']: s for s in STEPS}
    put('versions.ttl', HEAD + ''.join(version_ttl(k, v, data['costs'][k], steps.get(k)) for k, v in src.items()) + f':v_{FINAL} a pl:FinalVersion .\n')
    put('proofs.ttl', HEAD + ''.join(proof_ttl(r) for r in data['results']))
    for r in data['results']:
        stub = f":v_{r['id']} a prov:Plan ; prov:wasRevisionOf :v_{r['parent']} .\n:v_{r['parent']} a prov:Plan .\n:z3 a prov:SoftwareAgent .\n"
        put(f"view-{r['id']}.ttl", HEAD + stub + proof_ttl(r))
    status = {r['id']: r['status'] for r in data['results']}
    chain = [f":v_{k} a prov:Plan ; rdfs:label {q(k + (': ' + status[k] if k in status else ''))}" + (f" ; prov:wasRevisionOf :v_{steps[k]['parent']}" if k in steps else '') + ' .\n' for k in src]
    put('view-chain.ttl', HEAD + ''.join(chain))
    for pid in ('base', FINAL):
        put(f'model-{pid}.ttl', model_ttl(Model(pid, src[pid])))
    base = Model('base', src['base'])
    for name, names in SLICES.items():
        put(f'slice-{name}.ttl', slice_ttl(base, names))

    au = [':audit_run a prov:Activity, pl:AuditRun ; prov:wasAssociatedWith :auditor' + ''.join(f" ;\n  prov:used :verdict_{r['id']}" for r in data['results']) + ' .\n']
    for a in audit['audit']:
        if a['id'] == 'chain':
            au.append(f":audit_chain a prov:Entity, pl:AuditResult ; pl:about :v_{FINAL} ; pl:comparedWith :v_base ; pl:trials {a['trials']} ; pl:randomDifferences {a['randomDifferences']} ; prov:wasGeneratedBy :audit_run .\n")
            continue
        extra = f" ; pl:counterexampleConfirmed {boolean(a['counterexampleConfirmed'])} ; pl:parentOutcome {q(a['parentOutcome'])} ; pl:candidateOutcome {q(a['candidateOutcome'])}" if 'counterexampleConfirmed' in a else ''
        au.append(f":audit_{a['id']} a prov:Entity, pl:AuditResult ; pl:about :v_{a['id']} ; pl:checksVerdict :verdict_{a['id']} ; pl:agrees {boolean(a['agrees'])} ; pl:trials {a['trials']} ; pl:randomDifferences {a['randomDifferences']}{extra} ; prov:wasGeneratedBy :audit_run .\n")
    b = audit['assumptionBroken']
    if b:
        au.append(f":audit_iterator a prov:Entity, pl:AssumptionTest ; pl:breaks :assumption_rows_reiterable ; pl:about :v_{b['candidate']} ; pl:listParent {q(b['listParent'])} ; pl:listCandidate {q(b['listCandidate'])} ; pl:iteratorParent {q(b['iteratorParent'])} ; pl:iteratorCandidate {q(b['iteratorCandidate'])} ; pl:differsOnList {boolean(b['differsOnList'])} ; pl:differsOnIterator {boolean(b['differsOnIterator'])} ; prov:wasGeneratedBy :audit_run .\n")
    put('audit.ttl', HEAD + ''.join(au))
    manifest = {'run': {**data['env'], 'note': 'proofs were recorded before the audit executed any analyzed code'}, 'files': files}
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='ascii', newline='\n') as f:
        json.dump(manifest, f, indent=1)
    print(len(files), 'files')


if __name__ == '__main__':
    main()
