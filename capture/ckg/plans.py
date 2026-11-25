# Reads Spark plan JSON: column lineage with roles from the analyzed plan, and logical to physical matching by expression id
import json

WRAPPERS = ('WholeStageCodegenExec', 'InputAdapter', 'ColumnarToRowExec')
FAMILY = {'Filter': ('FilterExec', 'FileSourceScanExec'), 'Join': ('SortMergeJoinExec', 'BroadcastHashJoinExec', 'ShuffledHashJoinExec'), 'Aggregate': ('HashAggregateExec', 'ObjectHashAggregateExec', 'SortAggregateExec'),
          'Sort': ('SortExec', 'TakeOrderedAndProjectExec'), 'Project': ('ProjectExec', 'BatchEvalPythonExec', 'ArrowEvalPythonExec', 'TakeOrderedAndProjectExec'), 'LogicalRelation': ('FileSourceScanExec',),
          'GlobalLimit': ('TakeOrderedAndProjectExec', 'GlobalLimitExec'), 'LocalLimit': ('TakeOrderedAndProjectExec', 'LocalLimitExec')}


def short(c):
    return c.split('.')[-1]


# the JSON is a flat pre-order list; this rebuilds the tree
def tree(nodes, i=0):
    n = nodes[i]
    next_i, kids = i + 1, []
    for _ in range(n['num-children']):
        kid, next_i = tree(nodes, next_i)
        kids.append(kid)
    return {'node': n, 'kind': short(n['class']), 'kids': kids}, next_i


def attr_ids(flat):
    return [e['exprId']['id'] for e in flat if short(e['class']) == 'AttributeReference']


def out_id(flat):
    e = flat[0]
    return e['exprId']['id'] if short(e['class']) in ('Alias', 'AttributeReference') else None


def name_of(flat):
    return flat[0].get('name')


def type_of(flat):
    for e in flat:
        if 'dataType' in e and short(e['class']) == 'AttributeReference':
            return e['dataType']
    return None


def table_columns(df, table):
    plan = json.loads(df._jdf.queryExecution().analyzed().toJSON())
    rel = next(n for n in plan if short(n['class']) == 'LogicalRelation')
    return {f[0]['exprId']['id']: f'{table}.{f[0]["name"]}' for f in rel['output']}


def opaque(flat):
    return any(short(e['class']) == 'PythonUDF' for e in flat)


# the role of each column inside one aggregate output expression
def aggregate_roles(flat):
    out = {}
    def walk(x, role):
        if x['kind'] == 'AggregateExpression':
            role = 'CARDINALITY' if x['node']['isDistinct'] and x['kids'][0]['kind'] == 'Count' else 'AGGREGATE_INPUT'
        if x['kind'] == 'AttributeReference':
            out[x['node']['exprId']['id']] = role
        for k in x['kids']:
            walk(k, role)
    walk(tree(flat)[0], 'VALUE')
    return out


# returns output id -> {source column: {role, may}} and the row-level influences of the subtree
def lineage(t, sources):
    if t['kind'] == 'LogicalRelation':
        vals = {f[0]['exprId']['id']: {sources[f[0]['exprId']['id']]: {'role': 'VALUE', 'may': False}} for f in t['node']['output']}
        return vals, {}
    child = [lineage(k, sources) for k in t['kids']]
    vals, infl = {}, {}
    for v, i in child:
        vals.update(v)
        for k, x in i.items():
            infl[k] = {'may': infl.get(k, x)['may'] and x['may']}
    n = t['node']
    def through(flats, role, op):
        for flat in flats:
            for a in attr_ids(flat):
                for src, d in vals.get(a, {}).items():
                    k = (src, role, op)
                    may = d['may'] or opaque(flat)
                    infl[k] = {'may': infl[k]['may'] and may if k in infl else may}
    if t['kind'] == 'Filter':
        through([n['condition']], 'PREDICATE', 'Filter')
    elif t['kind'] == 'Join':
        through([n['condition'] or []], 'JOIN_KEY', 'Join')
    elif t['kind'] == 'Sort':
        through(n['order'], 'ORDERING', 'Sort')
    elif t['kind'] == 'Project':
        out = {}
        for flat in n['projectList']:
            oid = out_id(flat)
            if short(flat[0]['class']) == 'AttributeReference':
                out[oid] = vals.get(oid, {})
                continue
            may = opaque(flat)
            out[oid] = {s: {'role': 'VALUE', 'may': may or d['may']} for a in attr_ids(flat) for s, d in vals.get(a, {}).items()}
        return out, infl
    elif t['kind'] == 'Aggregate':
        through(n['groupingExpressions'], 'GROUP_KEY', 'Aggregate')
        out = {}
        for flat in n['aggregateExpressions']:
            oid = out_id(flat)
            if short(flat[0]['class']) == 'AttributeReference':
                out[oid] = vals.get(oid, {})
                continue
            roles = aggregate_roles(flat)
            out[oid] = {s: {'role': roles[a], 'may': opaque(flat) or d['may']} for a in attr_ids(flat) for s, d in vals.get(a, {}).items()}
        return out, infl
    elif t['kind'] in ('GlobalLimit', 'LocalLimit'):
        # under a limit, ordering decides which rows survive
        for (src, role, op), d in list(infl.items()):
            if role == 'ORDERING' and op == 'Sort':
                del infl[(src, role, op)]
                infl[(src, role, 'Sort then Limit')] = d
    elif t['kind'] != 'SubqueryAlias':
        raise ValueError('unsupported logical operator: ' + t['kind'])
    return vals, infl


def output_columns(df, sources):
    qe = df._jdf.queryExecution()
    t, _ = tree(json.loads(qe.analyzed().toJSON()))
    vals, infl = lineage(t, sources)
    fields = {f.name: f.dataType.simpleString() for f in df.schema.fields}
    out = []
    ids = [a.exprId().id() for a in scala_list(qe.analyzed().output())]
    for name, oid in zip(df.columns, ids):
        out.append({'name': name, 'type': fields[name], 'deps': [{'source': s, **d} for s, d in sorted(vals.get(oid, {}).items())]})
    rows = [{'source': s, 'role': r, 'op': o, 'may': d['may']} for (s, r, o), d in sorted(infl.items())]
    return out, rows


def scala_list(seq):
    return [seq.apply(i) for i in range(seq.size())]


def logical_nodes(df, sources):
    out = []
    def walk(t, parent):
        n = t['node']
        keys, flats = [], []
        if t['kind'] == 'Filter':
            flats = [n['condition']]
            keys = attr_ids(n['condition'])
        elif t['kind'] == 'Join':
            flats = [n['condition'] or []]
            keys = attr_ids(n['condition'] or [])
        elif t['kind'] == 'Sort':
            flats = n['order']
            keys = [a for o in n['order'] for a in attr_ids(o)]
        elif t['kind'] == 'Project':
            flats = [f for f in n['projectList'] if short(f[0]['class']) == 'Alias']
            keys = [out_id(f) for f in flats]
        elif t['kind'] == 'Aggregate':
            flats = n['groupingExpressions'] + [f for f in n['aggregateExpressions'] if short(f[0]['class']) == 'Alias']
            keys = [out_id(f) for f in flats if short(f[0]['class']) == 'Alias'] + [e['resultId']['id'] for f in flats for e in f if 'resultId' in e]
        elif t['kind'] == 'LogicalRelation':
            keys = [f[0]['exprId']['id'] for f in n['output']]
        me = len(out)
        table = sources[keys[0]].split('.')[0] if t['kind'] == 'LogicalRelation' else None
        out.append({'index': me, 'kind': t['kind'], 'table': table, 'parent': parent, 'keys': keys, 'udf': any(short(e['class']) == 'PythonUDF' for f in flats for e in f),
                    'columns': sorted({e['name'] for f in flats for e in f if short(e['class']) == 'AttributeReference'}), 'expressions': sorted({short(e['class']) for f in flats for e in f} - {'AttributeReference', 'Alias'})})
        for k in t['kids']:
            walk(k, me)
    walk(tree(json.loads(df._jdf.queryExecution().analyzed().toJSON()))[0], None)
    return out


def all_ids(x, found=None):
    found = set() if found is None else found
    if isinstance(x, dict):
        for f in ('exprId', 'resultId'):
            if isinstance(x.get(f), dict):
                found.add(x[f]['id'])
        for v in x.values():
            all_ids(v, found)
    elif isinstance(x, list):
        for v in x:
            all_ids(v, found)
    return found


def physical_nodes(df):
    t, _ = tree(json.loads(df._jdf.queryExecution().executedPlan().toJSON()))
    out = []
    def walk(p, parent):
        me = parent
        if p['kind'] not in WRAPPERS:
            me = len(out)
            out.append({'index': me, 'kind': p['kind'], 'parent': parent, 'ids': all_ids({k: v for k, v in p['node'].items() if k not in ('child', 'left', 'right')}), 'pushed': all_ids([p['node'].get(k) for k in ('dataFilters', 'partitionFilters')])})
        for k in p['kids']:
            walk(k, me)
    walk(t, None)
    return out


# a logical node lowers to physical nodes of a compatible kind that carry its expression ids
def lowering(logical, physical):
    edges = []
    for l in logical:
        keys = set(k for k in l['keys'] if k is not None)
        family = [p for p in physical if p['kind'] in FAMILY.get(l['kind'], ())]
        if l['kind'] in ('GlobalLimit', 'LocalLimit'):
            found = family if len(family) == 1 else []
        elif not keys:
            found = []
        elif l['kind'] == 'Filter':
            found = [p for p in family if (p['kind'] == 'FilterExec' and keys <= p['ids']) or (p['kind'] == 'FileSourceScanExec' and keys <= p['pushed'])]
        elif l['kind'] in ('Aggregate', 'LogicalRelation'):
            found = [p for p in family if keys & p['ids']]
        elif l['kind'] == 'Project':
            # a projection is defined by the deepest node carrying its new column; a UDF is evaluated directly below it
            found = [p for p in family if p['kind'] == 'ProjectExec' and keys <= p['ids']][-1:]
            if l['udf'] and found:
                found = found + [p for p in physical if p['parent'] == found[0]['index'] and p['kind'] in ('BatchEvalPythonExec', 'ArrowEvalPythonExec')]
        else:
            found = [p for p in family if keys <= p['ids']]
        edges += [(l['index'], p['index']) for p in found]
    return edges
