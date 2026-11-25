// Source locations come from data/catalog.json; the W3C files themselves are fetched at a pinned commit
export let COMMIT = '', RAW = '', BLOB = '', ONTOLOGY_SOURCES = [];
let examples = '';
export function configure(s) { COMMIT = s.commit; RAW = s.raw; BLOB = s.blob; ONTOLOGY_SOURCES = s.ontology; examples = s.termExamples; }
// official per-term example used in the PROV-O cross reference
export const termExamplePath = (name, kind) => `${examples}${kind === 'Class' ? 'class' : 'property'}_${name.replace('prov:', '')}.ttl`;

const cache = new Map();
export async function fetchText(url) {
  if (!cache.has(url)) cache.set(url, fetch(url).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status} for ${url}`); return r.text(); }));
  try { return await cache.get(url); } catch (e) { cache.delete(url); throw e; }
}

// a local source is a capture in data/; anything else is a file in the W3C repository
export const sourceUrl = s => (s.local ? s.path : RAW + s.path);
export const sourceLink = s => (s.local ? s.path : BLOB + s.path);
export const sourceBase = s => (s.local ? `urn:provlab:file:${s.path}` : BLOB + s.path);

// named graph for a source file: its @base IRI when the lesson treats files as bundles, else the file's own IRI
export function graphFor(source, text) {
  const m = source.graph === 'base' && text.match(/@base\s+<([^>]+)>/);
  return m ? m[1] : sourceBase(source);
}
export const applyPatch = (text, patch) => (text.includes(patch.find) ? text.replace(patch.find, patch.replace) : null);
