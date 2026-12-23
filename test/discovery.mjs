import { readFileSync } from 'node:fs';
import { exercise, scene, prediction } from '../src/lib/discovery/lesson.js';
import { loop, loopExample, invariantQuery } from '../src/lib/discovery/loop.js';
import assert from 'node:assert/strict';
import test from 'node:test';
import ox from 'oxigraph';
import { compile, decode, example, newCase, parse } from '../src/lib/discovery/plan.js';
import { directSearch, facts, graphSearch, previousEvidence, queries } from '../src/lib/discovery/graph.js';
import { compareOutputs, execute, experiment, rewrite } from '../src/lib/discovery/experiment.js';

const run = (x, previous, selection) => experiment(ox, JSON.stringify(x), previous, selection);
const fresh = () => structuredClone(example);
test('discover all six rules from an uncaptured batch and execute the result', async () => {
  const r = await run(example);
  assert.deepEqual(r.candidate.decisions.map(d => d.rule).sort(), Object.keys(queries).sort());
  assert.deepEqual(r.after[0], { table: 'sales', join: false, partitions: [4], expressions: [['*', 'x', 3], 105], emit: [0, 2, 2, 3] });
  assert.deepEqual(r.execution.result.original.work, { scans: 3, comparisons: 9, routedRows: 6, arithmetic: 15 });
  assert.deepEqual(r.execution.result.rewritten.work, { scans: 1, comparisons: 0, routedRows: 3, arithmetic: 6 });
  assert.deepEqual(r.execution.result.rewritten.outputs[0], [[1, 12, 12, 105], [2, 21, 21, 105], [3, -6, -6, 105]]);
  assert.equal(r.equal, true);
  assert.equal(previousEvidence(ox, r).length, 2);
  assert.equal(r.search.samples.rdf.length, 6);
  assert.equal(r.execution.samples.original.length, 8);
  const replay = await run({ tables: r.tables, plans: r.plans });
  assert.deepEqual(replay.candidate, r.candidate);
});
test('history reuses a table check across code changes and invalidates it after a row edit', async () => {
  const a = await run(example);
  const doc = fresh();
  doc.pipelines[1].expressions[0][2] = 43;
  const b = await run(doc, a);
  assert.equal(b.history.filter(h => h.scope === 'Out of scope').length, 1);
  assert.ok(b.checks.every(c => c.reusedFrom));
  doc.tables.sales.push([1, 9]);
  const c = await run(doc, b);
  assert.ok(c.checks.every(check => !check.unique && !check.reusedFrom));
  assert.ok(c.history.every(h => h.scope === 'Out of scope'));
  assert.ok(c.after[0].join && c.equal);
  assert.deepEqual([c.blocked[0].before, c.blocked[0].after], [6, 4]);
  const d = await run(doc, c);
  assert.ok(d.checks[0].reusedFrom && d.after[0].join);
  await assert.rejects(run(doc, { ...a, records: [] }), /disagree/);
});
test('no match, empty input, repeated slots and a new table name', async () => {
  const p = { table: 't3', partitions: [1, 2], join: false, expressions: [['*', 3, 'id']], emit: [2, 2, 1] };
  const doc = { pipelines: [p], tables: { t3: [] } };
  assert.equal((await run(doc)).outcome, 'No change');
  p.expressions.push(['*', 2147483647, 2]);
  p.emit.push(3);
  assert.match((await run(doc)).candidate.decisions[0].status, /overflow/);
  doc.tables.t3.push([1, 2]);
  await assert.rejects(run(doc), /overflow/);
});
test('generated plans fit the profile and give the same results without PROV', async () => {
  let seed = 77;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 5; i++) {
    const doc = newCase(random);
    const result = await run(doc);
    assert.ok(result.equal);
    assert.deepEqual(result.control.comparison, result.comparison);
    assert.equal(result.plans[0].extensions[2].extensionFunction.name, 'equal:any_any');
  }
});
test('unsupported semantics fail closed', async () => {
  const plan = compile(example.pipelines[1]);
  plan.relations[0].root.input.project.input.read.filter = { literal: { boolean: false } };
  assert.throws(() => decode(plan), /Unsupported/);
  for (const patch of [{ emit: [-1] }, { table: 'missing' }, { partitions: [1.5] }, { join: null },
    { expressions: [['/', 'id', 0]] }, { expressions: [['+', 'z', 1]] }, { candidates: ['unused'] }]) {
    const doc = fresh();
    Object.assign(doc.pipelines[0], patch);
    assert.throws(() => parse(JSON.stringify(doc)));
  }
  await assert.rejects(run({ ...example, tables: { sales: [[null, 1]] } }), /signed/);
  assert.equal(compareOutputs([[[0], [0]]], [[[0]]])[0].equal, false);
  assert.equal(compareOutputs([[[0], [1]]], [[[1], [0]]])[0].equal, true);
});
test('all rule selections preserve outputs for new inputs, including overlapping matches', () => {
  const ps = fresh().pipelines;
  ps[0].expressions = [['+', 7, 3], ['+', 7, 3], 10, ['+', 7, 3], ['*', 'id', 'x']];
  ps[0].emit = [5, 3, 6, 3, 0, 4];
  const hits = graphSearch(ox, facts(ps)).hits;
  const key = xs => xs.map(x => JSON.stringify(x)).sort();
  assert.deepEqual(key(hits), key(directSearch(ps)));
  for (const sales of [[], [[-1, 4], [3, -2]], [[1, 0], [1, 3]]]) {
    const tables = { sales };
    const before = execute(ps, tables);
    const unique = new Set(sales.map(a => a[0])).size === sales.length;
    for (let mask = 0; mask < 64; mask++) {
      const selected = Object.keys(queries).filter((_, i) => mask & (1 << i));
      const r = rewrite(ps, hits, [unique, unique], selected);
      const next = execute(r.plans.map(decode), tables, r.shared);
      assert.ok(compareOutputs(before.outputs, next.outputs).every(c => c.equal));
    }
  }
});

test('positional output facts keep repeated fields', () => {
  const p = fresh().pipelines[0];
  p.emit = [2,0,2];
  const store = new ox.Store();
  store.load(facts([p]), { format:'text/turtle' });
  const rows = store.query(exercise('slots').ref);
  assert.deepEqual(rows.map(r => r.get('slot').value), ['2','0','2']);
});

test('all discovery lessons have guidance and a working diagram before and after a run', async () => {
  const lessons = JSON.parse(readFileSync('src/lib/discovery/lessons.json'));
  const doc = fresh(), r = await run(doc), program = loop(loopExample, [1,2,3], 12, 2);
  assert.equal(new Set(lessons.map(l => l.key)).size, 20);
  for (const lesson of lessons) {
    assert.ok(lesson.case && lesson.body && lesson.focus && lesson.question && lesson.takeaway && lesson.options[lesson.answer]);
    for (const result of [null, r]) {
      const store = new ox.Store();
      store.load(scene(lesson.key, doc, 0, result, program), {format:'text/turtle'});
      assert.ok(store.size > 4);
    }
    const task = exercise(lesson.key);
    if (!task) continue;
    for (const graph of [r.evidence, ...task.tests]) {
      const store = new ox.Store();
      store.load(graph, {format:'text/turtle'});
      assert.ok(Array.isArray(store.query(task.ref)));
    }
  }
  assert.equal(prediction(r).length, 6);
});

test('loop motion preserves values and rejects varying or partial expressions', () => {
  const move = loop(loopExample, [1,2,3], 12, 2);
  assert.deepEqual(move.moved.out, [14,28,42]);
  assert.equal(move.original.evaluations, 3);
  assert.equal(move.moved.evaluations, 1);
  assert.ok(move.equal && move.invariant && move.total);
  const varying = loop(loopExample.replace('tax','x'), [1,2,3], 12, 2);
  assert.equal(varying.moved, null);
  for (const item of [move, varying]) {
    const store = new ox.Store();
    store.load(item.graph, { format:'text/turtle' });
    assert.equal(!!store.query(invariantQuery).length, item.invariant);
  }
  const divide = loopExample.replace('+','//');
  const empty = loop(divide, [], 12, 0);
  assert.equal(empty.original.error, null);
  assert.equal(empty.moved.error, 'ZeroDivisionError');
  assert.equal(empty.candidate, divide);
  assert.equal(empty.equal, false);
  assert.deepEqual(loop(divide, [2], -3, 2).moved.out, [-4]);
  assert.throws(() => loop(loopExample + '\nprint(42)', [], 2, 0), /three lines/);
  assert.throws(() => loop(loopExample, [1e6], 2, 0), /whole numbers/);
});

test('only successful previous removals transfer, and scope responds to policy, code and row edits', async () => {
  const doc = fresh(), a = await run(doc);
  doc.pipelines[0].emit[0] = 1;
  const b = await run(doc,a);
  assert.deepEqual(b.transfer,[{ i:0, rule:'join', prior:a.records[0].report }]);
  assert.deepEqual(b.reconsider,[a.records[0].report]);
  assert.equal(b.checks[0].reusedFrom,a.records[0].report);
  assert.notEqual(b.records[0].report,a.records[0].report);
  const c = await run(doc,b,[]);
  assert.equal(c.transfer.length,0);
  assert.equal(c.reconsider.length,2);
  assert.equal(c.outcome,'No change');
  assert.ok(c.checks.every(k => k.reusedFrom));
  const d = await run(example,c);
  assert.equal(d.transfer.length,0);
  assert.ok(d.checks[0].reusedFrom);
  doc.tables.sales.push([1,13]);
  const e = await run(doc,d);
  assert.equal(e.transfer.length,0);
  assert.equal(e.reconsider.length,2);
  assert.equal(e.blocked[0].before,6);
  assert.equal(e.blocked[0].after,4);
});
