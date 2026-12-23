import { diagram, question } from '../src/lib/course/diagrams.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import ox from 'oxigraph';
import { compareMethods, evaluate, pairs, refresh, select, turtle, query } from '../src/lib/course/workload.js';
import { contract, counterfactual, dependency, enumerate, equivalence, gradePortfolio,
  gradeQuery, invalidation, traceImpact, tasks } from '../src/lib/course/practice.js';

const read = file => JSON.parse(fs.readFileSync('data/course/' + file + '.json', 'utf8'));
const data = read('runs');
test('curriculum integrity', () => {
  const courses = read('lessons');
  assert.equal(courses.length, 16);
  assert.equal(courses.flatMap(c => c.lessons).length, 124);
  for (const c of courses) {
    assert.ok(c.title && c.section && c.goal && c.task);
    assert.equal(new Set(c.lessons.map(l => l.title)).size, c.lessons.length);
    for (const l of c.lessons) {
      assert.ok(l.title && l.case && l.question && l.why && l.options[l.answer]);
      assert.equal(new Set(l.options).size, 2);
    }
  }
});
test('each engine recording agrees with the logical plan', () => {
  assert.equal(data.recordings.length, 42);
  for (const v of [1,2]) {
    const jobs = select(data,v);
    assert.equal(jobs.length,20);
    for (const job of jobs) {
      const runs = data.recordings.filter(r => r.version === v && r.job === job.id);
      assert.ok(runs.some(r=>r.engine === job.engine));
      assert.equal(runs.length, job.id === 'p00' && v === 2 ? 3 : 1);
      for (const run of runs) {
        assert.equal(run.ms.length,3);
        assert.ok(run.ms.every(t => Number.isFinite(t) && t >= 0));
        assert.deepEqual(evaluate(job, data.tables[job.table]), run.rows);
      }
    }
  }
});
test('pair discovery, fresh evidence and two-version grading', () => {
  for (const v of [1,2]) {
    const methods = compareMethods(data,v,ox);
    assert.equal(methods.length,4);
    assert.ok(methods.every(m=>m.matches.length === (v === 2 ? 6 : 5) && m.times.length===4));
    assert.equal(pairs(data,v).filter(p=>p.reason==='Share').length, v === 2 ? 5 : 4);
    assert.equal(query(ox, turtle(data,v,false),tasks[1][1]).length, 0);
    for (const [i,t] of tasks.entries()) assert.ok(gradeQuery(ox,data,v,i,t[1]).replay);
  }
  const fixed = gradeQuery(ox,data,2,0,'SELECT ?table ?status WHERE { VALUES (?table ?status) { (c:orders_0 1) } }');
  assert.ok(fixed.matches && !fixed.replay);
  assert.equal(pairs(data,2,2,0.5)[4].reason,'No cost reduction');
});
test('all refresh paths match a complete recalculation', () => {
  for (const t of Object.keys(data.tables)) for (const c of data.columns.keys()) {
    for (const op of ['edit','append','delete']) for (const missing of [true,false]) {
      const [full,table,part] = refresh(data,t,c,op,missing);
      assert.ok(full.equal && table.equal && part.equal);
      assert.equal(full.rerun.length,40);
      assert.equal(table.rerun.length,4);
      if (missing) assert.deepEqual(part.rerun, table.rerun);
      else if (op==='edit') assert.equal(part.rerun.length,[1,1,2,2,0][c]);
    }
  }
});
test('contract, counterfactual and search cases', () => {
  assert.equal(contract([1,1,3]).rows.length,5);
  assert.equal(contract([1,null,3]).equal,false);
  assert.ok(contract([1,2,3]).equal);
  assert.equal(dependency(2,0).original,'ZeroDivisionError');
  assert.equal(dependency(2,1).reuseProduct,40);
  assert.ok(invalidation(['workers']).filter(x=>x.repeat).map(x=>x.claim).join() === 'timing,decision');
  const original = JSON.stringify(data);
  const {before,after} = counterfactual(data,'p00',1);
  assert.equal(after[0][1]-before[0][1],3);
  assert.equal(JSON.stringify(data),original);
  for (const i of [1,2,3]) assert.ok(equivalence(i).some(([,a,b])=>a!==b));
  assert.deepEqual([0,1,2].map(k=>enumerate(k).winner.cost),[3,0,3]);
  assert.deepEqual(enumerate(2).winner.rules,[]);
});
test('held-out cases detect every omitted condition and unsafe choices', () => {
  const answers = pairs(data).map(p=>p.reason), all=[0,1,2,3];
  for (let seed=0;seed<5;seed++) {
    const grade = check => gradePortfolio(data,answers,check,seed,1,['p01/0']);
    assert.equal(grade(all).score,21);
    for (const c of all) assert.equal(grade(all.filter(x=>x!==c)).score,19);
    assert.deepEqual(grade(all).changed,['orders_0']);
  }
  const bad = gradePortfolio(data,answers.map(()=>'Share'),[],9,1,[]);
  assert.ok(!bad.exact && bad.unsafe===4 && bad.differences===2);
});

test('PROV paths agree with the explicit dependencies, including transitive decisions', () => {
  for (const changed of [[], ['rows'], ['workers'], ['code'], ['policy'], ['arithmetic','engine']]) {
    const trace = traceImpact(ox,changed);
    assert.deepEqual(trace.reports,invalidation(changed).filter(x=>x.repeat).map(x=>x.claim).sort());
  }
  assert.deepEqual(traceImpact(ox,['arithmetic']).reports,['decision','proof']);
});
test('an unseen compact program is searched and unsupported operations fail closed', () => {
  const input = {tables:{example:[[1,2],[3,4]]},pipelines:[
    {table:'example',join:false,partitions:[],expressions:[['+',5,7],['*','x',2]],emit:[2]}]};
  const result = enumerate(0,JSON.stringify(input));
  assert.deepEqual(result.winner.rules,['unused','constant']);
  assert.equal(result.winner.cost,0);
  input.pipelines[0].expressions[1][0]='/';
  assert.throws(()=>enumerate(0,JSON.stringify(input)));
});

test('all lesson diagrams are distinct, connected and queryable', () => {
  const graphs = new Set();
  for (const {lessons} of read('lessons')) for (const {focus, edges, title} of lessons) {
    assert.ok(focus && edges.length >= 2, title);
    const graph = diagram(edges);
    assert.ok(!graphs.has(graph), title);
    graphs.add(graph);
    const nodes = new Set([edges[0][0]]);
    for (let i=0; i<edges.length; i++) for (const [s,,o] of edges) {
      if (nodes.has(s) || nodes.has(o)) { nodes.add(s); nodes.add(o); }
    }
    assert.equal(nodes.size, new Set(edges.flatMap(([s,,o]) => [s,o])).size, title);
    const store = new ox.Store();
    store.load(graph, {format:'text/turtle'});
    const labels = store.query(question(edges).ref).map(r => r.get('label').value);
    const expected = edges.filter(([s,p]) => s === edges[0][0] && p === edges[0][1]).map(e => e[2]);
    assert.deepEqual(labels.sort(), expected.sort(), title);
  }
});
