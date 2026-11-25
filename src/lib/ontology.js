// Index over the parsed ontology; every fact the app shows comes from here
export const NS = {
  prov: 'http://www.w3.org/ns/prov#', rdf: 'http://www.w3.org/1999/02/22-rdf-syntax-ns#',
  rdfs: 'http://www.w3.org/2000/01/rdf-schema#', owl: 'http://www.w3.org/2002/07/owl#',
  xsd: 'http://www.w3.org/2001/XMLSchema#', foaf: 'http://xmlns.com/foaf/0.1/', ex: 'http://example.org/',
};
export const TYPE = NS.rdf + 'type';
const R = NS.rdfs, O = NS.owl, P = NS.prov;

// term -> compact string: IRI as is, blank node as _:id, literal as JSON
export const enc = t => (t.termType === 'NamedNode' ? t.value : t.termType === 'BlankNode' ? '_:' + t.value
  : JSON.stringify({ v: t.value, dt: t.datatype ? t.datatype.value : '', lang: t.language || '' }));
export const isLit = x => x[0] === '{';
export const litVal = x => JSON.parse(x);

export function short(x) {
  if (!x) return '';
  if (isLit(x)) { const l = litVal(x); return l.v; }
  for (const [k, v] of Object.entries(NS)) if (x.startsWith(v)) return k + ':' + x.slice(v.length);
  return x.startsWith('_:') ? x : '<' + x + '>';
}
// compact display: prefixed name when a prefix is known, else the local name
export const disp = x => { const s = short(x); return s.startsWith('<') ? local(x) : s; };
// local name for compact labels: after the last # or /
export const local = x => (isLit(x) ? litVal(x).v : x.startsWith('_:') ? x : (short(x).match(/^[a-z]+:(.+)$/) || [])[1] || x.split(/[#/]/).filter(Boolean).pop());
export function expand(s) {
  s = s.trim();
  if (s.startsWith('_:')) return s;
  if (s.startsWith('<') && s.endsWith('>')) return s.slice(1, -1);
  const m = s.match(/^([a-z]+):(.*)$/);
  if (m && NS[m[1]]) return NS[m[1]] + m[2];
  return NS.ex + s.replace(/\s+/g, '_');
}

export function buildIndex(quads) {
  // the published file repeats some triples; keep one copy of each
  const seen = new Set();
  const triples = quads.map(q => ({ s: enc(q.subject), p: q.predicate.value, o: enc(q.object) }))
    .filter(t => { const k = t.s + ' ' + t.p + ' ' + t.o; if (seen.has(k)) return false; seen.add(k); return true; });
  const sp = new Map(), po = new Map();
  for (const t of triples) {
    const k1 = t.s + ' ' + t.p, k2 = t.p + ' ' + t.o;
    (sp.get(k1) || sp.set(k1, []).get(k1)).push(t.o);
    (po.get(k2) || po.set(k2, []).get(k2)).push(t.s);
  }
  const objs = (s, p) => sp.get(s + ' ' + p) || [];
  const subjs = (p, o) => po.get(p + ' ' + o) || [];
  const one = (s, p) => objs(s, p)[0];
  const list = head => { const out = []; while (head && head !== NS.rdf + 'nil') { out.push(one(head, NS.rdf + 'first')); head = one(head, NS.rdf + 'rest'); } return out; };
  const str = (s, p) => { const x = one(s, p); return x ? (isLit(x) ? litVal(x).v : short(x)) : ''; };

  const ontologies = subjs(TYPE, O + 'Ontology').map(o => ({
    iri: o, version: one(o, O + 'versionIRI') || '', imports: objs(o, O + 'imports'),
  }));
  const kindOf = t => (objs(t, TYPE).includes(O + 'Class') ? 'Class' : objs(t, TYPE).includes(O + 'ObjectProperty') ? 'ObjectProperty'
    : objs(t, TYPE).includes(O + 'DatatypeProperty') ? 'DatatypeProperty' : objs(t, TYPE).includes(O + 'AnnotationProperty') ? 'AnnotationProperty' : '');
  const provTerms = [...new Set(triples.filter(t => t.s.startsWith(P)).map(t => t.s))].filter(kindOf).sort();

  // domain/range: plain IRIs (intersection) and owl:unionOf members (outside OWL 2 RL)
  const dr = (t, pred) => {
    const all = objs(t, pred);
    return { iris: all.filter(x => !x.startsWith('_:') && !isLit(x)), unions: all.filter(x => x.startsWith('_:')).map(b => list(one(b, O + 'unionOf'))) };
  };
  const term = t => ({
    iri: t, name: short(t), kind: kindOf(t),
    category: str(t, P + 'category'), component: str(t, P + 'component'),
    definition: str(t, P + 'definition') || str(t, R + 'comment'),
    domain: dr(t, R + 'domain'), range: dr(t, R + 'range'),
    supers: [...objs(t, R + 'subClassOf'), ...objs(t, R + 'subPropertyOf')].filter(x => !x.startsWith('_:')),
    subs: [...subjs(R + 'subClassOf', t), ...subjs(R + 'subPropertyOf', t)],
    inverseName: str(t, P + 'inverse'),
    inverseOf: [...new Set([...objs(t, O + 'inverseOf'), ...subjs(O + 'inverseOf', t)])],
    qualifiedForm: objs(t, P + 'qualifiedForm'), unqualifiedForm: objs(t, P + 'unqualifiedForm'),
    disjoint: [...objs(t, O + 'disjointWith'), ...subjs(O + 'disjointWith', t)],
    chain: list(one(t, O + 'propertyChainAxiom')),
    raw: triples.filter(x => x.s === t),
  });
  const terms = new Map(provTerms.map(t => [t, term(t)]));

  const chains = [...terms.values()].filter(t => t.chain.length === 2)
    .map(t => ({ prop: t.iri, first: t.chain[0], second: t.chain[1], cls: t.qualifiedForm.find(q => kindOf(q) === 'Class') || '' }));
  const disjointPairs = triples.filter(t => t.p === O + 'disjointWith').map(t => [t.s, t.o]);
  const annotationUse = {};
  for (const t of triples) if (t.s.startsWith(P) && kindOf(t.p) === 'AnnotationProperty') annotationUse[t.p] = (annotationUse[t.p] || 0) + 1;

  // transitive super-classes, for typing nodes in diagrams
  const ancestors = c => { const seen = new Set([c]); const st = [c]; while (st.length) for (const s of objs(st.pop(), R + 'subClassOf')) if (!seen.has(s) && !s.startsWith('_:')) { seen.add(s); st.push(s); } return seen; };

  return { triples, objs, subjs, one, list, terms, ontologies, chains, disjointPairs, annotationUse, kindOf, ancestors };
}
