// A diagram describes a small example or a projection of a run. Static
// dependencies have local predicates. Only execution edges use PROV.
import { NS } from '../ontology.js';
const prov = new Set(['used', 'wasGeneratedBy', 'wasRevisionOf', 'wasDerivedFrom']);
const predicate = r => (prov.has(r) ? 'prov:' : 'case:') + r;
const prefix = 'PREFIX case: <urn:provlab:case#>\nPREFIX prov: <' + NS.prov + '>\nPREFIX rdfs: <' + NS.rdfs + '>\n';
export function diagram(edges) {
  const names = new Map(), activities = new Set();
  for (const [from, rel, to] of edges) {
    for (const name of [from, to]) if (!names.has(name)) names.set(name, 'case:n' + names.size);
    if (rel === 'used') activities.add(from);
    if (rel === 'wasGeneratedBy') activities.add(to);
  }
  const triples = [...names].map(([name, id]) =>
    id + ' a prov:' + (activities.has(name) ? 'Activity' : 'Entity') + ' ; rdfs:label ' + JSON.stringify(name) + ' .');
  for (const [s, r, o] of edges) triples.push([names.get(s), predicate(r), names.get(o), '.'].join(' '));
  return prefix + triples.join('\n');
}

export function question(edges) {
  const [name, relation] = edges[0];
  const path = predicate(relation);
  return {
    prompt: 'Start at “' + name + '”. Return the labels reached by one ' + path + ' edge.',
    hint: 'Match the starting label with rdfs:label, follow ' + path + ' and bind the target label.',
    starter: prefix + 'SELECT ?label WHERE {\n  ?start rdfs:label ' + JSON.stringify(name) + ' .\n  \n}',
    ref: prefix + 'SELECT ?label WHERE {\n  ?start rdfs:label ' + JSON.stringify(name) +
      ' ; ' + path + ' ?target .\n  ?target rdfs:label ?label .\n}'
  };
}
