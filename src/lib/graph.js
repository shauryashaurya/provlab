// Graph model and deterministic layered layout: history runs along one axis, agents sit in their own band
import dagre from '@dagrejs/dagre';
import { local, disp, isLit, litVal, TYPE, NS } from './ontology.js';

const GENERIC = new Set(['wasInfluencedBy', 'qualifiedInfluence', 'influencer', 'influenced'].map(x => NS.prov + x));
const CHAR = 6.9, LINE = 15, MAX_LINE = 22;

function kindOf(ix, res, n) {
  if (res.clashes.some(c => c.node === n)) return 'clash';
  const ts = res.typesOf(n), has = c => ts.includes(NS.prov + c);
  if (ts.some(t => ix.terms.get(t)?.category === 'qualified' && ix.terms.get(t)?.kind === 'Class' && !/#(Plan|Role)$/.test(t))) return 'influence';
  if (has('Activity')) return 'activity';
  if (has('Agent')) return 'agent';
  if (has('Entity')) return 'entity';
  return 'unknown';
}

// a blank node has no name of its own, so it is labelled by its most specific PROV class
function labelOf(id, res, names) {
  if (names.has(id)) return names.get(id);
  if (!id.startsWith('_:')) return local(id);
  const t = res.typesOf(id).filter(x => x.startsWith(NS.prov)).map(local);
  return t.find(x => !/Influence$|InstantaneousEvent/.test(x)) || t[0] || 'blank node';
}

export function graphData(ix, res, { showInferred = true, showGeneric = false, provOnly = false } = {}) {
  const facts = [...res.facts.values()];
  const links = facts.filter(f => f.p !== TYPE && !isLit(f.o) && (!provOnly || f.p.startsWith(NS.prov)) && (f.rule === 'asserted' || showInferred) && (showGeneric || !GENERIC.has(f.p)))
    .map(f => ({ id: f.k, source: f.s, target: f.o, label: local(f.p), p: f.p, inferred: f.rule !== 'asserted' }));
  const ids = [...new Set(facts.filter(f => f.p === TYPE && (!provOnly || f.o.startsWith(NS.prov))).map(f => f.s).concat(links.flatMap(l => [l.source, l.target])))];
  // a source can give a node a readable name with rdfs:label
  const names = new Map(facts.filter(f => f.p === NS.rdfs + 'label' && isLit(f.o)).map(f => [f.s, litVal(f.o).v]));
  const nodes = ids.map(id => ({ id, label: labelOf(id, res, names), kind: kindOf(ix, res, id), types: res.typesOf(id).map(disp) }));
  const kinds = new Map(nodes.map(n => [n.id, n.kind]));
  for (const l of links) l.agent = kinds.get(l.source) === 'agent' || kinds.get(l.target) === 'agent';
  return { nodes, links };
}

// wrap at underscores, hyphens and camelCase so similar long names stay readable
export function labelLines(s) {
  if (s.length <= MAX_LINE) return [s];
  const parts = s.replace(/([a-z0-9])([A-Z])/g, '$1\u0000$2').replace(/([_-])/g, '$1\u0000').split('\u0000');
  const lines = [''];
  for (const p of parts) {
    if ((lines.at(-1) + p).length > MAX_LINE && lines.at(-1)) lines.push('');
    lines[lines.length - 1] += p;
  }
  return lines.slice(0, 3).map(x => (x.length > MAX_LINE + 2 ? x.slice(0, MAX_LINE + 1) + '.' : x));
}

const PAD = { entity: 34, agent: 26, influence: 44, activity: 22, unknown: 22, clash: 30 };
function sized(n) {
  const lines = labelLines(n.label);
  const w = Math.max(86, Math.ceil(Math.max(...lines.map(l => l.length)) * CHAR) + (PAD[n.kind] || 22));
  const h = Math.max(n.kind === 'agent' ? 46 : 38, lines.length * LINE + (n.kind === 'entity' || n.kind === 'influence' ? 20 : 16));
  return { ...n, lines, w, h };
}

// where the line from the node centre towards p leaves the node outline
export function outline(n, p) {
  const dx = p.x - n.x, dy = p.y - n.y;
  if (!dx && !dy) return { x: n.x, y: n.y };
  const a = n.w / 2 + 2, b = n.h / 2 + 2;
  const t = n.kind === 'entity' ? 1 / Math.hypot(dx / a, dy / b) : n.kind === 'influence' ? 1 / (Math.abs(dx) / a + Math.abs(dy) / b) : Math.min(a / (Math.abs(dx) || 1e-9), b / (Math.abs(dy) || 1e-9));
  return { x: n.x + dx * t, y: n.y + dy * t };
}

// a smooth path through the routing points
export function edgePath(pts) {
  if (pts.length === 2) {
    const [a, b] = pts, mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    return Math.abs(b.y - a.y) > Math.abs(b.x - a.x) ? `M${a.x},${a.y} C${a.x},${my} ${b.x},${my} ${b.x},${b.y}` : `M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}`;
  }
  let d = `M${pts[0].x},${pts[0].y}`;
  for (let i = 1; i < pts.length - 1; i++) d += ` Q${pts[i].x},${pts[i].y} ${(pts[i].x + pts[i + 1].x) / 2},${(pts[i].y + pts[i + 1].y) / 2}`;
  return d + ` L${pts.at(-1).x},${pts.at(-1).y}`;
}

export function routeLink(l, a, b) {
  if (a === b) {
    const x = a.x, y = a.y - a.h / 2;
    return { path: `M${x - 14},${y} C${x - 34},${y - 38} ${x + 34},${y - 38} ${x + 14},${y}`, lx: x, ly: y - 34 };
  }
  const pts = l.points?.length > 2 ? l.points.map(p => ({ ...p })) : [{ x: a.x, y: a.y }, { x: b.x, y: b.y }];
  pts[0] = outline(a, pts[1]);
  pts[pts.length - 1] = outline(b, pts[pts.length - 2]);
  const m = l.labelAt || { x: (pts[0].x + pts.at(-1).x) / 2, y: (pts[0].y + pts.at(-1).y) / 2 };
  return { path: edgePath(pts), lx: m.x, ly: m.y };
}

export function boundsOf(nodes, pad = 28) {
  if (!nodes.length) return { x0: 0, y0: 0, x1: 100, y1: 100 };
  return { x0: Math.min(...nodes.map(n => n.x - n.w / 2)) - pad, y0: Math.min(...nodes.map(n => n.y - n.h / 2)) - pad,
    x1: Math.max(...nodes.map(n => n.x + n.w / 2)) + pad, y1: Math.max(...nodes.map(n => n.y + n.h / 2)) + pad };
}

// weakly connected groups of non-agent nodes, so that unrelated histories can sit side by side
function components(core, links) {
  const parent = new Map(core.map(n => [n.id, n.id]));
  const find = x => { while (parent.get(x) !== x) { parent.set(x, parent.get(parent.get(x))); x = parent.get(x); } return x; };
  for (const l of links) if (!l.agent && parent.has(l.source) && parent.has(l.target)) parent.set(find(l.source), find(l.target));
  const groups = new Map();
  for (const n of core) { const r = find(n.id); (groups.get(r) || groups.set(r, []).get(r)).push(n); }
  return [...groups.values()];
}

function layoutComponent(nodes, links, dir, labels) {
  const ids = new Set(nodes.map(n => n.id));
  const g = new dagre.graphlib.Graph({ multigraph: true });
  g.setGraph({ rankdir: dir, ranksep: labels ? 58 : 64, nodesep: 26, edgesep: 14, marginx: 0, marginy: 0, ranker: 'network-simplex' });
  g.setDefaultEdgeLabel(() => ({}));
  for (const n of nodes) g.setNode(n.id, { width: n.w, height: n.h });
  const own = links.filter(l => !l.agent && l.source !== l.target && ids.has(l.source) && ids.has(l.target));
  // edges point from later to earlier, so they are laid out reversed to put the earliest node first
  for (const l of own) g.setEdge(l.target, l.source, { width: labels ? l.label.length * 5.6 + 8 : 0, height: labels ? 14 : 0, labelpos: 'c', minlen: 1 }, l.id);
  dagre.layout(g);
  for (const n of nodes) { const p = g.node(n.id); n.x = p.x; n.y = p.y; }
  for (const l of own) {
    const e = g.edge(l.target, l.source, l.id);
    l.points = [...e.points].reverse();
    if (labels && e.x != null) l.labelAt = { x: e.x, y: e.y };
  }
  const b = boundsOf(nodes, 0);
  const dx = -b.x0, dy = -b.y0;
  for (const n of nodes) { n.x += dx; n.y += dy; }
  for (const l of own) { l.points = l.points.map(p => ({ x: p.x + dx, y: p.y + dy })); if (l.labelAt) l.labelAt = { x: l.labelAt.x + dx, y: l.labelAt.y + dy }; }
  return { nodes, links: own, w: b.x1 - b.x0, h: b.y1 - b.y0 };
}

export function layoutGraph(data, { dir = 'LR', labels = true, aspect = 1.6 } = {}) {
  const nodes = data.nodes.map(sized);
  const byId = new Map(nodes.map(n => [n.id, n]));
  const core = nodes.filter(n => n.kind !== 'agent'), agents = nodes.filter(n => n.kind === 'agent');
  const links = data.links.map(l => ({ ...l }));
  const parts = components(core, links).map(c => layoutComponent(c, links, dir, labels)).sort((p, q) => q.h - p.h || q.w - p.w || p.nodes[0].id.localeCompare(q.nodes[0].id));

  // arrange the groups in the number of columns that best matches the shape of the panel
  const GAP = 44;
  const rowsFor = n => { const out = []; for (let i = 0; i < parts.length; i += n) out.push(parts.slice(i, i + n)); return out; };
  const cost = n => {
    const rows = rowsFor(n);
    const W = Math.max(...rows.map(r => r.reduce((t, c) => t + c.w, 0) + GAP * (r.length - 1)));
    const H = rows.reduce((t, r) => t + Math.max(...r.map(c => c.h)), 0) + GAP * (rows.length - 1);
    return Math.max(W / aspect, H);
  };
  let cols = 1;
  for (let n = 2; n <= parts.length; n++) if (cost(n) < cost(cols)) cols = n;
  let py = 0;
  for (const row of parts.length ? rowsFor(cols) : []) {
    let px = 0;
    for (const c of row) {
      for (const n of c.nodes) { n.x += px; n.y += py; }
      for (const l of c.links) { l.points = l.points.map(p => ({ x: p.x + px, y: p.y + py })); if (l.labelAt) l.labelAt = { x: l.labelAt.x + px, y: l.labelAt.y + py }; }
      px += c.w + GAP;
    }
    py += Math.max(...row.map(c => c.h)) + GAP;
  }

  // agents go in a separate band, each near the things it is responsible for
  const [along, across, size] = dir === 'LR' ? ['x', 'y', 'w'] : ['y', 'x', 'h'];
  const crossSize = dir === 'LR' ? 'h' : 'w';
  const edge = core.length ? Math.max(...core.map(n => n[across] + n[crossSize] / 2)) : 0;
  const near = a => {
    const xs = links.filter(l => l.source === a.id || l.target === a.id).map(l => byId.get(l.source === a.id ? l.target : l.source)).filter(n => n && n.kind !== 'agent').map(n => n[along]);
    return xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : 0;
  };
  const band = agents.map(a => ({ a, at: near(a) })).sort((p, q) => p.at - q.at || p.a.id.localeCompare(q.a.id));
  let cursor = -Infinity;
  for (const { a, at } of band) { const v = Math.max(at, cursor + a[size] / 2); a[along] = v; a[across] = edge + 92; cursor = v + a[size] / 2 + 24; }
  if (band.length) {
    const lo = Math.min(...band.map(b => b.a[along] - b.a[size] / 2)), hi = Math.max(...band.map(b => b.a[along] + b.a[size] / 2));
    const coreLo = core.length ? Math.min(...core.map(n => n[along] - n[size] / 2)) : lo, coreHi = core.length ? Math.max(...core.map(n => n[along] + n[size] / 2)) : hi;
    const shift = (coreLo + coreHi) / 2 - (lo + hi) / 2;
    if (hi - lo > coreHi - coreLo) for (const b of band) b.a[along] += shift;
  }
  const cycleEdges = links.filter(l => !l.agent && l.source !== l.target && byId.get(l.target) && byId.get(l.source) && byId.get(l.target)[along] >= byId.get(l.source)[along]).length;
  const agentBand = band.length ? edge + 46 : null;
  // an agent tied to many nodes would draw a fan across the graph, so those edges appear on focus
  for (const a of agents) { const own = links.filter(l => l.source === a.id || l.target === a.id); if (own.length > 6) for (const l of own) l.hub = true; }
  return { nodes, links, bounds: boundsOf(nodes), dir, agentBand, cycleEdges: hasCycle(links) ? cycleEdges : 0 };
}

function hasCycle(links) {
  const out = new Map();
  for (const l of links) if (!l.agent && l.source !== l.target) (out.get(l.source) || out.set(l.source, []).get(l.source)).push(l.target);
  const state = new Map();
  const visit = n => {
    if (state.get(n) === 1) return true;
    if (state.get(n) === 2) return false;
    state.set(n, 1);
    const found = (out.get(n) || []).some(visit);
    state.set(n, 2);
    return found;
  };
  return [...out.keys()].some(visit);
}
