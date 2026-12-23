// Static facts use a local namespace. Only actual analysis and test runs are activities.
export const prefix = 'PREFIX d: <urn:provlab:discovery:>\nPREFIX prov: <http://www.w3.org/ns/prov#>\n';
export const rules = {
  unused: '?plan d:expression ?node . ?node d:slot ?slot . FILTER NOT EXISTS { ?plan d:emit ?slot }',
  duplicate: `?plan d:expression ?node, ?other ; d:emit ?slot, ?earlier .
    ?node d:slot ?slot ; d:formula ?f . ?other d:slot ?earlier ; d:formula ?f .
    FILTER (?earlier < ?slot)`,
  constant: `?plan d:expression ?node ; d:emit ?slot .
    ?node d:slot ?slot ; d:operator ?op . FILTER NOT EXISTS { ?node d:reads ?field }`,
  join: '?plan d:left ?table ; d:right ?table ; d:key "id" ; d:side "left" .',
  exchange: '?plan d:outer ?outer . ?outer d:input ?inner ; d:partitions ?n . ?inner d:partitions ?n .',
  scan: '?plan d:table ?table ; d:index ?planIndex . ?other d:table ?table ; d:index ?earlier . FILTER (?earlier < ?planIndex)'
};
export const queries = Object.fromEntries(Object.entries(rules).map(([key, pattern]) =>
  [key, prefix + 'SELECT DISTINCT ?plan ?slot WHERE {\n  ' + pattern + '\n} ORDER BY ?plan ?slot']));

const lit = JSON.stringify;
export function facts(pipelines) {
  const lines = [];
  pipelines.forEach((p, i) => {
    const id = 'd:p' + i;
    lines.push(id + ' d:index ' + i + ' ; d:table ' + lit(p.table) + ' .');
    if (p.join) lines.push(id + ' d:left ' + lit(p.table) + ' ; d:right ' + lit(p.table) + ' ; d:key "id" ; d:side "left" .');
    p.partitions.forEach((n, j) => {
      lines.push(id + 'x' + j + ' d:partitions ' + n + ' .');
      if (j) lines.push(id + 'x1 d:input ' + id + 'x0 .');
      if (j === p.partitions.length - 1) lines.push(id + ' d:outer ' + id + 'x' + j + ' .');
    });
    // RDF sets lose duplicate triples. Preserve order and repetition explicitly.
    p.emit.forEach((slot, position) => {
      const output = id + 'o' + position;
      lines.push(id + ' d:emit ' + slot + ' ; d:output ' + output + ' .',
        output + ' d:position ' + position + ' ; d:sourceSlot ' + slot + ' .');
    });
    p.expressions.forEach((e, j) => {
      const slot = j + 2, node = id + 'e' + slot;
      lines.push(id + ' d:expression ' + node + ' .', node + ' d:slot ' + slot + ' ; d:formula ' + lit(lit(e)) + ' .');
      if (Array.isArray(e)) {
        lines.push(node + ' d:operator ' + lit(e[0]) + ' .');
        for (const a of e.slice(1)) if (typeof a === 'string') lines.push(node + ' d:reads ' + lit(a) + ' .');
      }
    });
  });
  return prefix + lines.join('\n') + '\n';
}

export function graphSearch(ox, ttl) {
  const store = new ox.Store();
  try {
    store.load(ttl, { format: 'text/turtle' });
    const hits = [];
    for (const [rule, query] of Object.entries(queries)) {
      for (const row of store.query(query)) {
        const i = Number(row.get('plan').value.split(':p').pop());
        hits.push({ i, rule, slot: Number(row.get('slot')?.value || 0) });
      }
    }
    return { hits, triples: store.size };
  } finally { store.free?.(); }
}

// Independent control over the decoded arrays. No RDF store or PROV predicates.
export function directSearch(pipelines) {
  const hits = [];
  pipelines.forEach((p, i) => {
    const hit = (rule, slot = 0) => hits.push({ i, rule, slot });
    const seen = new Set();
    for (const [j, e] of p.expressions.entries()) {
      if (!p.emit.includes(j + 2)) { hit('unused', j + 2); continue; }
      if (seen.has(lit(e))) hit('duplicate', j + 2);
      seen.add(lit(e));
      if (Array.isArray(e) && e.slice(1).every(Number.isInteger)) hit('constant', j + 2);
    }
    if (p.join) hit('join');
    if (p.partitions.length === 2 && p.partitions[0] === p.partitions[1]) hit('exchange');
    if (pipelines.slice(0, i).some(q => q.table === p.table)) hit('scan');
  });
  return hits;
}

// The previous run is kept separate from the new static graph. Reuse only the
// check for key uniqueness. An identical table can feed a different projection.
export const historyQuery = prefix + `SELECT ?report ?plan ?snapshot ?unique ?equal ?removed ?policy WHERE {
  ?report prov:wasGeneratedBy ?test ; d:baseline ?plan ; d:equal ?equal ; d:removedJoin ?removed ; d:policy ?policy .
  ?test prov:used ?plan, ?snapshot, ?certificate .
  ?plan a prov:Plan . ?snapshot a d:Snapshot .
  ?certificate prov:wasGeneratedBy ?check ; d:unique ?unique .
  ?check prov:used ?snapshot .
}`;

export function previousEvidence(ox, previous) {
  if (!previous) return [];
  const store = new ox.Store();
  try {
    store.load(previous.evidence, { format: 'text/turtle' });
    return store.query(historyQuery).map(row => ({
      plan: row.get('plan').value, snapshot: row.get('snapshot').value,
      report: row.get('report').value, unique: row.get('unique').value === 'true',
      equal: row.get('equal').value === 'true', removed: row.get('removed').value === 'true',
      policy: row.get('policy').value
    }));
  } finally { store.free?.(); }
}

// The previous run has UUIDs. Only the new batch uses the local pipeline IDs.
export const transferQuery = prefix + `SELECT DISTINCT ?index ?report WHERE {
  ?pipeline d:index ?index ; d:baseline ?new ; d:snapshot ?rows ;
            d:left ?table ; d:right ?table ; d:key "id" ; d:side "left" .
  ?report d:removedJoin true ; d:equal true ; d:baseline ?old ;
          prov:wasGeneratedBy ?test .
  ?test prov:used ?old, ?rows, ?certificate .
  ?certificate d:unique true ; prov:wasGeneratedBy ?check .
  ?check prov:used ?rows .
  FILTER (?new != ?old)
} ORDER BY ?index ?report`;

export const reviewQuery = prefix + `SELECT DISTINCT ?report WHERE {
  ?decision prov:used ?report .
  ?report d:baseline ?old ; d:policy ?policy ; prov:wasGeneratedBy ?test .
  ?test prov:used ?rows .
  ?rows a d:Snapshot .
  FILTER NOT EXISTS {
    ?pipeline d:index ?index ; d:baseline ?old ; d:snapshot ?rows ; d:policy ?policy .
  }
} ORDER BY ?report`;

export function review(ox, previous, graph, ids, policy) {
  const input = ids.map(({plan,snapshot},i) =>
    `d:p${i} d:baseline <${plan}> ; d:snapshot <${snapshot}> ; d:policy <${policy}> .`).join('\n');
  const context = graph + '\n' + input + '\n' + (previous?.evidence || '');
  const store = new ox.Store();
  try {
    store.load(context, { format: 'text/turtle' });
    const transfer = store.query(transferQuery).map(row =>
      ({ i: Number(row.get('index').value), rule: 'join', prior: row.get('report').value }));
    const reconsider = store.query(reviewQuery).map(row => row.get('report').value);
    return { transfer, reconsider, context };
  } finally { store.free?.(); }
}
