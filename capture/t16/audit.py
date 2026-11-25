# Runs only after run.py has recorded every verdict: executes the code to check whether those verdicts were right
import json, os, random
from programs import CASE, RAW, versions

TRIALS = 5000


def load(src):
    ns = {}
    exec(src, ns)
    return next(v for k, v in ns.items() if callable(v) and not k.startswith('__'))


def outcome(fn, rows, args):
    try:
        return ('ok', repr(fn(rows, **args) if 'rows' in fn.__code__.co_varnames[:fn.__code__.co_argcount] else fn(**args)))
    except ZeroDivisionError:
        return ('raises', 'ZeroDivisionError')


def sample(rng, names):
    if 'rows' not in names:
        return [], {n: rng.choice([0.1, 0.2, 0.3, 1e16, -1e16, 1.0, rng.uniform(-10, 10)]) if names[0] == 'a' and FLOATY[0] else rng.randint(-50, 50) for n in names}
    rows = [{'qty': rng.randint(-2, 20), 'price': rng.randint(0, 500), 'discount': rng.randint(0, 80), 'pack': rng.choice([0, 1, 2, 5])} for _ in range(rng.randint(0, 5))]
    args = {n: rng.choice([0, 1, 7, 100, -3, rng.randint(-20, 2000)]) for n in names if n != 'rows'}
    return rows, args


FLOATY = [False]


def main():
    src = versions()
    data = json.load(open(os.path.join(RAW, 'results.json')))
    out = []
    pairs = [(r['id'], r['parent'], r) for r in data['results']] + [('chain', 'base', {'status': 'proved', 'counterexample': None})]
    for cid, pid, r in pairs:
        target = data['final'] if cid == 'chain' else cid
        p, q = load(src[pid]), load(src[target])
        names = p.__code__.co_varnames[:p.__code__.co_argcount]
        FLOATY[0] = 'float' in src[pid].split('\n')[0]
        rng = random.Random(16)
        found = sum(outcome(p, *x) != outcome(q, *x) for x in (sample(rng, names) for _ in range(TRIALS)))
        entry = {'id': cid, 'verdict': r['status'], 'trials': TRIALS, 'randomDifferences': found}
        if r['counterexample']:
            cx = r['counterexample']
            a, b = outcome(p, cx['rows'], cx['args']), outcome(q, cx['rows'], cx['args'])
            entry.update(parentOutcome=a[1], candidateOutcome=b[1], counterexampleConfirmed=a != b)
        entry['agrees'] = found == 0 if r['status'] == 'proved' else entry.get('counterexampleConfirmed', False)
        out.append(entry)
        print(entry, flush=True)
    # the proofs assume rows can be read repeatedly; a one-shot iterator breaks that assumption for the loop fusion
    t = CASE.get('assumptionTest')
    broken = None
    if t:
        rows, args = t['rows'], t['args']
        p, q = load(src[t['parent']]), load(src[t['candidate']])
        list_a, list_b = outcome(p, rows, args), outcome(q, rows, args)
        iter_a, iter_b = outcome(p, iter(rows), args), outcome(q, iter(rows), args)
        broken = {'id': t['id'], 'candidate': t['candidate'], 'rows': rows, 'args': args, 'listParent': list_a[1], 'listCandidate': list_b[1], 'iteratorParent': iter_a[1], 'iteratorCandidate': iter_b[1], 'differsOnList': list_a != list_b, 'differsOnIterator': iter_a != iter_b}
    print(broken, flush=True)
    json.dump({'audit': out, 'assumptionBroken': broken}, open(os.path.join(RAW, 'audit.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
