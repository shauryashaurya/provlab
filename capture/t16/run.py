# Decides every candidate statically and writes results.json; nothing here executes the analyzed code
import ast, json, os, platform, sys
import z3
from model import Model
from programs import RAW, STEPS, RULES, FINAL, versions
from prove import St, ev, parse, prove, refute


def raises_in(m, v):
    o = m.op_of(v)
    return o['raises'] or any(raises_in(m, m.values[i]) for i in o['inputs'] if m.values[i]['kind'] == 'temp')


# divisions protected by a test that their divisor is not the constant 0, independent of program id
def guarded_divisions(m):
    out = set()
    for o in m.ops:
        if o['divisor'] and any(m.op_of(m.values[g])['canonical'] == f"ne({o['divisor']},const:0)" for g in o['guards']):
            out.add(o['canonical'].replace(m.pid + '_', ''))
    return out


def unsat(*formulas):
    s = z3.Solver()
    s.set('timeout', 20000)
    s.add(*formulas)
    return s.check() == z3.unsat


def preconditions(step, parent, cand):
    names = RULES[step['rule']][1]
    p = step['pre']
    if p[0] == 'dead':
        vals = [v for n in p[1] for v in parent.by_name(n)]
        return dict(zip(names, [all(v['id'] not in parent.live for v in vals), not any(raises_in(parent, v) for v in vals)]))
    if p[0] == 'same':
        a = parent.op_of(parent.by_name(p[1])[0])
        if p[2] is None:
            found = any(o['canonical'] == a['canonical'] and o['id'] != a['id'] for o in parent.ops)
        elif p[2].startswith('field:'):
            found = sum(1 for o in parent.ops if o['op'] == p[2] and o['canonical'] == a['canonical']) > 1
        else:
            found = parent.op_of(parent.by_name(p[2])[0])['canonical'] == a['canonical']
        return dict(zip(names, [found]))
    if p[0] == 'implied':
        if f'{p[2]} and {p[1]}' not in parent.src:
            raise ValueError('the conditions are not in the parent')
        st = St({'qty': z3.Int('qty')}, z3.BoolVal(False))
        keep, drop = (ev(ast.parse(x, mode='eval').body, st, z3.BoolVal(True)) for x in p[1:])
        return dict(zip(names, [unsat(keep, z3.Not(drop))]))
    if p[0] == 'hoist':
        o = parent.op_of(parent.by_name(p[1])[0])
        inside = {x['out'] for x in parent.ops if x['loop'] == o['loop']}
        return dict(zip(names, [not (set(o['inputs']) & inside), not o['raises']]))
    if p[0] == 'guarded':
        return dict(zip(names, [guarded_divisions(parent) <= guarded_divisions(cand)]))
    if p[0] == 'fuse':
        a, b = parent.loops[p[1]], parent.loops[p[1] + 1]
        return dict(zip(names, [not (set(a['written']) & set(b['reads'])), not (set(b['written']) & set(a['reads'])), not (set(a['carried']) & set(b['carried']))]))
    if p[0] == 'exact':
        n = z3.Int('n')
        return dict(zip(names, [unsat(n % p[1] != 0)]))
    if p[0] == 'assoc':
        if parse(parent.src)[0][0][1] == 'float':
            a, b, c = (z3.FP(x, z3.Float64()) for x in 'abc')
            finite = [z3.Not(f(x)) for x in (a, b, c) for f in (z3.fpIsNaN, z3.fpIsInf)]
            return dict(zip(names, [unsat(z3.Not((a + b) + c == a + (b + c)), *finite)]))
        a, b, c = z3.Ints('a b c')
        return dict(zip(names, [unsat((a + b) + c != a + (b + c))]))
    raise ValueError(p)


def main():
    src = versions()
    models = {k: Model(k, v) for k, v in src.items()}
    out = []
    for step in STEPS:
        pid, cid = step['parent'], step['id']
        pre = preconditions(step, models[pid], models[cid])
        cex = refute(src[pid], src[cid])
        obligations = [] if cex else prove(src[pid], src[cid])
        status = 'refuted' if cex else 'proved' if obligations and all(o['result'] == 'valid' for o in obligations) else 'unknown'
        out.append({'id': cid, 'parent': pid, 'rule': step['rule'], 'status': status, 'preconditions': pre, 'counterexample': cex, 'obligations': obligations})
        print(cid, status, 'preconditions', all(pre.values()), [o['name'] + '=' + o['result'] for o in obligations], json.dumps(cex) if cex else '', flush=True)
    costs = {k: m.cost() for k, m in models.items()}
    env = {'python': platform.python_version(), 'z3': z3.get_version_string()}
    os.makedirs(RAW, exist_ok=True)
    json.dump({'env': env, 'final': FINAL, 'results': out, 'costs': costs}, open(os.path.join(RAW, 'results.json'), 'w'), indent=1)


if __name__ == '__main__':
    sys.exit(main())
