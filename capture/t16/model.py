# Static extraction: parses a function into versioned values and operations; the code is never executed
import ast
from prove import check_subset

BIN = {ast.Add: 'add', ast.Sub: 'sub', ast.Mult: 'mul', ast.FloorDiv: 'floordiv'}
CMP = {ast.Gt: 'gt', ast.Lt: 'lt', ast.NotEq: 'ne'}
WORK = ('add', 'sub', 'mul', 'floordiv', 'gt', 'lt', 'ne', 'and')


class Model:
    def __init__(self, pid, src):
        self.pid, self.src = pid, src
        self.values, self.ops, self.loops, self.returned = {}, [], [], []
        self.counts, self.guards, self.loop, self.env = {}, [], None, {}
        fn = ast.parse(src).body[0]
        check_subset(fn)
        self.name = fn.name
        self.params = [a.arg for a in fn.args.args]
        for p in self.params:
            self.env[p] = self.value(p, fn.lineno, 'param')
        self.block(fn.body)
        self.live = self.lineage()

    def value(self, name, line, kind='value'):
        n = self.counts[name] = self.counts.get(name, -1) + 1
        vid = f'{self.pid}_{name}_{n}'
        self.values[vid] = {'id': vid, 'name': name, 'version': n, 'line': line, 'kind': kind, 'op': None, 'derived': [], 'influenced': [], 'back': None}
        return vid

    def op(self, kind, args, node, target=None):
        ids = [a for a in args if isinstance(a, str)]
        shown = [a if isinstance(a, str) else f'const:{a[0]}' for a in args]
        oid = f'{self.pid}_op{len(self.ops)}'
        raises = kind == 'floordiv' and (isinstance(args[1], str) or args[1][0] == 0)
        out = self.value(target or 't', node.lineno, 'value' if target else 'temp')
        self.ops.append({'id': oid, 'op': kind, 'inputs': ids, 'line': node.lineno, 'loop': self.loop, 'raises': raises, 'guards': list(self.guards), 'canonical': f"{kind}({','.join(shown)})", 'out': out, 'divisor': args[1] if kind == 'floordiv' and isinstance(args[1], str) else None})
        v = self.values[out]
        v.update(op=oid, derived=ids, influenced=list(self.guards))
        return out

    def expr(self, e, target=None):
        if isinstance(e, ast.Constant):
            return self.op('const', [(e.value,)], e, target) if target else (e.value,)
        if isinstance(e, ast.Name):
            return self.op('copy', [self.env[e.id]], e, target) if target else self.env[e.id]
        if isinstance(e, ast.Subscript):
            return self.op(f'field:{e.slice.value}', [self.env[e.value.id]], e, target)
        if isinstance(e, ast.BinOp):
            a, b = self.expr(e.left), self.expr(e.right)
            return self.op(BIN[type(e.op)], [a, b], e, target)
        if isinstance(e, ast.Compare):
            a, b = self.expr(e.left), self.expr(e.comparators[0])
            return self.op(CMP[type(e.ops[0])], [a, b], e, target)
        if isinstance(e, ast.BoolOp):
            parts, pushed = [], 0
            for x in e.values:
                parts.append(self.expr(x))
                self.guards.append(parts[-1])
                pushed += 1
            del self.guards[-pushed:]
            return self.op('and', parts, e, target)
        raise ValueError(f'unsupported expression at line {e.lineno}')

    def block(self, body):
        for s in body:
            if isinstance(s, ast.Assign):
                self.env[s.targets[0].id] = self.expr(s.value, s.targets[0].id)
            elif isinstance(s, ast.If):
                self.branch(s)
            elif isinstance(s, ast.For):
                self.for_loop(s)
            elif isinstance(s, ast.Return):
                items = s.value.elts if isinstance(s.value, ast.Tuple) else [s.value]
                self.returned = [self.expr(x) for x in items]
            else:
                raise ValueError(f'unsupported statement at line {s.lineno}')

    def branch(self, s):
        cond = self.expr(s.test)
        before = dict(self.env)
        self.guards.append(cond)
        self.block(s.body)
        for name, old in before.items():
            if self.env[name] != old:
                self.env[name] = self.op('merge', [old, self.env[name]], s, name)
        self.guards.pop()
        self.env = {k: v for k, v in self.env.items() if k in before}

    def for_loop(self, s):
        lid = f'{self.pid}_loop{len(self.loops)}'
        self.loops.append({'id': lid, 'line': s.lineno, 'source': [ast.dump(x) for x in s.body], 'written': sorted(written(s.body)), 'reads': sorted(exposed(s.body))})
        self.loop = lid
        self.env[s.target.id] = self.op('iter', [self.env[s.iter.id]], s, s.target.id)
        carried = [n for n in sorted(written(s.body)) if n in self.env]
        self.loops[-1]['carried'] = carried
        phis = {n: self.op('phi', [self.env[n]], s, n) for n in carried}
        self.env.update(phis)
        before = set(self.env)
        self.block(s.body)
        for n, p in phis.items():
            self.values[p]['back'] = self.env[n]
            self.env[n] = p
        self.env = {k: v for k, v in self.env.items() if k in before and k != s.target.id}
        self.loop = None

    def lineage(self):
        seen, stack = set(), [x for x in self.returned if isinstance(x, str)]
        while stack:
            v = self.values[stack.pop()]
            if v['id'] in seen:
                continue
            seen.add(v['id'])
            stack += v['derived'] + v['influenced'] + ([v['back']] if v['back'] else [])
        return seen

    def by_name(self, name):
        return [v for v in self.values.values() if v['name'] == name and self.op_of(v) and self.op_of(v)['op'] not in ('phi', 'merge')]

    def op_of(self, v):
        return next((o for o in self.ops if o['id'] == v['op']), None)

    def cost(self):
        work = [o for o in self.ops if o['op'] in WORK or o['op'].startswith('field:')]
        return {'perRow': sum(1 for o in work if o['loop']), 'fixed': sum(1 for o in work if not o['loop']), 'passes': len(self.loops),
                'divisionsPerRow': sum(1 for o in work if o['loop'] and o['op'] == 'floordiv')}


def written(body):
    out = set()
    for s in body:
        for n in ast.walk(s):
            if isinstance(n, ast.Assign):
                out.add(n.targets[0].id)
    return out


# names a block reads before it has assigned them
def exposed(body):
    out, done = set(), set()
    def uses(e):
        return {n.id for n in ast.walk(e) if isinstance(n, ast.Name)}
    def go(stmts, assigned):
        for s in stmts:
            if isinstance(s, ast.Assign):
                out.update(uses(s.value) - assigned)
                assigned.add(s.targets[0].id)
            elif isinstance(s, ast.If):
                out.update(uses(s.test) - assigned)
                go(s.body, set(assigned))
    go(body, done)
    out.discard('r')
    return out
