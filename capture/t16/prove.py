# Symbolic equivalence checking with Z3; programs are parsed and interpreted over symbols, never executed
import ast, struct
import z3

FIELDS = ['qty', 'price', 'discount', 'pack']
Double = z3.Float64()


class St:
    def __init__(self, v, err):
        self.v, self.err = v, err

    def copy(self):
        return St(dict(self.v), self.err)


# rejects every construct the symbolic interpreter does not model exactly
def check_subset(fn):
    if not isinstance(fn.body[-1], ast.Return):
        raise ValueError('the function must end with return')
    for n in ast.walk(fn):
        if isinstance(n, ast.BoolOp) and not isinstance(n.op, ast.And):
            raise ValueError('only and is modeled')
        if isinstance(n, (ast.If, ast.For)) and n.orelse:
            raise ValueError('else is not modeled')
        if isinstance(n, ast.Compare) and (len(n.ops) != 1 or not isinstance(n.ops[0], (ast.Gt, ast.Lt, ast.NotEq))):
            raise ValueError('only single >, < and != comparisons are modeled')
        if isinstance(n, ast.BinOp) and not isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv)):
            raise ValueError('only + - * // are modeled')
        if isinstance(n, ast.Assign) and (len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name)):
            raise ValueError('only single-name assignment is modeled')
        if isinstance(n, ast.Constant) and type(n.value) is not int and not isinstance(n.value, str):
            raise ValueError('only integer constants are modeled')
        if isinstance(n, ast.Return) and n is not fn.body[-1]:
            raise ValueError('only a final return is modeled')


def parse(src):
    fn = ast.parse(src).body[0]
    check_subset(fn)
    return [(a.arg, a.annotation.id if a.annotation else 'int') for a in fn.args.args], fn.body


# integer division in Python rounds down; Z3 rounds so the remainder is non-negative, so a negative divisor is flipped
def floordiv(a, b):
    return z3.If(b > 0, a / b, (-a) / (-b))


def ev(e, st, g):
    if isinstance(e, ast.Constant):
        return z3.IntVal(e.value)
    if isinstance(e, ast.Name):
        return st.v[e.id]
    if isinstance(e, ast.Subscript):
        return st.v[e.value.id][e.slice.value]
    if isinstance(e, ast.BinOp):
        a, b = ev(e.left, st, g), ev(e.right, st, g)
        if isinstance(e.op, ast.Add):
            return a + b
        if isinstance(e.op, ast.Sub):
            return a - b
        if isinstance(e.op, ast.Mult):
            return a * b
        st.err = z3.Or(st.err, z3.And(g, b == 0))
        return floordiv(a, b)
    if isinstance(e, ast.Compare):
        a, b = ev(e.left, st, g), ev(e.comparators[0], st, g)
        op = e.ops[0]
        return a > b if isinstance(op, ast.Gt) else a < b if isinstance(op, ast.Lt) else a != b
    if isinstance(e, ast.BoolOp):
        parts, guard = [], g
        for x in e.values:
            c = ev(x, st, guard)
            parts.append(c)
            guard = z3.And(guard, c)
        return z3.And(parts)
    raise ValueError(f'unsupported expression {e}')


def run_block(body, st, g):
    for s in body:
        if isinstance(s, ast.Assign):
            st.v[s.targets[0].id] = ev(s.value, st, g)
        elif isinstance(s, ast.If):
            c = ev(s.test, st, g)
            a, b = st.copy(), st.copy()
            run_block(s.body, a, z3.And(g, c))
            st.v = {k: (a.v[k] if a.v[k] is b.v[k] else z3.If(c, a.v[k], b.v[k])) for k in a.v if k in b.v}
            st.err = z3.Or(a.err, b.err)
        else:
            raise ValueError(f'unsupported statement {s}')


def result(body, st):
    r = body[-1].value
    items = r.elts if isinstance(r, ast.Tuple) else [r]
    return [ev(x, st, z3.BoolVal(True)) for x in items]


def differs(a, ra, b, rb):
    same = [x == y for x, y in zip(ra, rb)]
    return z3.Not(z3.And(a.err == b.err, z3.Implies(z3.Not(a.err), z3.And(same))))


def symbols(params):
    return {n: (z3.FP(n, Double) if t == 'float' else z3.Int(n)) if n != 'rows' else None for n, t in params}


def fresh_row(tag):
    return {f: z3.Int(f'{tag}_{f}') for f in FIELDS}


def solve(formula, extra=(), timeout=30000):
    s = z3.Solver()
    s.set('timeout', timeout)
    s.add(formula, *extra)
    return s, s.check()


def unrolled(body, st, rows):
    for s in body:
        if isinstance(s, ast.For):
            for row in rows:
                st.v[s.target.id] = row
                run_block(s.body, st, z3.BoolVal(True))
        elif not isinstance(s, ast.Return):
            run_block([s], st, z3.BoolVal(True))
    return result(body, st)


def concrete(m, x):
    if z3.is_fp(x):
        bits = m.eval(z3.fpToIEEEBV(x), model_completion=True).as_long()
        return struct.unpack('>d', bits.to_bytes(8, 'big'))[0]
    return m.eval(x, model_completion=True).as_long()


# searches for a real input, with up to 3 rows, on which the two versions behave differently
def refute(psrc, qsrc):
    params, pb = parse(psrc)
    _, qb = parse(qsrc)
    syms = symbols(params)
    for k in range(4):
        rows = [fresh_row(f'row{i}') for i in range(k)]
        a, b = St(dict(syms), z3.BoolVal(False)), St(dict(syms), z3.BoolVal(False))
        ra, rb = unrolled(pb, a, rows), unrolled(qb, b, rows)
        bounds = []
        for n, x in syms.items():
            if x is None:
                continue
            bounds += [z3.Not(z3.fpIsNaN(x)), z3.Not(z3.fpIsInf(x))] if z3.is_fp(x) else [x >= -1000, x <= 1000]
        for row in rows:
            bounds += [c for f in FIELDS for c in (row[f] >= -100, row[f] <= 1000)]
        s, status = solve(differs(a, ra, b, rb), bounds, 8000)
        if status == z3.sat:
            m = s.model()
            args = {n: concrete(m, x) for n, x in syms.items() if x is not None}
            return {'rows': [{f: concrete(m, row[f]) for f in FIELDS} for row in rows], 'args': args}
    return None


def check(name, formula, obligations, timeout=60000):
    _, status = solve(formula, timeout=timeout)
    obligations.append({'name': name, 'result': 'valid' if status == z3.unsat else 'invalid' if status == z3.sat else 'unknown'})


def writes(body):
    return {n.targets[0].id for s in body for n in ast.walk(s) if isinstance(n, ast.Assign)}


def straight(body, i, st):
    while i < len(body) and not isinstance(body[i], (ast.For, ast.Return)):
        run_block([body[i]], st, z3.BoolVal(True))
        i += 1
    return i


def dump(body):
    return [ast.dump(s) for s in body]


def state_differs(a, b, names):
    return z3.Not(z3.And(a.err == b.err, z3.Implies(z3.Not(a.err), z3.And([a.v[n] == b.v[n] for n in names] or [z3.BoolVal(True)]))))


# any two iterations of the two loops can swap, so the second loop's work can move next to the first loop's
def commute(first, second, st, tag, obligations):
    names = sorted((writes(first) | writes(second)) & set(st.v))
    base = {n: z3.Int(f'{tag}_{n}') for n in names}
    e = z3.Bool(f'{tag}_err')
    r1, r2 = fresh_row(f'{tag}_r1'), fresh_row(f'{tag}_r2')
    a, b = St({**st.v, **base}, e), St({**st.v, **base}, e)
    t = z3.BoolVal(True)
    a.v['r'] = r2; run_block(first, a, t); a.v['r'] = r1; run_block(second, a, t)
    b.v['r'] = r1; run_block(second, b, t); b.v['r'] = r2; run_block(first, b, t)
    check(f'{tag}_iterations_commute', state_differs(a, b, names), obligations)


# induction over the rows: equal before an iteration implies equal after it
def prove(psrc, qsrc):
    params, pb = parse(psrc)
    _, qb = parse(qsrc)
    syms = symbols(params)
    a, b = St(dict(syms), z3.BoolVal(False)), St(dict(syms), z3.BoolVal(False))
    obligations, i, j, n = [], 0, 0, 0
    while True:
        i, j = straight(pb, i, a), straight(qb, j, b)
        if isinstance(pb[i], ast.Return) or isinstance(qb[j], ast.Return):
            break
        tag = f'loop{n}'
        pbody, qbody = pb[i].body, qb[j].body
        if isinstance(pb[i + 1], ast.For) and dump(pbody + pb[i + 1].body) == dump(qbody):
            commute(pbody, pb[i + 1].body, a, tag, obligations)
            pbody = pbody + pb[i + 1].body
            i += 1
        i, j, n = i + 1, j + 1, n + 1
        pc, qc = writes(pbody) & set(a.v), writes(qbody) & set(b.v)
        common = sorted(pc & qc)
        check(f'{tag}_base_case', state_differs(a, b, common), obligations)
        e = z3.Bool(f'{tag}_err')
        shared = {x: z3.Int(f'{tag}_{x}') for x in common}
        pa = {**a.v, **shared, **{x: z3.Int(f'{tag}_p_{x}') for x in pc - qc}}
        qa = {**b.v, **shared, **{x: z3.Int(f'{tag}_q_{x}') for x in qc - pc}}
        s1, s2 = St(dict(pa), e), St(dict(qa), e)
        row = fresh_row(f'{tag}_row')
        s1.v['r'] = row; s2.v['r'] = row
        run_block(pbody, s1, z3.Not(e)); run_block(qbody, s2, z3.Not(e))
        check(f'{tag}_inductive_step', state_differs(s1, s2, common), obligations)
        after = z3.Bool(f'{tag}_after_err')
        done = {x: z3.Int(f'{tag}_after_{x}') for x in common}
        a = St({**pa, **done}, after)
        b = St({**qa, **done}, after)
    if not (isinstance(pb[i], ast.Return) and isinstance(qb[j], ast.Return)):
        obligations.append({'name': 'same_loop_structure', 'result': 'unknown'})
        return obligations
    check('final_results_equal', differs(a, result(pb, a), b, result(qb, b)), obligations)
    return obligations
