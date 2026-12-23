import { calculate, canonical, compile, decode, parse } from './plan.js';
import { directSearch, facts, graphSearch, prefix, previousEvidence, queries, review } from './graph.js';

const json = JSON.stringify;
const bag = rows => rows.map(row => json(row)).sort();
const sorted = hits => hits.map(h => json([h.i, h.rule, h.slot])).sort();
const iri = s => '<' + s + '>';
async function identity(kind, value) {
  const data = new TextEncoder().encode(canonical(value));
  const digest = await crypto.subtle.digest('SHA-256', data);
  return 'urn:provlab:' + kind + ':' + Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
}

export function execute(pipelines, tables, shared = []) {
  const work = { scans: 0, comparisons: 0, routedRows: 0, arithmetic: 0 };
  const cache = new Map();
  function scan(table) {
    if (shared.includes(table) && cache.has(table)) return cache.get(table);
    work.scans++;
    const rows = tables[table].map(row => row.slice());
    cache.set(table, rows);
    return rows;
  }
  const outputs = pipelines.map(p => {
    let rows = scan(p.table);
    if (p.join) {
      const right = scan(p.table);
      const joined = [];
      for (const a of rows) for (const b of right) {
        work.comparisons++;
        if (a[0] === b[0]) joined.push(a);
      }
      rows = joined;
    }
    for (const n of p.partitions) {
      const buckets = Array.from({ length: n }, () => []);
      for (const row of rows) {
        buckets[((row[0] % n) + n) % n].push(row);
        work.routedRows++;
      }
      rows = buckets.flat();
    }
    return rows.map(row => {
      const values = [...row];
      for (const e of p.expressions) {
        if (Array.isArray(e)) work.arithmetic++;
        values.push(calculate(e, row));
      }
      return p.emit.map(k => values[k]);
    });
  });
  return { outputs, work };
}

export function compareOutputs(a, b) {
  if (a.length !== b.length) throw Error('Number of outputs changed.');
  return a.map((rows, i) => {
    const x = bag(rows), y = bag(b[i]);
    const first = Array.from({ length: Math.max(x.length, y.length) }, (_, k) => k).find(k => x[k] !== y[k]);
    return { before: x.length, after: y.length, equal: first === undefined,
      difference: first === undefined ? null : [x[first] ?? 'missing', y[first] ?? 'missing'] };
  });
}

function canFold(expression) {
  try { calculate(expression); return true; }
  catch { return false; }
}

export function rewrite(pipelines, hits, unique, selected) {
  const shared = new Set(), decisions = [];
  const next = pipelines.map((p, i) => {
    const active = new Set();
    for (const { rule, slot } of hits.filter(h => h.i === i)) {
      let status = 'Applied';
      if (!selected.includes(rule)) status = 'Skipped';
      else if (rule === 'join' && !unique[i]) status = 'Blocked by duplicate id';
      else if (rule === 'constant' && !canFold(p.expressions[slot - 2]))
        status = 'Blocked by overflow';
      if (status === 'Applied') active.add(rule + slot);
      decisions.push({ i, rule, slot, status });
    }
    if (active.has('scan0')) shared.add(p.table);
    const expressions = [], mapping = [0, 1], seen = new Map();
    p.expressions.forEach((e, j) => {
      const slot = j + 2;
      if (active.has('unused' + slot)) return;
      const key = json(e);
      if (active.has('duplicate' + slot)) {
        mapping[slot] = seen.get(key);
        return;
      }
      mapping[slot] = 2 + expressions.length;
      if (p.emit.includes(slot)) seen.set(key, mapping[slot]);
      expressions.push(active.has('constant' + slot) ? calculate(e) : e);
    });
    return { table: p.table, join: p.join && !active.has('join0'),
      partitions: active.has('exchange0') ? p.partitions.slice(1) : p.partitions,
      expressions, emit: p.emit.map(k => mapping[k]) };
  });
  // The array visitor emits in expression order. SPARQL emits in rule order.
  const order = Object.keys(queries);
  decisions.sort((a, b) => a.i - b.i || order.indexOf(a.rule) - order.indexOf(b.rule) || a.slot - b.slot);
  return { plans: next.map(compile), shared: [...shared], decisions };
}

function measure(methods, rounds, repetitions = 1) {
  const entries = Object.entries(methods);
  const samples = Object.fromEntries(entries.map(([name]) => [name, []]));
  const result = {};
  // One warm-up per method. Rotate first position over complete cycles.
  for (let round = -1; round < rounds; round++) {
    for (let k = 0; k < entries.length; k++) {
      const [name, fn] = entries[(k + Math.max(round, 0)) % entries.length];
      const start = performance.now();
      for (let j = 0; j < repetitions; j++) result[name] = fn();
      const elapsed = performance.now() - start;
      if (round >= 0) samples[name].push(elapsed / repetitions);
    }
  }
  return { result, samples, repetitions };
}

export function median(xs) {
  const ordered = [...xs].sort((a, b) => a - b);
  const k = ordered.length / 2;
  return (ordered[k - 1] + ordered[k]) / 2;
}

// The control shares the parser, rewrite implementation and interpreter.
// Its discovery and key checks run without a graph or any previous evidence.
export function withoutGraph(text, selected = Object.keys(queries)) {
  const { tables, pipelines } = parse(text);
  const hits = directSearch(pipelines);
  const unique = pipelines.map(p => {
    const rows = tables[p.table];
    return rows.every(([key], i) => rows.findIndex(r => r[0] === key) === i);
  });
  const candidate = rewrite(pipelines, hits, unique, selected);
  const original = execute(pipelines, tables);
  const rewritten = execute(candidate.plans.map(decode), tables, candidate.shared);
  return { candidate, comparison: compareOutputs(original.outputs, rewritten.outputs), work: rewritten.work };
}

export async function experiment(ox, text, previous = null, selected = Object.keys(queries)) {
  const { tables, plans, pipelines } = parse(text);
  const run = 'urn:uuid:' + crypto.randomUUID();
  const ids = await Promise.all(pipelines.map(async (p, i) => ({
    plan: await identity('plan', plans[i]),
    snapshot: await identity('table', [p.table, tables[p.table]])
  })));
  const extraction = ids.map(({ plan, snapshot }, i) =>
    `d:p${i} a prov:Plan . ${iri(plan)} a prov:Plan . ${iri(snapshot)} a prov:Entity .
    d:extract${i} a prov:Activity ; prov:used ${iri(plan)} .
    d:p${i} prov:wasGeneratedBy d:extract${i} .`).join('\n');
  const staticGraph = facts(pipelines);
  const graph = staticGraph + extraction;
  const search = measure({
    arrays: () => ({ hits: directSearch(pipelines), triples: 0 }),
    rdf: () => graphSearch(ox, staticGraph),
    prov: () => graphSearch(ox, graph)
  }, 6);
  const hits = search.result.prov.hits;
  for (const control of [search.result.arrays, search.result.rdf]) {
    if (json(sorted(control.hits)) !== json(sorted(hits))) throw Error('Discovery methods disagree. No rewrite applied.');
  }

  const policy = await identity('rules-v1', [...selected].sort());
  const old = previousEvidence(ox, previous);
  const records = ids.map(({ plan, snapshot }, i) => ({ plan, snapshot, report: run + '#report' + i }));
  if (previous && canonical(old.map(canonical).sort()) !== canonical(previous.records.map(canonical).sort()))
    throw Error('PROV history and the plain records disagree.');
  const history = old.map(e => {
    const unchanged = ids.some(x => x.plan === e.plan && x.snapshot === e.snapshot);
    return { ...e, scope: unchanged ? 'Same plan and rows' : 'Out of scope',
      sameRows: ids.some(x => x.snapshot === e.snapshot), samePolicy: policy === e.policy };
  });
  // A previous successful removal suggests a rule, never a new verdict.
  // Resolve the same opportunities separately against the plain records.
  const suggestions = records => ids.flatMap(({ plan, snapshot }, i) => {
    if (!pipelines[i].join) return [];
    const prior = records.filter(e => e.plan !== plan && e.snapshot === snapshot &&
      e.removed && e.unique && e.equal).map(e => e.report).sort();
    return prior.map(report => ({ i, rule: 'join', prior: report }));
  });
  const { transfer, reconsider, context } = review(ox, previous, staticGraph, ids, policy);
  const stale = (previous?.records || []).filter(e => e.policy !== policy ||
    !ids.some(v => v.plan === e.plan && v.snapshot === e.snapshot)).map(e => e.report).sort();
  if (canonical(reconsider) !== canonical(stale)) throw Error('History methods disagree on affected reports.');
  if (canonical(transfer) !== canonical(suggestions(previous?.records || [])))
    throw Error('History methods disagree on transferable removals.');
  const checks = ids.map(({ snapshot }, i) => {
    const prior = transfer.find(t => t.i === i);
    const reuse = old.find(e => prior ? e.report === prior.prior : e.snapshot === snapshot);
    const rows = tables[pipelines[i].table];
    const unique = reuse ? reuse.unique : new Set(rows.map(r => r[0])).size === rows.length;
    records[i].unique = unique;
    return { unique, reusedFrom: reuse?.report ?? null };
  });
  const candidate = rewrite(pipelines, hits, checks.map(c => c.unique), selected);
  const after = candidate.plans.map(decode);
  // Keep timer quantisation small on the teaching example and bound the cost
  // of batches with duplicate keys. Only the last outputs are retained.
  const upperBound = pipelines.reduce((sum, p) => {
    const n = tables[p.table].length;
    return sum + Math.max(1, p.join ? n * n : n) * (1 + p.expressions.length + p.emit.length);
  }, 0);
  const repetitions = Math.min(100, Math.max(1, Math.floor(15000 / upperBound)));
  const execution = measure({
    original: () => execute(pipelines, tables),
    rewritten: () => execute(after, tables, candidate.shared)
  }, 8, repetitions);
  const { original, rewritten } = execution.result;
  const comparison = compareOutputs(original.outputs, rewritten.outputs);
  const control = withoutGraph(text, selected);
  if (canonical(control) !== canonical({ candidate, comparison, work: rewritten.work }))
    throw Error('Control produced a different plan, comparison or operation count.');
  const equal = comparison.every(c => c.equal);
  const changed = candidate.decisions.some(d => d.status === 'Applied');
  const outcome = !equal ? 'Rejected' : changed ? 'Matched on these rows' : 'No change';
  const blocked = [];
  for (const [i, p] of pipelines.entries()) {
    if (p.join && !checks[i].unique) {
      const unsafe = execute([{ ...p, join: false }], tables);
      blocked.push({ i, ...compareOutputs([original.outputs[i]], unsafe.outputs)[0] });
    }
  }

  // Content identifiers bind the record to the actual input and output artifacts.
  const bundle = await identity('batch', { plans, tables, targets: candidate.plans, shared: candidate.shared });
  const timing = await identity('timing', [run, execution.samples, repetitions]);
  const reports = records.map(r => iri(r.report)).join(', ');
  const evidence = [prefix, iri(policy) + ' a prov:Plan .', iri(bundle) + ' a prov:Entity .', iri(timing) + ' a prov:Entity .'];
  for (const [i, { plan, snapshot }] of ids.entries()) {
    const id = tag => iri(run + '#' + tag + i);
    const next = iri(await identity('plan', candidate.plans[i]));
    const cert = id('certificate'), check = id('check'), test = id('test'), report = id('report');
    const prior = checks[i].reusedFrom;
    const removed = pipelines[i].join && !after[i].join;
    Object.assign(records[i], { removed, equal: comparison[i].equal, policy });
    evidence.push(`${iri(plan)} a prov:Plan . ${iri(snapshot)} a d:Snapshot, prov:Entity .
${check} a prov:Activity ; prov:used ${iri(snapshot)}${prior ? ', ' + iri(prior) : ''} .
${cert} a prov:Entity ; d:unique ${checks[i].unique} ; prov:wasGeneratedBy ${check} .
${next} a prov:Plan .
${test} a prov:Activity ; prov:used ${iri(plan)}, ${next}, ${iri(snapshot)}, ${cert}, ${iri(policy)}, ${iri(bundle)} .
${report} a prov:Entity ; prov:wasGeneratedBy ${test} ; d:baseline ${iri(plan)} ; d:candidate ${next} ; d:equal ${comparison[i].equal} ; d:removedJoin ${removed} ; d:policy ${iri(policy)} .`);
  }
  evidence.push(`${iri(run + '#benchmark')} a prov:Activity ; prov:used ${iri(bundle)} .
${iri(timing)} prov:wasGeneratedBy ${iri(run + '#benchmark')} .
${iri(run + '#decision')} a prov:Activity ; prov:used ${reports}, ${iri(policy)} .
${iri(run + '#result')} a prov:Entity ; prov:wasGeneratedBy ${iri(run + '#decision')} ; d:outcome ${json(outcome)} .`);
  return { run, records, selected, tables, plans, pipelines, graph, queries, search, control, candidate, after,
    checks, history, transfer, reconsider, context, comparison, equal, blocked, outcome, execution, evidence: evidence.join('\n'),
    environment: globalThis.navigator?.userAgent, at: new Date().toISOString() };
}
