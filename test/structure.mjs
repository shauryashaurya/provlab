// Checks the graph layout and the curriculum structure against the real ontology and source files
import fs from 'fs';
import { Parser } from 'n3';
import { buildIndex, enc, local, isLit } from '../src/lib/ontology.js';
import { reason } from '../src/lib/reasoner.js';
import { applyPatch, sourceBase } from '../src/lib/sources.js';
import { graphData, layoutGraph } from '../src/lib/graph.js';
import { LEVELS, TIERS, DATASET } from './load-data.mjs';
const LESSONS = TIERS.t0.lessons;

const REPO = (process.env.PROV_REPO || '/tmp/w3cprov') + '/';
const ix = buildIndex(new Parser({ baseIRI: 'https://www.w3.org/ns/prov.ttl' }).parse(fs.readFileSync(REPO + 'namespace/releases/prov-20130430/prov.ttl', 'utf8')));
let failures = 0;
const check = (ok, msg) => { if (!ok) { failures++; console.log('FAIL ' + msg); } };

// every ontology term is taught exactly once
const taught = LEVELS.flatMap(l => l.groups.flatMap(g => g.terms));
const names = [...ix.terms.values()].map(t => t.iri.split('#')[1]);
for (const n of names) check(taught.filter(x => x === n).length === 1, `atlas must list ${n} exactly once`);
for (const n of taught) check(names.includes(n), `atlas lists unknown term ${n}`);
console.log(`atlas: ${LEVELS.length} levels, ${taught.length} of ${names.length} terms`);
console.log('transitive properties declared in prov.ttl:', ix.triples.filter(t => t.o.endsWith('#TransitiveProperty')).length);

// tier 0 examples come from W3C files, unless a goal is marked as a deliberate counterexample
const DIRS = ['ontology/khalid-jun-dropbox/eg16-journalism-simple-without-comments.ttl', 'ontology/khalid-jun-dropbox/eg16-journalism-qualified-usage.ttl',
  'examples/eg-25-extended-crime-file-example/rdf/extended-crime-file-pt1.ttl', 'examples/eg-25-extended-crime-file-example/rdf/extended-crime-file-pt2.ttl'];
const real = new Set();
for (const p of DIRS) for (const q of new Parser({ baseIRI: 'http://www.example.com/x' }).parse(fs.readFileSync(REPO + p, 'utf8'))) {
  const o = enc(q.object);
  real.add(`${local(q.subject.value)} ${q.predicate.value} ${isLit(o) ? JSON.parse(o).v : local(q.object.value)}`);
}
const show = x => (isLit(x) ? JSON.parse(x).v : local(x));
for (const [i, L] of LESSONS.entries()) {
  for (const g of L.goals) for (const a of g.solution) {
    if (g.counter || a.s.startsWith('_:') || a.o.startsWith('_:')) continue;
    check(real.has(`${show(a.s)} ${a.p} ${show(a.o)}`), `t0 L${i + 1}: not in the W3C files: ${show(a.s)} ${local(a.p)} ${show(a.o)}`);
  }
  // the seed must not already finish the lesson, and the shown solutions must
  let asserted = [...L.seed];
  const state = () => ({ ix, asserted, res: reason(ix, asserted, { inverse: L.goals.some(g => g.inverse) }) });
  for (const [j, g] of L.goals.entries()) {
    check(!g.check(state()), `t0 L${i + 1} goal ${j + 1} is already done before the learner acts`);
    asserted = [...(g.replace ? [] : asserted), ...g.solution];
    check(g.check(state()), `t0 L${i + 1} goal ${j + 1} is not reached by its solution`);
  }
}

// predictions have a valid answer and an explanation
for (const [id, list] of Object.values(TIERS).map(t => [t.id, t.lessons])) for (const [i, L] of list.entries()) {
  check(L.question && L.takeaway, `${id} L${i + 1} needs a question and a takeaway`);
  if (id !== 't0' || L.goals.length) check(L.predict && L.predict.options[L.predict.answer] && L.predict.why, `${id} L${i + 1} needs a valid prediction`);
}

// layout: no overlapping nodes, and history reads in one direction
const overlaps = ns => { let c = 0; for (let i = 0; i < ns.length; i++) for (let j = i + 1; j < ns.length; j++) if (Math.abs(ns[i].x - ns[j].x) < (ns[i].w + ns[j].w) / 2 && Math.abs(ns[i].y - ns[j].y) < (ns[i].h + ns[j].h) / 2) c++; return c; };
let drawn = 0;
for (const tier of DATASET) for (const [i, L] of tier.lessons.entries()) {
  const asserted = [];
  const drawnSources = L.sources.some(x => x.display) ? L.sources.filter(x => x.display) : L.sources;
  for (const s of drawnSources) {
    let text = fs.readFileSync((s.local ? 'data/' : REPO) + s.path, 'utf8'), q;
    try { q = new Parser({ baseIRI: sourceBase(s) }).parse(text); } catch { q = new Parser({ baseIRI: sourceBase(s) }).parse(applyPatch(text, s.patch)); }
    asserted.push(...q.map(x => ({ s: enc(x.subject), p: x.predicate.value, o: enc(x.object) })));
  }
  const data = graphData(ix, reason(ix, asserted), { showInferred: false, showGeneric: false, provOnly: true });
  for (const dir of ['LR', 'TB']) {
    const g = layoutGraph(data, { dir, labels: true });
    const pos = new Map(g.nodes.map(n => [n.id, n]));
    check(overlaps(g.nodes) === 0, `${tier.id} L${i + 1} ${dir}: ${overlaps(g.nodes)} overlapping nodes`);
    const axis = dir === 'LR' ? 'x' : 'y';
    const causal = g.links.filter(l => !l.agent && l.source !== l.target);
    const wrong = causal.filter(l => pos.get(l.target)[axis] >= pos.get(l.source)[axis]);
    check(wrong.length <= g.cycleEdges, `${tier.id} L${i + 1} ${dir}: ${wrong.length} causal edges run forward in time`);
    drawn += g.nodes.length;
  }
}
console.log(`layout: ${drawn} node placements checked`);
console.log(failures ? `STRUCTURE FAILURES: ${failures}` : 'structure ok');
process.exit(failures ? 1 : 0);
