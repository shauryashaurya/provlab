# The prover must never report equivalence for code it cannot model faithfully
from prove import prove

PAIRS = {
    'or treated as and': ('def f(a, b):\n    x = 0\n    if a > 0 or b > 0:\n        x = 1\n    return x\n', 'def f(a, b):\n    x = 0\n    if a > 0 and b > 0:\n        x = 1\n    return x\n'),
    'else ignored': ('def f(a):\n    x = 1\n    if a > 0:\n        x = 1\n    else:\n        x = 2\n    return x\n', 'def f(a):\n    x = 1\n    if a > 0:\n        x = 1\n    else:\n        x = 3\n    return x\n'),
    'equality read as not-equal': ('def f(a):\n    x = 0\n    if a == 0:\n        x = 1\n    return x\n', 'def f(a):\n    x = 0\n    if a != 0:\n        x = 1\n    return x\n'),
    'modulo read as division': ('def f(a):\n    x = a % 7\n    return x\n', 'def f(a):\n    x = a // 7\n    return x\n'),
    'chained comparison truncated': ('def f(a):\n    x = 0\n    if 0 < a < 5:\n        x = 1\n    return x\n', 'def f(a):\n    x = 0\n    if 0 < a:\n        x = 1\n    return x\n'),
}
failed = 0
for name, (p, q) in PAIRS.items():
    try:
        accepted = all(o['result'] == 'valid' for o in prove(p, q))
    except (ValueError, KeyError):
        accepted = False
    print(('FAIL ' if accepted else 'ok   ') + name)
    failed += accepted
print('prover failures:', failed)
raise SystemExit(1 if failed else 0)
