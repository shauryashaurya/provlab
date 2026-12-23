import { directSearch } from '../discovery/graph.js';
import { rewrite, execute, compareOutputs } from '../discovery/experiment.js';
import { decode, parse } from '../discovery/plan.js';
import { pairs, refresh, select, evaluate, filterOf, query, turtle, totals as totalsAll } from './workload.js';

// Use the original expression interpreter and rule implementation from #discover.
export function enumerate(kind, input) {
  const formulas = [
    [['*', 'x', 3], ['+', 1, 2], ['*', 'x', 3], ['+', 'x', 2]],
    [['+', 1, 2], ['+', 1, 2]],
    [['+', 'x', 2]]
  ][kind];
  let p = { table: 't', join: false, partitions: [], expressions: formulas,
    emit: [[2, 3, 4], [2, 3], [2]][kind] };
  let tables = { t: [[1, 4], [2, -3], [3, 8]] };
  if (input !== undefined) {
    const doc = parse(input);
    if (doc.pipelines.length !== 1) throw Error('Supply one pipeline to compare the three expression rules.');
    p = doc.pipelines[0];
    tables = doc.tables;
  }
  const original = execute([p], tables);
  const opportunities = directSearch([p]);
  const alternatives = Array.from({ length: 8 }, (_, mask) => {
    const rules = ['unused', 'duplicate', 'constant'].filter((_, i) => mask & (1 << i));
    const candidate = rewrite([p], opportunities, [true], rules);
    const output = execute(candidate.plans.map(decode), tables);
    const [check] = compareOutputs(original.outputs, output.outputs);
    return { rules, cost: output.work.arithmetic, equal: check.equal, plan: candidate.plans[0] };
  });
  const winner = alternatives.filter(x => x.equal).sort((a,b) => a.cost - b.cost || a.rules.length - b.rules.length)[0];
  return { p, tables, alternatives, winner };
}

export function dependency(x, divisor) {
  const first = x * 10, next = (x + 1) * 10;
  const guarded = value => divisor === 0 ? 'ZeroDivisionError' : value;
  return { original: guarded(first + next), deleteDivision: first + next, reuseProduct: guarded(first + first) };
}

export function contract(keys) {
  const rows = keys.flatMap(k => keys.filter(v => v !== null && k === v));
  return { rows, unique: new Set(keys).size === keys.length, required: !keys.includes(null),
    equal: compareOutputs([keys.map(k => [k])], [rows.map(k => [k])])[0].equal };
}

export function counterfactual(data, id, change) {
  const job = select(data, 2).find(j => j.id === id);
  const rows = data.tables[job.table], before = evaluate(job, rows);
  const modified = structuredClone(rows);
  if (change === 1) modified[0][2] += 3;
  if (change === 2) modified.push(...rows);
  if (change === 0) {
    // Bypass the predicate in the local model. Preserve the original plan.
    return { before, after: totalsAll(job, rows), read: [rows.length, rows.length] };
  }
  return { before, after: evaluate(job, modified), read: [rows.length, modified.length] };
}

// Dependencies are explicit. A changed premise can affect a downstream
// decision without requiring a new proof under unchanged arithmetic semantics.
export const dependencies = {
  proof: ['code', 'arithmetic'], uniqueness: ['rows'], tests: ['code', 'rows', 'engine'],
  timing: ['code', 'rows', 'engine', 'workers'], decision: ['proof', 'uniqueness', 'tests', 'timing', 'policy']
};
export function invalidation(changed) {
  const stale = new Set(changed);
  let previous;
  do {
    previous = stale.size;
    for (const [claim, inputs] of Object.entries(dependencies)) if (inputs.some(x => stale.has(x))) stale.add(claim);
  } while (previous !== stale.size);
  return Object.entries(dependencies).map(([claim, inputs]) => ({
    claim, inputs, affected: inputs.filter(x => stale.has(x)), repeat: stale.has(claim)
  }));
}

export function equivalence(kind) {
  if (kind === 0) return [-3, 0, 1, 7].map(x => [String(x), x + 3, 3 + x]);
  if (kind === 1) return [1, 2, 5].map(x => [String(x), (1e16 - 1e16) + x, 1e16 + (-1e16 + x)]);
  if (kind === 2) return [null, 1, 3].map(x => [String(x), x === null ? 'drop' : 'keep', 'keep']);
  return [[1, 1], [1, 2], [2, 3, 2]].map(xs => [JSON.stringify(xs), xs.length, new Set(xs).size]);
}

export const tasks = [
  ['List the input table and status value used by p01. Return ?table and ?status.',
   'SELECT ?table ?status WHERE { c:p01 c:source ?table ; c:status ?status }'],
  ['Find the result obtained from the p01 plan through a recorded activity. Return ?result.',
   'SELECT ?result WHERE { c:p01 c:plan ?plan . ?result prov:wasGeneratedBy/prov:used ?plan }'],
  ['List matching filter pairs. Return ?a and ?b once per pair in increasing identifier order. Ignore access, windows and cost.',
   'SELECT ?a ?b WHERE { ?a c:source ?t ; c:status ?v . ?b c:source ?t ; c:status ?v . FILTER(STR(?a) < STR(?b)) }'],
  ['Return ?a and ?b for pairs with the same source, filter, scope and window. Use increasing identifier order. Ignore cost.',
   'SELECT ?a ?b WHERE { ?a c:source ?t ; c:status ?v ; c:scope ?s ; c:window ?w . ?b c:source ?t ; c:status ?v ; c:scope ?s ; c:window ?w . FILTER(STR(?a) < STR(?b)) }']
];
export function gradeQuery(ox, data, version, index, text) {
  const run = (v, q) => query(ox, turtle(data, v), q);
  const norm = rs => rs.map(r => JSON.stringify(Object.entries(r).sort())).sort().join('\n');
  const rows = run(version, text);
  const matches = norm(rows) === norm(run(version, tasks[index][1]));
  const second = 3 - version;
  const replay = matches && norm(run(second, text)) === norm(run(second, tasks[index][1]));
  return { rows, matches, replay };
}

export const reasons = ['Share', 'Different filters', 'Different access scopes', 'Different refresh windows',
  'No cost reduction'];
export const criteria = ['Same predicate', 'Same access scope', 'Same refresh window', 'Strict cost reduction'];
export function decide(pair, checks) {
  return (!checks.includes(0) || pair.status[0] === pair.status[1]) &&
    (!checks.includes(1) || pair.scopes[0] === pair.scopes[1]) &&
    (!checks.includes(2) || pair.windows[0] === pair.windows[1]) &&
    (!checks.includes(3) || pair.after < pair.before);
}

// The test batch changes row values and the mapping from each table to a
// constraint. Nothing outside this function uses its assignments as answers.
export function heldOut(data, seed) {
  const other = structuredClone(data);
  for (let i = 0; i < 10; i++) {
    const variant = (i + seed) % 5;
    const rows = other.tables['orders_' + i];
    rows.forEach((r, k) => {
      r[2] += (seed + k) % 9;
      r[3] = variant === 4 ? 1 : Number((k + seed) % 3 === 0);
    });
    const [a, b] = other.jobs.filter(j => j.version === 2 && j.table === 'orders_' + i);
    b.status = variant === 1 ? 0 : 1;
    b.window = variant === 3 ? 'evening' : a.window;
    b.scope = variant === 2 ? 'restricted' : a.scope;
  }
  return other;
}

export function gradePortfolio(data, answers, checks, seed, changeColumn, chosenBlocks) {
  const visible = pairs(data);
  const test = pairs(heldOut(data, seed));
  const decisions = visible.map((p, i) => ({ ...p, answer: answers[i], right: p.reason === answers[i] }));
  const unseen = test.map(p => ({ ...p, recommended: decide(p, checks), right: decide(p, checks) === (p.reason === 'Share') }));
  const strategies = refresh(data, 'orders_0', changeColumn);
  const blocks = strategies[2].rerun;
  const exact = JSON.stringify([...chosenBlocks].sort()) === JSON.stringify([...blocks].sort());
  const shared = decisions.filter(p => p.answer === 'Share');
  const unsafe = shared.filter(p => !p.equal || p.scopes[0] !== p.scopes[1] || p.windows[0] !== p.windows[1]);
  return { seed, decisions, checks, unseen, strategies, chosenBlocks, changeColumn, exact,
    score: decisions.filter(p => p.right).length + unseen.filter(p => p.right).length + Number(exact),
    missed: decisions.filter(p => p.answer !== 'Share' && p.reason === 'Share').length,
    unsafe: unsafe.length, differences: shared.filter(p => !p.equal).length,
    modelSaving: shared.reduce((n,p) => n + p.before - p.after, 0),
    changed: pairs(data, 1).filter((pair, i) => pair.reason !== visible[i].reason).map(p => p.table),
    sources: select(data, 2).map(j => ({ id: j.id, filter: filterOf(j) })) };
}

// A declared example history. The old reports remain true of their original inputs.
// The traversal asks which would need review for a proposed change.
export function traceImpact(ox, changed) {
  const inputs = new Set(Object.values(dependencies).flat().filter(k => !Object.hasOwn(dependencies, k)));
  if (!changed.every(k => inputs.has(k))) throw Error('Unknown change.');
  const lines = ['PREFIX c: <urn:provlab:course:>', 'PREFIX prov: <http://www.w3.org/ns/prov#>'];
  for (const item of inputs) lines.push('c:' + item + ' a prov:Entity .');
  for (const [claim, used] of Object.entries(dependencies)) {
    lines.push(`c:${claim} a prov:Entity ; prov:wasGeneratedBy c:${claim}Run .
c:${claim}Run a prov:Activity ; prov:used ${used.map(k => 'c:' + k).join(', ')} .`);
  }
  const graph = lines.join('\n');
  const sparql = `SELECT DISTINCT ?report WHERE {
  VALUES ?changed { ${changed.map(k => 'c:' + k).join(' ')} }
  ?report (prov:wasGeneratedBy/prov:used)+ ?changed .
}`;
  const reports = query(ox, graph, sparql).map(r => r.report.split(':').pop().slice(0,-1)).sort();
  const control = invalidation(changed).filter(x => x.repeat).map(x => x.claim).sort();
  if (JSON.stringify(reports) !== JSON.stringify(control)) throw Error('Dependency traversals disagree.');
  return { graph, sparql, reports };
}
