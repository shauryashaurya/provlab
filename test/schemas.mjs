// Validates everything in data/ against the published schemas and checks that no lesson data lives in src/
import fs from 'fs';
import path from 'path';
import Ajv from 'ajv/dist/2020.js';

const json = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const ajv = new Ajv({ allErrors: true, strict: false });
const schema = n => ajv.compile(json(`data/schema/${n}.schema.json`));
let failures = 0, checked = 0;
const check = (ok, msg) => { if (!ok) { failures++; console.log('FAIL ' + msg); } };
const validate = (v, p) => { checked++; check(v(json(p)), `${p}: ${ajv.errorsText(v.errors)}`); };

const catalog = json('data/catalog.json');
validate(schema('catalog'), 'data/catalog.json');
validate(schema('atlas'), 'data/atlas.json');
const tutorial = schema('tutorial');
for (const t of catalog.tutorials) validate(tutorial, `data/${t.file}`);
const manifest = schema('capture-manifest');
for (const d of fs.readdirSync('data/captures')) validate(manifest, `data/captures/${d}/manifest.json`);
for (const d of fs.readdirSync('data/cases')) {
  const c = json(`data/cases/${d}/case.json`);
  validate(schema(c.schema), `data/cases/${d}/case.json`);
}

// every project term used by a capture is declared in the published vocabulary
const vocab = fs.readFileSync('data/schema/vocabulary.ttl', 'utf8');
const declared = new Set([...vocab.matchAll(/^pl:([A-Za-z0-9_]+) a /gm)].map(m => m[1]));
const walk = d => fs.readdirSync(d, { withFileTypes: true }).flatMap(e => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));
const used = new Set();
for (const f of walk('data/captures').filter(x => x.endsWith('.ttl'))) {
  const text = fs.readFileSync(f, 'utf8').replace(/"""[\s\S]*?"""/g, '""').replace(/"(?:[^"\\\n]|\\.)*"/g, '""');
  for (const m of text.matchAll(/\bpl:([A-Za-z0-9_]+)/g)) used.add(m[1]);
}
for (const t of used) check(declared.has(t), `pl:${t} is used but not declared in vocabulary.ttl`);

check(!fs.existsSync('src/tiers'), 'lesson data must not live in src/tiers');
check(!fs.existsSync('public'), 'data must not live in public/');
console.log(`schemas: ${checked} files validated, ${used.size} vocabulary terms used`);
console.log(failures ? `SCHEMA FAILURES: ${failures}` : 'schemas ok');
process.exit(failures ? 1 : 0);
