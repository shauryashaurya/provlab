// Runs every exercise reference query against the pinned W3C files, outside the browser
import fs from 'fs';
import { Parser } from 'n3';
import ox from 'oxigraph';
import { buildIndex, enc, local } from '../src/lib/ontology.js';
import { reason } from '../src/lib/reasoner.js';
import crypto from 'crypto';
import { graphFor, applyPatch, sourceBase } from '../src/lib/sources.js';
import { DATASET } from './load-data.mjs';
// clone https://github.com/w3c/prov at the pinned commit and point PROV_REPO at it
const REPO = (process.env.PROV_REPO || '/tmp/w3cprov') + '/';
const ix = buildIndex(new Parser({ baseIRI: 'https://www.w3.org/ns/prov.ttl' }).parse(fs.readFileSync(REPO + 'namespace/releases/prov-20130430/prov.ttl', 'utf8')));
console.log('ontology terms', ix.terms.size, 'chains', ix.chains.length, 'disjoint', ix.disjointPairs.map(p => p.map(local).join('/')).join(' '));
// captured files must be byte-identical to what the capture recorded
const manifest = JSON.parse(fs.readFileSync('data/captures/t7/manifest.json', 'utf8'));
for (const [name, want] of Object.entries(manifest.files)) {
  const got = crypto.createHash('sha256').update(fs.readFileSync('data/captures/t7/' + name)).digest('hex');
  if (got !== want) { console.error(`FAIL capture hash differs: ${name}`); process.exit(1); }
}
console.log('t7 capture hashes ok', Object.keys(manifest.files).length, 'files', JSON.stringify({ spark: manifest.run.spark, generator: manifest.run.generator, scaleFactor: manifest.run.scaleFactor, rounds: manifest.run.rounds, conf: manifest.run.conf }));
for (const d of ['t5', 't6']) for (const [name, want] of Object.entries(JSON.parse(fs.readFileSync(`data/captures/${d}/manifest.json`, 'utf8')).files)) {
  const got = crypto.createHash('sha256').update(fs.readFileSync(`data/captures/${d}/${name}`)).digest('hex');
  if (got !== want) { console.error(`FAIL capture hash differs: ${d}/${name}`); process.exit(1); }
}
for (const tier of DATASET) for (const [li, L] of tier.lessons.entries()) {
  const st = new ox.Store(); const asserted = [];
  for (const s of L.sources.filter(x => !x.display)) {
    const BASE = sourceBase(s);
    let text = fs.readFileSync((s.local ? 'data/' : REPO) + s.path, 'utf8'), q;
    try { q = new Parser({ baseIRI: BASE }).parse(text); }
    catch (e) {
      console.log(`  ${s.path.split('/').pop()}: parse error "${e.message}"`);
      const fixed = s.patch && applyPatch(text, s.patch);
      if (!fixed) { console.log('    NO PATCH APPLIES'); continue; }
      text = fixed; q = new Parser({ baseIRI: BASE }).parse(text); console.log('    patched OK');
    }
    const g = ox.namedNode(graphFor(s, text));
    st.load(text, { format: 'text/turtle', base_iri: BASE, to_graph_name: g });
    asserted.push(...q.map(x => ({ s: enc(x.subject), p: x.predicate.value, o: enc(x.object) })));
  }
  const res = reason(ix, asserted);
  const run = (qq, inf) => {
    st.update('CLEAR SILENT GRAPH <urn:inferred>');
    if (inf) for (const f of res.facts.values()) if (f.rule !== 'asserted') {
      const t = x => x.startsWith('_:') ? ox.blankNode(x.slice(2)) : x.startsWith('{') ? (JSON.parse(x).lang ? ox.literal(JSON.parse(x).v, JSON.parse(x).lang) : ox.literal(JSON.parse(x).v, ox.namedNode(JSON.parse(x).dt))) : ox.namedNode(x);
      st.add(ox.quad(t(f.s), ox.namedNode(f.p), t(f.o), ox.namedNode('urn:inferred')));
    }
    return st.query(qq, { use_default_graph_as_union: true }).map(m => [...m.values()].map(v => local(v.termType === 'Literal' ? JSON.stringify({ v: v.value }) : v.value)).join(' | '));
  };
  console.log(`${tier.id} L${li + 1} "${L.title}": ${asserted.length} triples, clashes ${res.clashes.map(c => local(c.node)).join(',') || 'none'}`);
  if (L.sources.some(x => x.local) && res.clashes.length) { console.error(`FAIL ${tier.id} L${li + 1}: captured data clashes with the ontology`); process.exit(1); }
  if (L.worked) console.log('   worked:', run(L.worked.query, false).join(' ; '));
  for (const [ei, e] of L.exercises.entries()) {
    const r = run(e.ref, !!e.needsInference);
    console.log(`   ex${ei + 1}${e.needsInference ? ' [inf]' : ''}: ${r.length} rows: ${r.join(' ; ')}`);
    if (e.needsInference) console.log(`      without inference: ${run(e.ref, false).length} rows`);
  }
}
