// Turns tutorial JSON from data/ into the objects the components use
import { NS, TYPE, expand } from './ontology.js';

const statement = ([s, p, o]) => ({ s: expand(s), p: expand(p), o: o.startsWith('"') ? JSON.stringify({ v: o.slice(1, -1), dt: NS.xsd + 'dateTime', lang: '' }) : expand(o) });
const same = (a, x) => a.s === x.s && a.p === x.p && a.o === x.o;

function goalCheck(g, solution) {
  const c = g.check;
  if (c.kind === 'stated') return ({ asserted }) => solution.every(x => asserted.some(a => same(a, x)));
  if (c.kind === 'clash') return ({ res }) => res.clashes.length > 0;
  if (c.kind === 'usesProperties') { const ps = c.properties.map(expand); return ({ asserted }) => ps.every(p => asserted.some(a => a.p === p)); }
  const [s, p, o] = [c.s && expand(c.s), expand(c.p), c.o && expand(c.o)];
  return ({ asserted, res }) => [...res.facts.values()].some(f => (!s || f.s === s) && f.p === p && (!o || f.o === o) && (c.rule ? f.rule === c.rule : !c.inferred || f.rule !== 'asserted'))
    && !(c.noStatedTypes && asserted.some(a => a.p === TYPE));
}

export function hydrate(t) {
  return { ...t, lessons: t.lessons.map(l => {
    const out = { ...l, partTitle: t.parts?.[l.part] };
    if (l.goals) {
      out.seed = l.seed.map(statement);
      out.goals = l.goals.map(g => { const solution = g.solution.map(statement); return { ...g, solution, check: goalCheck(g, solution) }; });
    }
    return out;
  }) };
}

export async function loadTutorial(meta) {
  const r = await fetch(meta.file);
  if (!r.ok) throw new Error(`HTTP ${r.status} for ${meta.file}`);
  return hydrate(await r.json());
}
