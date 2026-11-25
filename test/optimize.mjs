// Checks the static verdicts of tier 16 against the later execution audit and the published capture
import fs from 'fs';
import crypto from 'crypto';

const read = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const { results, final } = read('data/captures/t16/raw/results.json');
const { audit } = read('data/captures/t16/raw/audit.json');
const manifest = read('data/captures/t16/manifest.json');
let failures = 0;
const check = (ok, msg) => { if (!ok) { failures++; console.log('FAIL ' + msg); } };

for (const r of results) {
  check(r.status !== 'unknown', `${r.id}: no verdict`);
  const a = audit.find(x => x.id === r.id);
  check(a?.agrees, `${r.id}: audit disagrees with the ${r.status} verdict`);
  if (r.status === 'proved') check(r.obligations.length && r.obligations.every(o => o.result === 'valid'), `${r.id}: proved with an open obligation`);
}
check(audit.find(a => a.id === 'chain')?.randomDifferences === 0, 'base and final version differ when executed');
const byId = new Map(results.map(r => [r.id, r]));
for (let id = final; byId.has(id); id = byId.get(id).parent) check(byId.get(id).status === 'proved', `chain step ${id} is not proved`);
for (const [name, want] of Object.entries(manifest.files)) {
  const got = crypto.createHash('sha256').update(fs.readFileSync('data/captures/t16/' + name)).digest('hex');
  check(got === want, `capture hash differs: ${name}`);
}
console.log(`t16: ${results.filter(r => r.status === 'proved').length} proved, ${results.filter(r => r.status === 'refuted').length} refuted, ${Object.keys(manifest.files).length} files`);
console.log(failures ? `OPTIMIZE FAILURES: ${failures}` : 'optimize ok');
process.exit(failures ? 1 : 0);
