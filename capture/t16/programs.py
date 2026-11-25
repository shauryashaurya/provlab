# Loads an optimization case from data/cases; pass another case id as the first argument to run a different one
import json, os, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
CASE_DIR = os.path.join(ROOT, 'data', 'cases', sys.argv[1] if len(sys.argv) > 1 else 'order_report')
CASE = json.load(open(os.path.join(CASE_DIR, 'case.json'), encoding='utf8'))
OUT = os.path.join(ROOT, 'data', 'captures', CASE['captureDir'])
RAW = os.path.join(OUT, 'raw')
FINAL = CASE['final']
RULES = {k: (v['label'], v['preconditions']) for k, v in CASE['rules'].items()}
STEPS = [{**s, 'pre': tuple(s['pre']), 'edits': [(e['find'], e['replace']) for e in s['edits']]} for s in CASE['steps']]


def versions():
    out = {k: open(os.path.join(CASE_DIR, f), encoding='utf8', newline='').read() for k, f in CASE['programs'].items()}
    for s in STEPS:
        src = out[s['parent']]
        for old, new in s['edits']:
            if src.count(old) != 1:
                raise ValueError(f"{s['id']}: edit must match once: {old!r}")
            src = src.replace(old, new)
        out[s['id']] = src
    return out
