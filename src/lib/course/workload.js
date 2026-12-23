// This producer is restricted to the recorded integer filters and grouped sums.
// The plans are constructed from the fixture, never inferred from SQL strings.
import { canonical } from '../discovery/plan.js';

const required = { nullability: 'NULLABILITY_REQUIRED' };
const direct = { direct: {} };
const ref = field => ({ selection: { directReference: { structField: { field } }, rootReference: {} } });
const arg = value => ({ value });
const root = plan => plan.relations[0].root.input.aggregate;
export function planFor(job, columns) {
  const read = { common: direct, namedTable: { names: [job.table] },
    baseSchema: { names: columns, struct: { ...required, types: columns.map(() => ({ i32: required })) } } };
  const filter = { common: direct, input: { read }, condition: { scalarFunction: {
    functionReference: 1, arguments: [arg(ref(3)), arg({ literal: { i32: job.status } })], outputType: { bool: required }
  } } };
  const aggregate = { common: direct, input: { filter }, groupingExpressions: [ref(job.key)],
    groupings: [{ expressionReferences: [0] }], measures: [{ measure: {
      functionReference: 2, arguments: [arg(ref(2))], outputType: { i64: { nullability: 'NULLABILITY_NULLABLE' } },
      phase: 'AGGREGATION_PHASE_INITIAL_TO_RESULT', invocation: 'AGGREGATION_INVOCATION_ALL'
    } }] };
  return {
    version: { majorNumber: 0, minorNumber: 58, patchNumber: 0 },
    extensionUris: ['comparison', 'arithmetic'].map((kind, i) => ({ extensionUriAnchor: i + 1,
      uri: 'https://github.com/substrait-io/substrait/blob/v0.58.0/extensions/functions_' + kind + '.yaml' })),
    extensions: ['equal:any_any', 'sum:i32'].map((name, i) => ({ extensionFunction: {
      extensionUriReference: i + 1, functionAnchor: i + 1, name } })),
    relations: [{ root: { names: [columns[job.key], 'total'], input: { aggregate } } }]
  };
}

export function select(data, version) {
  return data.jobs.filter(j => j.version === version).map(j => ({ ...j, plan: planFor(j, data.columns) }));
}
export const filterOf = job => root(job.plan).input.filter;
export const fieldOf = job => root(job.plan).groupingExpressions[0].selection.directReference.structField.field;
export function filterRows(job, rows) {
  const condition = filterOf(job).condition.scalarFunction;
  const [column, status] = condition.arguments.map(a => a.value);
  return rows.filter(row => row[column.selection.directReference.structField.field] === status.literal.i32);
}
export function totals(job, rows) {
  const values = new Map(), key = fieldOf(job);
  for (const row of rows) values.set(row[key], (values.get(row[key]) ?? 0) + row[2]);
  return Array.from(values).sort(([a], [b]) => a - b);
}
export const evaluate = (job, rows) => totals(job, filterRows(job, rows));
const same = (a, b) => canonical(a) === canonical(b);
const size = x => new TextEncoder().encode(JSON.stringify(x)).length;
export function pairs(data, version = 2, writeCost = 1, readCost = 0.25) {
  const jobs = select(data, version);
  return Object.entries(data.tables).map(([table, rows]) => {
    const [a, b] = jobs.filter(x => x.table === table);
    const filtered = filterRows(a, rows);
    const independent = [evaluate(a, rows), evaluate(b, rows)];
    const combined = [totals(a, filtered), totals(b, filtered)];
    const before = 2 * rows.length;
    const after = rows.length + filtered.length * (writeCost + 2 * readCost);
    const reason = !same(filterOf(a), filterOf(b)) ? 'Different filters'
      : a.scope !== b.scope ? 'Different access scopes'
      : a.window !== b.window ? 'Different refresh windows'
      : !same(independent, combined) ? 'Output mismatch'
      : after >= before ? 'No cost reduction' : 'Share';
    return { table, jobs: [a.id, b.id], status: [a.status, b.status], scopes: [a.scope, b.scope],
      windows: [a.window, b.window], rows: rows.length, kept: filtered.length, before, after,
      equal: same(independent, combined), reason, independent, combined };
  });
}

// A partition is identified by row position in this fixed two-block snapshot.
// A column key covers every row in the block to preserve duplicates and row alignment.
export function refresh(data, table, column, change = 'edit', missing = false) {
  const jobs = select(data, 2);
  const tables = structuredClone(data.tables);
  const rows = tables[table];
  if (change === 'append') rows.push([1, 2, 50, 1, 0]);
  else if (change === 'delete') rows.splice(0, 1);
  else rows[0][column] = column === 3 ? 1 - rows[0][column] : rows[0][column] + 1;
  function blocks(xs) { return [xs.slice(0, 12), xs.slice(12)]; }
  const old = jobs.map(j => blocks(data.tables[j.table]).map(part => evaluate(j, part)));
  const expected = jobs.map(j => evaluate(j, tables[j.table]));
  return ['Full', 'Table', 'Column and partition'].map(mode => {
    const rerun = [], keys = [];
    let scanned = 0;
    const start = performance.now();
    const output = jobs.map((job, i) => {
      const prior = blocks(data.tables[job.table]);
      const selected = new Set([job.key, 2, 3]);
      function key(part) { return part.map(row => row.filter((_, k) => selected.has(k))); }
      const changed = !same(data.tables[job.table], tables[job.table]);
      const merged = new Map();
      blocks(tables[job.table]).forEach((part, index) => {
        let run = mode === 'Full' || changed;
        if (mode === 'Column and partition' && !missing) {
          const next = key(part);
          keys.push([job.id, index, next]);
          run = !same(next, key(prior[index]));
        }
        if (run) { rerun.push(job.id + '/' + index); scanned += part.length; }
        const sums = run ? evaluate(job, part) : old[i][index];
        for (const [k, n] of sums) merged.set(k, (merged.get(k) ?? 0) + n);
      });
      return [...merged].sort(([a], [b]) => a - b);
    });
    const ms = performance.now() - start;
    return { mode, rerun, scanned, ms, extraBytes: keys.length ? size(keys) : 0,
      equal: same(output, expected), changedOutputs: jobs.filter((j, i) =>
        !same(expected[i], evaluate(j, data.tables[j.table]))).map(j => j.id) };
  });
}

export const prefix = 'PREFIX c: <urn:provlab:course:>\nPREFIX prov: <http://www.w3.org/ns/prov#>\n';
export function turtle(data, version, provenance = true) {
  const lines = [prefix];
  for (const j of select(data, version)) {
    const id = 'c:' + j.id, input = 'c:' + j.table;
    const plan = id + 'v' + version;
    const run = id + 'run' + version;
    const output = id + 'out' + version;
    lines.push(`${id} c:plan ${plan} ; c:source ${input} ; c:status ${j.status} ; c:key "${data.columns[j.key]}" ;
      c:scope "${j.scope}" ; c:window "${j.window}" ; c:engine "${j.engine}" ; c:result ${output} .`);
    if (provenance) lines.push(`${plan} a prov:Plan .
      ${input} a prov:Entity .
      ${run} a prov:Activity ; prov:used ${input}, ${plan} .
      ${output} a prov:Entity ; prov:wasGeneratedBy ${run} .`);
  }
  return lines.join('\n');
}

export function query(ox, graph, text) {
  const store = new ox.Store();
  try {
    store.load(graph, { format: 'text/turtle' });
    const rows = store.query(prefix + text);
    if (!Array.isArray(rows) || rows.some(r => !(r instanceof Map))) throw Error('Use SELECT.');
    return rows.map(r => Object.fromEntries([...r].map(([k, v]) => [k, v.toString()])) );
  } finally { store.free?.(); }
}
export const sharedQuery = `SELECT ?a ?b WHERE {
  ?a c:source ?source ; c:status ?s ; c:scope ?scope ; c:window ?time .
  ?b c:source ?source ; c:status ?s ; c:scope ?scope ; c:window ?time .
  FILTER (STR(?a) < STR(?b))
}`;

export function compareMethods(data, version, ox) {
  const jobs = select(data, version);
  const scenarios = [
    ['Records', jobs.map(({ plan, ...j }) => j), (a, b) => a.table === b.table && a.status === b.status],
    ['Substrait', jobs, (a, b) => same(filterOf(a), filterOf(b))],
    ['RDF', turtle(data, version, false)], ['RDF + PROV', turtle(data, version)]
  ];
  const samples = scenarios.map(([method, value]) => ({ method, bytes: typeof value === 'string'
    ? new TextEncoder().encode(value).length : size(value), times: [] }));
  for (let r = 0; r <= 4; r++) {
    for (let k = 0; k < 4; k++) {
      const i = (r + k) % 4, [, value, check] = scenarios[i];
      const start = performance.now();
      const matches = check ? value.flatMap(a => value.filter(b => a.id < b.id && a.scope === b.scope &&
        a.window === b.window && check(a, b)).map(b => a.id + '/' + b.id)) :
        query(ox, value, sharedQuery).map(row => [row.a, row.b].map(iri => iri.slice(-4, -1)).join('/'));
      if (r) samples[i].times.push(performance.now() - start);
      samples[i].matches = matches.sort();
    }
  }
  if (!samples.every(s => same(s.matches, samples[0].matches))) throw Error('Pair selection disagrees.');
  return samples;
}
