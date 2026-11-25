// Forward chaining over the user's statements with schema axioms read from the ontology.
// Rules (names from the OWL 2 RL profile): prp-dom, prp-rng, prp-spo1, prp-spo2, cax-sco, prp-inv.
import { NS, TYPE, isLit } from './ontology.js';
const R = NS.rdfs, O = NS.owl;

export const RULES = {
  'prp-dom': 'rdfs:domain types the subject',
  'prp-rng': 'rdfs:range types the object',
  'prp-spo1': 'a sub-property statement implies the super-property statement',
  'prp-spo2': 'owl:propertyChainAxiom: a two-step path implies the binary statement',
  'cax-sco': 'membership of a subclass implies membership of the superclass',
  'prp-inv': 'owl:inverseOf adds the reverse statement',
};

export const key = (s, p, o) => s + '\u0001' + p + '\u0001' + o;

export function reason(ix, asserted, { inverse = false } = {}) {
  const facts = new Map();
  const bySP = new Map(), byPO = new Map();
  const queue = [];
  const add = (s, p, o, rule, because, axiom) => {
    const k = key(s, p, o);
    if (facts.has(k)) return;
    const f = { s, p, o, rule, because, axiom, k };
    facts.set(k, f); queue.push(f);
    (bySP.get(s + ' ' + p) || bySP.set(s + ' ' + p, []).get(s + ' ' + p)).push(f);
    (byPO.get(p + ' ' + o) || byPO.set(p + ' ' + o, []).get(p + ' ' + o)).push(f);
  };
  for (const a of asserted) add(a.s, a.p, a.o, 'asserted', [], null);
  const iris = xs => xs.filter(x => !x.startsWith('_:') && !isLit(x));
  const firstOf = new Map(), secondOf = new Map();
  for (const c of ix.chains) {
    (firstOf.get(c.first) || firstOf.set(c.first, []).get(c.first)).push(c);
    (secondOf.get(c.second) || secondOf.set(c.second, []).get(c.second)).push(c);
  }
  while (queue.length) {
    const f = queue.shift();
    const { s, p, o } = f;
    if (p === TYPE) {
      for (const d of iris(ix.objs(o, R + 'subClassOf'))) add(s, TYPE, d, 'cax-sco', [f.k], [o, 'rdfs:subClassOf', d]);
      continue;
    }
    for (const c of iris(ix.objs(p, R + 'domain'))) add(s, TYPE, c, 'prp-dom', [f.k], [p, 'rdfs:domain', c]);
    if (!isLit(o)) for (const c of iris(ix.objs(p, R + 'range'))) add(o, TYPE, c, 'prp-rng', [f.k], [p, 'rdfs:range', c]);
    for (const q of iris(ix.objs(p, R + 'subPropertyOf'))) add(s, q, o, 'prp-spo1', [f.k], [p, 'rdfs:subPropertyOf', q]);
    if (inverse && !isLit(o)) for (const q of [...ix.objs(p, O + 'inverseOf'), ...ix.subjs(O + 'inverseOf', p)]) add(o, q, s, 'prp-inv', [f.k], [p, 'owl:inverseOf', q]);
    for (const c of firstOf.get(p) || []) for (const g of bySP.get(o + ' ' + c.second) || [])
      add(s, c.prop, g.o, 'prp-spo2', [f.k, g.k], [c.prop, 'owl:propertyChainAxiom', `(${c.first} ${c.second})`]);
    for (const c of secondOf.get(p) || []) for (const g of byPO.get(c.first + ' ' + s) || [])
      add(g.s, c.prop, o, 'prp-spo2', [g.k, f.k], [c.prop, 'owl:propertyChainAxiom', `(${c.first} ${c.second})`]);
  }
  const typesOf = n => (bySP.get(n + ' ' + TYPE) || []).map(f => f.o);
  const clashes = [];
  const nodes = new Set([...facts.values()].filter(f => f.p === TYPE).map(f => f.s));
  for (const n of nodes) {
    const ts = new Set(typesOf(n));
    for (const [a, b] of ix.disjointPairs) if (ts.has(a) && ts.has(b))
      clashes.push({ node: n, a, b, because: [key(n, TYPE, a), key(n, TYPE, b)], axiom: [a, 'owl:disjointWith', b] });
  }
  return { facts, clashes, typesOf };
}
