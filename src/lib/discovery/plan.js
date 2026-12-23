// The short editor and the importer share one closed subset of Substrait 0.58.
// All analysis starts from the decoded plans. No source text is evaluated.
export const example = {
  tables: { sales: [[1, 4], [2, 7], [3, -2]] },
  pipelines: [
    { table: 'sales', join: true, partitions: [4, 4],
      expressions: [['*', 'x', 3], ['+', 'id', 8], ['*', 'x', 3], ['+', 100, 5]],
      emit: [0, 2, 4, 5] },
    { table: 'sales', join: false, partitions: [], expressions: [['+', 'x', 2]], emit: [0, 2] }
  ]
};

// Generate input only. Save the concrete plans and rows to replay a case.
export function newCase(random = Math.random) {
  const pick = xs => xs[Math.floor(random() * xs.length)];
  const rows = Array.from({ length: 8 }, (_, i) => [i, Math.floor(random() * 101) - 50]);
  if (random() < 0.5) rows[7][0] = 0;
  const pipelines = Array.from({ length: 2 }, () => {
    const expressions = Array.from({ length: 5 }, () => [
      pick(['+', '*']), pick(['x', 'id', 10]), pick(['x', 3, 5])
    ]);
    return { table: 'orders', join: random() < 0.5, partitions: pick([[], [2, 2], [4, 2]]),
      expressions, emit: [0, 2, 3, pick([4, 5, 6])] };
  });
  return { tables: { orders: rows }, pipelines };
}

const required = { nullability: 'NULLABILITY_REQUIRED' };
const i32 = { i32: required };
const direct = { direct: {} };
const emit = outputMapping => ({ emit: { outputMapping } });
const names = ['id', 'x'];
const uri = kind => 'https://github.com/substrait-io/substrait/blob/v0.58.0/extensions/functions_' + kind + '.yaml';
const field = field => ({ directReference: { structField: { field } }, rootReference: {} });
const ref = i => ({ selection: field(i) });
const scalar = (functionReference, a, b, outputType = i32) => ({
  scalarFunction: { functionReference, arguments: [{ value: a }, { value: b }], outputType }
});
const ops = ['+', '*'];
const functions = ['add:i32_i32', 'multiply:i32_i32', 'equal:any_any'];
const number = x => Number.isInteger(x) && x >= -2147483648 && x <= 2147483647;
function check(ok, message) { if (!ok) throw Error(message); }
function list(xs, min, max, name) {
  check(Array.isArray(xs) && xs.length >= min && xs.length <= max, name + ' needs ' + min + ' to ' + max + ' entries.');
  return xs;
}
function shape(x, keys) {
  check(x && typeof x === 'object' && !Array.isArray(x) &&
    Object.keys(x).sort().join(' ') === keys && keys.split(' ').every(k => Object.hasOwn(x, k)),
    'Expected exactly these fields — ' + keys);
}
function atom(x) {
  if (names.includes(x)) return ref(names.indexOf(x));
  check(number(x), 'Use id, x or a signed 32-bit integer.');
  return { literal: { i32: x } };
}
function expression(e) {
  if (number(e)) return atom(e);
  list(e, 3, 3, 'A binary expression');
  check(ops.includes(e[0]), 'Supported operations are + and *.');
  return scalar(1 + ops.indexOf(e[0]), atom(e[1]), atom(e[2]));
}

export function compile(p) {
  shape(p, 'emit expressions join partitions table');
  check(typeof p.table === 'string' && /^[a-zA-Z][a-zA-Z0-9_]{0,39}$/.test(p.table), 'Use a simple table name.');
  check(typeof p.join === 'boolean', 'join must be true or false.');
  const read = { read: { common: direct, namedTable: { names: [p.table] },
    baseSchema: { names, struct: { ...required, types: [i32, i32] } } } };
  let input = p.join ? { join: { left: read, right: read, type: 'JOIN_TYPE_INNER',
    expression: scalar(3, ref(0), ref(2), { bool: required }), common: emit([0, 1]) } } : read;
  for (const partitionCount of list(p.partitions, 0, 2, 'partitions')) {
    check(Number.isInteger(partitionCount) && partitionCount >= 1 && partitionCount <= 32, 'Use 1 to 32 partitions.');
    input = { exchange: { common: direct, input, partitionCount, scatterByFields: { fields: [field(0)] } } };
  }
  const expressions = list(p.expressions, 0, 16, 'expressions').map(expression);
  const outputs = list(p.emit, 1, 18, 'emit');
  check(outputs.every(i => Number.isInteger(i) && i >= 0 && i < expressions.length + 2), 'emit refers to a missing field.');
  const root = { input: { project: { input, expressions, common: emit(outputs) } },
    names: outputs.map((_, i) => 'out' + i) };
  return {
    version: { majorNumber: 0, minorNumber: 58, patchNumber: 0 },
    extensionUris: ['arithmetic', 'comparison'].map((kind, i) => ({ extensionUriAnchor: i + 1, uri: uri(kind) })),
    extensions: functions.map((name, i) => ({ extensionFunction: {
      extensionUriReference: i === 2 ? 2 : 1, functionAnchor: i + 1, name } })),
    relations: [{ root }]
  };
}

// Reject every unrecognised semantic field, including filters, options and hints.
// Object member order has no significance. Array order does.
export function canonical(x) {
  if (Array.isArray(x)) return '[' + x.map(canonical).join(',') + ']';
  if (x && typeof x === 'object') return '{' + Object.keys(x).sort().map(k => JSON.stringify(k) + ':' + canonical(x[k])).join(',') + '}';
  return JSON.stringify(x);
}
function decodeAtom(e) {
  return e.selection ? names[e.selection.directReference.structField.field] : e.literal.i32;
}
export function decode(plan) {
  try {
    const project = plan.relations[0].root.input.project;
    const partitions = [];
    let node = project.input;
    while (node.exchange) {
      partitions.unshift(node.exchange.partitionCount);
      node = node.exchange.input;
      check(partitions.length <= 2, 'Too many exchanges.');
    }
    const p = { table: (node.join ? node.join.left : node).read.namedTable.names[0],
      join: !!node.join, partitions, expressions: project.expressions.map(e => {
        if (e.literal) return e.literal.i32;
        const f = e.scalarFunction;
        return [ops[f.functionReference - 1], ...f.arguments.map(a => decodeAtom(a.value))];
      }), emit: project.common.emit.outputMapping };
    check(canonical(plan) === canonical(compile(p)), 'Unsupported plan.');
    return p;
  } catch {
    throw Error('Unsupported Substrait plan. Use the exact 0.58 JSON form shown by the editor, including anchors, schema and output mapping.');
  }
}
export function parse(text) {
  check(text.length <= 150000, 'Input exceeds 150,000 characters.');
  const doc = JSON.parse(text);
  const short = doc && Object.hasOwn(doc, 'pipelines');
  shape(doc, short ? 'pipelines tables' : 'plans tables');
  const { tables } = doc;
  check(tables && typeof tables === 'object' && !Array.isArray(tables), 'Supply named tables.');
  for (const rows of Object.values(tables)) {
    for (const row of list(rows, 0, 64, 'Each table')) {
      check(Array.isArray(row) && row.length === 2 && row.every(number), 'Each row needs two signed 32-bit integers.');
    }
  }
  const plans = list(short ? doc.pipelines : doc.plans, 1, 4, 'Pipelines').map(x => short ? compile(x) : x);
  const pipelines = plans.map(decode);
  for (const p of pipelines) check(Object.hasOwn(tables, p.table), 'Missing table ' + p.table);
  check(JSON.stringify({ tables, plans }, null, 2).length <= 150000,
    'Expanded plans exceed the replay limit. Use fewer expressions or pipelines.');
  return { tables, plans, pipelines };
}

export function calculate(e, row) {
  if (!Array.isArray(e)) return e;
  const value = x => number(x) ? x : row[names.indexOf(x)];
  const n = e[0] === '+' ? value(e[1]) + value(e[2]) : value(e[1]) * value(e[2]);
  check(number(n), 'Arithmetic overflow. This exercise excludes overflow, including in unused expressions.');
  return n;
}
