import { prefix, facts, queries, historyQuery, transferQuery, reviewQuery } from './graph.js';
import { example } from './plan.js';
import { invariantQuery, loop, loopExample } from './loop.js';
import { diagram } from '../course/diagrams.js';

export const names = {
  unused: 'Unused expression', duplicate: 'Repeated expression', constant: 'Constant arithmetic',
  scan: 'Shared read', join: 'Self-join', exchange: 'Repeated exchange'
};
const prompts = {
  unused: ['Find every unused expression.', 'Bind d:expression and d:slot. Exclude slots emitted by that plan with FILTER NOT EXISTS.'],
  duplicate: ['Return each later emitted expression with an identical earlier emitted formula.', 'Join two expressions on d:formula and require both slots in d:emit. Compare the slot numbers.'],
  constant: ['Find emitted operators with no field reads.', 'Require d:operator and exclude any d:reads triple for the expression.'],
  scan: ['Return later pipelines that read an earlier table.', 'Match the same d:table and compare d:index values.'],
  join: ['Find self-joins on id that keep only left fields.', 'Match d:left and d:right to one table and check d:key and d:side.'],
  exchange: ['Find consecutive exchanges with the same partition count.', 'Follow d:outer and d:input. Use the same variable for both d:partitions values.']
};
const slots = prefix + `SELECT ?plan ?position ?slot WHERE {
  ?plan d:output ?output .
  ?output d:position ?position ; d:sourceSlot ?slot .
} ORDER BY ?plan ?position`;
const variants = [
  example.pipelines,
  [{ table: 'a', join: false, partitions: [4,2], expressions: [['+',3,'x']], emit: [2,2,0] }],
  [{ table: 't', join: false, partitions: [], expressions: [7], emit: [2] },
    { table: 't', join: true, partitions: [3,3], expressions: [['+',1,2],['+',1,2],['+',1,2],['*',2,'id']], emit: [4,3,2,3] }]
].map(facts);
export function exercise(key) {
  let ref, prompt, hint, tests = variants;
  if (key === 'slots') {
    ref = slots;
    prompt = 'Return ?plan, ?position and ?slot for every output position.';
    hint = 'Follow d:output to d:position and d:sourceSlot.';
  } else if (key === 'invariant') {
    ref = invariantQuery;
    prompt = 'Return ?expression when none of its operands is the loop variable.';
    hint = 'Follow d:body and d:writes, then exclude expressions that read the written variable.';
    tests = [loopExample, loopExample.replace('base','x')].map(s => loop(s, [], 2, 1).graph);
  } else if (key === 'transfer' || key === 'change') {
    const reuse = key === 'transfer';
    ref = reuse ? transferQuery : reviewQuery;
    prompt = reuse ? 'Return each new self-join index and the prior report supporting a removal on the same snapshot.' :
      'Return each prior report without a current match on baseline, snapshot and policy.';
    hint = reuse ? 'Match d:removedJoin and d:equal to true. Follow the test to a positive key certificate. Require different baselines.' :
      'Follow the decision to each report, then its test to the snapshot. Exclude matching pipelines with FILTER NOT EXISTS.';
    tests = [];
  } else if (key === 'evidence') {
    ref = historyQuery;
    prompt = 'Return the report, baseline plan, snapshot, uniqueness, equality, join removal and policy.';
    hint = 'Follow prov:wasGeneratedBy and prov:used. Look for a d:Snapshot and a certificate with d:unique.';
    tests = [];
  } else if (Object.hasOwn(queries,key)) {
    ref = queries[key];
    [prompt,hint] = prompts[key];
    const bySlot = ['unused','duplicate','constant'].includes(key);
    if (!bySlot) ref = ref.replace('?plan ?slot WHERE','?plan WHERE').replace('ORDER BY ?plan ?slot','ORDER BY ?plan');
    prompt += bySlot ? ' Return ?plan and ?slot once per match.' : ' Return each ?plan once.';
  } else return null;
  return { ref, hint, prompt, tests, starter: ref.slice(0, ref.indexOf('{') + 1) + '\n  \n}' };
}

const formula = e => Array.isArray(e) ? [e[1],e[0],e[2]].join(' ') : String(e);
export function scene(key, input, index, result, program) {
  if (key === 'invariant' || key === 'motion') {
    if (!program) return diagram([['Loop','requires','Valid input']]);
    const [a,,b] = program.formula.split(' ');
    return diagram([['Output','reads','x'],['Output','reads',program.formula],
      ['Loop','writes','x'], ...[...new Set([a,b])].map(n => [program.formula,'reads',n])]);
  }
  if (!input) return diagram([['Plan','requires','Valid input']]);
  const p = input.pipelines[index], id = 'p' + index;
  const source = p.table + ' · ' + input.tables[p.table].length + ' rows';
  const read = [[id,'reads',source]];
  if (key === 'scan') return diagram(input.pipelines.map((plan,i) => ['p'+i,'reads',plan.table]));
  if (key === 'slots') {
    return diagram(p.emit.map((slot,position) => [
      'Output ' + position, 'sourceSlot', 'Slot ' + slot + ' · ' +
        (slot < 2 ? ['id','x'][slot] : formula(p.expressions[slot-2]))
    ]).concat(p.emit.map((_,i) => [id,'output','Output ' + i])));
  }
  if (['unused','duplicate','constant'].includes(key)) {
    const edges = p.expressions.map((e,j) => [id, p.emit.includes(j+2) ? 'emits' : 'computes', (j+2) + ' · ' + formula(e)]);
    if (key === 'constant' && p.expressions.length <= 6) {
      p.expressions.forEach((e,j) => {
        if (!Array.isArray(e)) return;
        for (const field of new Set(e.slice(1).filter(a => typeof a === 'string'))) {
          edges.push([(j+2) + ' · ' + formula(e),'reads',field]);
        }
      });
    }
    for (const k of [0,1]) if (p.emit.includes(k)) edges.push([id,'emits',k ? '1 · x' : '0 · id']);
    return diagram(edges.length ? edges : read);
  }
  if (key === 'join' || key === 'failure') {
    const edges = p.join ? [[id,'projects','Inner join on id'],['Inner join on id','left',source],['Inner join on id','right',source]] : read;
    const row = result?.blocked.find(b => b.i === index);
    if (row) edges.push(['Join · ' + row.before + ' rows','from',id],['Scan · ' + row.after + ' rows','from',source]);
    return diagram(edges);
  }
  if (!result || key === 'input' || key === 'exchange' || key === 'challenge') {
    let last = source;
    const edges = [];
    if (p.join) { edges.push(['Self-join','input',last]); last = 'Self-join'; }
    p.partitions.forEach((n,j) => {
      const next = 'Scatter ' + (j+1) + ' · ' + n + ' buckets';
      edges.push([next,'input',last]); last = next;
    });
    edges.push([id + ' · Project','input',last]);
    return diagram(edges);
  }
  const after = result.after[index], check = result.checks[index];
  if (key === 'build') return diagram([['Candidate','basedOn',id],
    [id,'emit',JSON.stringify(p.emit)],['Candidate','emit',JSON.stringify(after.emit)],
    ['Candidate','join',String(after.join)],['Candidate','exchanges',String(after.partitions.length)]]);
  if (key === 'control') return diagram(['arrays','rdf','prov'].map(m =>
    [m,'finds',result.search.result[m].hits.length + ' matches']));
  if (['timing','work'].includes(key)) return diagram([
    ['Timing samples','wasGeneratedBy','Benchmark'],['Benchmark','used','Batch'],
    ['Batch','includes','Original plans'],['Batch','includes','Candidate plans'],
    ['Batch','includes',source]]);
  const edges = [[id + ' report','wasGeneratedBy','Output test'],['Output test','used',source],
    ['Output test','used','Key certificate'],['Key certificate','wasGeneratedBy','Key check'],['Key check','used',source]];
  if (key === 'verify') edges.push(['Output test','used','Baseline'],['Output test','used','Candidate']);
  else edges.push(['Decision','used',id + ' report'],['Decision','used','Rule policy']);
  if (check.reusedFrom) edges.push(['Key check','used','Previous report']);
  return diagram(edges);
}

export function prediction(result) {
  return result.candidate.decisions.map(d =>
    ['p'+d.i,d.rule,d.slot || '-', d.status === 'Applied' ? 'apply' : d.status === 'Skipped' ? 'skip' : 'block'].join(' ')).sort();
}
