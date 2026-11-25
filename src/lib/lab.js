// SPARQL lab: oxigraph (WebAssembly) is imported only when a dataset lesson opens
import { reason } from './reasoner.js';
import { enc, isLit, litVal } from './ontology.js';

let ox = null;
export async function engine() {
  if (!ox) { const m = await import('oxigraph/web.js'); await m.default(); ox = m; }
  return ox;
}
export const INFERRED = 'urn:inferred';

export async function createLab() {
  const o = await engine();
  const store = new o.Store();
  const files = [];   // { graph, quads (N3) }
  const term = x => (x.startsWith('_:') ? o.blankNode(x.slice(2)) : isLit(x)
    ? (litVal(x).lang ? o.literal(litVal(x).v, litVal(x).lang) : o.literal(litVal(x).v, o.namedNode(litVal(x).dt || 'http://www.w3.org/2001/XMLSchema#string')))
    : o.namedNode(x));
  return {
    store,
    // quads parsed by N3; graph = named graph for this file
    add(graph, quads) {
      const g = o.namedNode(graph);
      for (const q of quads) store.add(o.quad(term(enc(q.subject)), o.namedNode(q.predicate.value), term(enc(q.object)), g));
      files.push({ graph, quads });
    },
    asserted() {
      return files.flatMap(f => f.quads.map(q => ({ s: enc(q.subject), p: q.predicate.value, o: enc(q.object) })));
    },
    // materialise the reasoner's conclusions in <urn:inferred>; returns the reasoner result for explanations
    infer(ix, on) {
      store.update(`CLEAR SILENT GRAPH <${INFERRED}>`);
      const res = reason(ix, this.asserted(), { inverse: false });
      if (on) { const g = o.namedNode(INFERRED); for (const f of res.facts.values()) if (f.rule !== 'asserted') store.add(o.quad(term(f.s), o.namedNode(f.p), term(f.o), g)); }
      return res;
    },
    query(q) { return store.query(q, { use_default_graph_as_union: true }); },
    size() { return store.size; },
  };
}

// result rows -> arrays of display strings; CONSTRUCT -> s p o rows; ASK -> one boolean row
export function rows(result) {
  if (typeof result === 'boolean') return { cols: ['ask'], rows: [[String(result)]] };
  if (result.length && result[0].subject) return { cols: ['s', 'p', 'o'], rows: result.map(t => [t.subject, t.predicate, t.object].map(v => v.value)) };
  const cols = [...new Set(result.flatMap(r => [...r.keys()]))];
  return { cols, rows: result.map(r => cols.map(c => (r.get(c) ? r.get(c).value : ''))) };
}
const perms = a => (a.length < 2 ? [a] : a.flatMap((x, i) => perms([...a.slice(0, i), ...a.slice(i + 1)]).map(p => [x, ...p])));
// row order, column names and column order are free; one column permutation must fit every row
export function compare(mine, ref) {
  const k = r => r.join('\u0000');
  const count = rs => rs.reduce((m, r) => m.set(k(r), (m.get(k(r)) || 0) + 1), new Map());
  const colsOk = mine.cols.length === ref.cols.length;
  const b = count(ref.rows);
  let best = null;
  for (const p of colsOk ? perms([...ref.cols.keys()]) : [[...mine.cols.keys()]]) {
    const moved = mine.rows.map(r => p.map(i => r[i]));
    const a = count(moved);
    const missing = ref.rows.filter(r => (a.get(k(r)) || 0) < b.get(k(r)));
    const extra = moved.filter(r => (b.get(k(r)) || 0) < a.get(k(r)));
    if (!best || missing.length + extra.length < best.missing.length + best.extra.length) best = { missing, extra };
    if (!missing.length && !extra.length) break;
  }
  return { ok: colsOk && !best.missing.length && !best.extra.length && mine.rows.length === ref.rows.length, colsOk, ...best };
}
