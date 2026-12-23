<script>
  import { select } from 'd3-selection';
  import { zoom, zoomIdentity } from 'd3-zoom';
  import { drag } from 'd3-drag';
  import { onMount } from 'svelte';
  import { disp } from '../lib/ontology.js';
  import { graphData, layoutGraph, routeLink, boundsOf } from '../lib/graph.js';
  import { svgMarkup, saveSvg, savePng } from '../lib/export.js';
  import Icon from './Icon.svelte';

  let { ix, res, showInferred = true, showGeneric = false, provOnly = false, axis = '', onPick, name = 'prov-graph', children } = $props();
  const uid = $props.id();
  const KINDS = [['entity', 'Entity'], ['activity', 'Activity'], ['agent', 'Agent'], ['influence', 'Qualified'], ['unknown', 'Untyped'], ['clash', 'Clash']];

  let wrap, svgEl, viewportEl, zoomer;
  let w = $state(600), h = $state(400), t = $state({ x: 0, y: 0, k: 1 });
  let dirMode = $state('auto'), labelMode = $state('auto'), hidden = $state([]), selected = $state(null), hovered = $state(null);
  let find = $state(''), maximized = $state(false), saveOpen = $state(false), notice = $state(''), moved = $state.raw(new Map());
  let userView = false, lastKey = '';

  let data = $derived(graphData(ix, res, { showInferred, showGeneric, provOnly }));
  let visible = $derived.by(() => {
    const nodes = data.nodes.filter(n => !hidden.includes(n.kind));
    const ids = new Set(nodes.map(n => n.id));
    return { nodes, links: data.links.filter(l => ids.has(l.source) && ids.has(l.target)) };
  });
  let dense = $derived(visible.links.length > 34);
  let showLabels = $derived(labelMode === 'on' || (labelMode === 'auto' && !dense));
  let aspect = $derived(Math.max(0.5, Math.min(3, Math.round((w / Math.max(h, 1)) * 4) / 4)));
  // in automatic mode, use whichever direction lets the graph be drawn largest in this panel
  let L = $derived.by(() => {
    const opts = { labels: showLabels, aspect };
    if (dirMode !== 'auto') return layoutGraph(visible, { ...opts, dir: dirMode });
    const lr = layoutGraph(visible, { ...opts, dir: 'LR' }), tb = layoutGraph(visible, { ...opts, dir: 'TB' });
    const scale = g => Math.min(w / (g.bounds.x1 - g.bounds.x0), h / (g.bounds.y1 - g.bounds.y0));
    return scale(tb) > scale(lr) * 1.08 ? tb : lr;
  });
  let dir = $derived(L.dir);
  let hubCount = $derived(L.links.filter(l => l.hub).length);
  let nodes = $derived(L.nodes.map(n => (moved.has(n.id) ? { ...n, ...moved.get(n.id) } : n)));
  let byId = $derived(new Map(nodes.map(n => [n.id, n])));
  let edges = $derived(L.links.map(l => {
    const a = byId.get(l.source), b = byId.get(l.target);
    const free = moved.has(l.source) || moved.has(l.target);
    return { ...l, ...routeLink(free ? { ...l, points: null, labelAt: null } : l, a, b) };
  }));
  let bounds = $derived(boundsOf(nodes));
  let counts = $derived(Object.fromEntries(KINDS.map(([k]) => [k, data.nodes.filter(n => n.kind === k).length])));

  // lineage: upstream follows edges into the past, downstream follows them back
  let lineage = $derived.by(() => {
    if (!selected) return null;
    const walk = forward => {
      const seen = new Set(), st = [selected];
      while (st.length) { const c = st.pop(); for (const l of L.links) { const [s, o] = forward ? [l.source, l.target] : [l.target, l.source]; if (s === c && o !== selected && !seen.has(o)) { seen.add(o); st.push(o); } } }
      return seen;
    };
    return { up: walk(true), down: walk(false) };
  });
  let neighbours = $derived.by(() => {
    if (!hovered || selected) return null;
    const out = new Set([hovered]);
    for (const l of L.links) { if (l.source === hovered) out.add(l.target); if (l.target === hovered) out.add(l.source); }
    return out;
  });
  let matches = $derived(find.trim() ? new Set(nodes.filter(n => n.label.toLowerCase().includes(find.trim().toLowerCase())).map(n => n.id)) : null);
  const nodeOn = id => (matches ? matches.has(id) : lineage ? id === selected || lineage.up.has(id) || lineage.down.has(id) : neighbours ? neighbours.has(id) : true);
  const edgeOn = l => (matches ? matches.has(l.source) || matches.has(l.target) : lineage ? nodeOn(l.source) && nodeOn(l.target) : neighbours ? l.source === hovered || l.target === hovered : true);
  const hubOn = l => !l.hub || (lineage ? nodeOn(l.source) && nodeOn(l.target) : neighbours ? neighbours.has(l.source) && neighbours.has(l.target) && edgeOn(l) : false);
  const labelOn = l => hubOn(l) && labelShown(l);
  const labelShown = l => showLabels ? edgeOn(l) : (lineage && nodeOn(l.source) && nodeOn(l.target)) || (neighbours && edgeOn(l));
  let selFacts = $derived(selected ? [...res.facts.values()].filter(f => f.s === selected || f.o === selected) : []);
  let selNode = $derived(selected ? byId.get(selected) : null);

  export function fit() {
    if (!zoomer || !nodes.length) return;
    const b = bounds, bw = b.x1 - b.x0, bh = b.y1 - b.y0, k = Math.min(1.25, Math.max(0.08, Math.min(w / bw, h / bh)));
    userView = false;
    select(svgEl).call(zoomer.transform, zoomIdentity.translate(w / 2 - k * (b.x0 + b.x1) / 2, h / 2 - k * (b.y0 + b.y1) / 2).scale(k));
  }
  const zoomBy = f => { userView = true; select(svgEl).call(zoomer.scaleBy, f); };
  function resetLayout() { moved = new Map(); dirMode = 'auto'; hidden = []; selected = null; find = ''; requestAnimationFrame(fit); }
  const toggleKind = k => { hidden = hidden.includes(k) ? hidden.filter(x => x !== k) : [...hidden, k]; };

  function dragNode(el, id) {
    let cur = id;
    const d = drag()
      .subject(() => { const n = byId.get(cur); return { x: n.x, y: n.y }; })
      .on('drag', e => { const m = new Map(moved); m.set(cur, { x: e.x, y: e.y }); moved = m; userView = true; });
    select(el).call(d);
    return { update(v) { cur = v; }, destroy() { select(el).on('.drag', null); } };
  }
  async function exportAs(kind) {
    saveOpen = false;
    const m = svgMarkup(svgEl, viewportEl, bounds);
    try { if (kind === 'svg') saveSvg(m, name); else await savePng(m, name); notice = `Saved ${name}.${kind}`; }
    catch (e) { notice = e.message; }
    setTimeout(() => (notice = ''), 2600);
  }
  function miniClick(e) {
    const r = e.currentTarget.getBoundingClientRect(), b = bounds;
    const s = Math.max((b.x1 - b.x0) / r.width, (b.y1 - b.y0) / r.height);
    const x = (b.x0 + b.x1) / 2 + (e.clientX - r.left - r.width / 2) * s, y = (b.y0 + b.y1) / 2 + (e.clientY - r.top - r.height / 2) * s;
    userView = true;
    select(svgEl).call(zoomer.translateTo, x, y);
  }
  function keys(e) {
    if (e.target.tagName === 'INPUT') return;
    if (e.key === '+' || e.key === '=') zoomBy(1.25);
    else if (e.key === '-') zoomBy(0.8);
    else if (e.key === '0') fit();
    else if (e.key === 'Escape') { if (selected) selected = null; else if (maximized) maximized = false; }
  }

  onMount(() => {
    zoomer = zoom().scaleExtent([0.06, 4]).on('zoom', e => { t = { x: e.transform.x, y: e.transform.y, k: e.transform.k }; if (e.sourceEvent) userView = true; });
    select(svgEl).call(zoomer).on('dblclick.zoom', null);
    const ro = new ResizeObserver(([e]) => {
      const r = e.contentRect;
      if (r.width < 10 || r.height < 10) return;
      w = r.width; h = r.height;
      if (!userView) requestAnimationFrame(fit);
    });
    ro.observe(wrap);
    return () => ro.disconnect();
  });
  // A filter from one lesson can hide every node in the next.
  $effect(() => {
    void name;
    hidden = [];
    find = '';
    selected = null;
    hovered = null;
  });
  // a new set of nodes or a new direction gets a fresh fit
  $effect(() => {
    const key = name + '|' + dir + '|' + showLabels + '|' + L.nodes.map(n => n.id + ':' + n.label).sort().join('|');
    if (key !== lastKey) { lastKey = key; moved = new Map(); userView = false; requestAnimationFrame(() => { fit(); if (svgEl) svgEl.dataset.settled = '1'; }); }
  });
  $effect(() => { if (selected && !byId.has(selected)) selected = null; });
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div class="gv" class:max={maximized} onkeydown={keys} role="group" aria-label="Provenance graph">
  <div class="bar">
    <div class="grp">
      <button class="ic" onclick={() => zoomBy(0.8)} title="Zoom out (-)" aria-label="Zoom out"><Icon name="minus" /></button>
      <button class="pct" onclick={fit} title="Fit to view (0)" aria-label="Fit to view">{Math.round(t.k * 100)}%</button>
      <button class="ic" onclick={() => zoomBy(1.25)} title="Zoom in (+)" aria-label="Zoom in"><Icon name="plus" /></button>
      <button class="ic" onclick={fit} title="Fit to view (0)" aria-label="Fit"><Icon name="fit" /></button>
    </div>
    <div class="grp">
      <button class="ic" class:on={dir === 'LR'} onclick={() => (dirMode = 'LR')} title={axis ? 'Left to right layout' : 'Time runs left to right'} aria-label="Left to right layout" aria-pressed={dir === 'LR'}><Icon name="lr" /></button>
      <button class="ic" class:on={dir === 'TB'} onclick={() => (dirMode = 'TB')} title={axis ? 'Top to bottom layout' : 'Time runs top to bottom'} aria-label="Top to bottom layout" aria-pressed={dir === 'TB'}><Icon name="tb" /></button>
      <button class="ic" class:on={showLabels} onclick={() => (labelMode = showLabels ? 'off' : 'on')} title="Show or hide edge labels" aria-label="Edge labels" aria-pressed={showLabels}><Icon name="labels" /></button>
      <button class="ic" onclick={resetLayout} title="Reset layout, filters and selection" aria-label="Reset layout"><Icon name="reset" /></button>
    </div>
    <label class="find"><Icon name="search" size={14} /><input bind:value={find} placeholder="Find a node" aria-label="Find a node">{#if matches}<span>{matches.size}</span>{/if}</label>
    <div class="grp end">
      <div class="menu">
        <button class="ic wide" onclick={() => (saveOpen = !saveOpen)} aria-expanded={saveOpen} aria-haspopup="menu" title="Save the graph"><Icon name="save" />Save</button>
        {#if saveOpen}<div class="drop" role="menu"><button role="menuitem" onclick={() => exportAs('svg')}>SVG (vector)</button><button role="menuitem" onclick={() => exportAs('png')}>PNG (image)</button></div>{/if}
      </div>
      <button class="ic" onclick={() => { maximized = !maximized; }} title={maximized ? 'Exit full view (Esc)' : 'Full view'} aria-label={maximized ? 'Exit full view' : 'Full view'}><Icon name={maximized ? 'min' : 'max'} /></button>
    </div>
  </div>

  <div class="legend" aria-label="Filter by kind">
    {#each KINDS as [k, label]}{#if counts[k]}
      <button class:off={hidden.includes(k)} onclick={() => toggleKind(k)} aria-pressed={!hidden.includes(k)} title="Show or hide {label}"><i class={k}></i>{label} <span>{counts[k]}</span></button>
    {/if}{/each}
    {#if hubCount}<span class="hubnote" title="Hover or select the agent to see these edges">{hubCount} agent links shown on focus</span>{/if}
    <span class="axis">{axis || (dir === 'LR' ? 'earlier on the left, later on the right' : 'earlier at the top, later below')}</span>
  </div>

  <div class="stage" bind:this={wrap}>
    <svg bind:this={svgEl} class="graph" class:lineage={!!selected} role="group" aria-label="Graph. Plus and minus zoom, zero fits."
      onkeydown={e => { if (e.key === 'Escape') saveOpen = false; }}
      onclick={e => { if (e.target === svgEl) selected = null; saveOpen = false; }}>
      <defs>
        <marker id="{uid}a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4C5563" /></marker>
        <marker id="{uid}i" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#7B3596" /></marker>
        <marker id="{uid}g" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#B5701A" /></marker>
      </defs>
      <g class="viewport" bind:this={viewportEl} transform="translate({t.x},{t.y}) scale({t.k})">
        {#if L.agentBand != null}
          {#if dir === 'LR'}<line class="band" x1={bounds.x0} x2={bounds.x1} y1={L.agentBand} y2={L.agentBand} /><text class="bandt" x={bounds.x0 + 2} y={L.agentBand + 15}>responsible agents</text>
          {:else}<line class="band" y1={bounds.y0} y2={bounds.y1} x1={L.agentBand} x2={L.agentBand} /><text class="bandt" x={L.agentBand + 6} y={bounds.y0 + 12}>responsible agents</text>{/if}
        {/if}
        <g class="links">
          {#each edges as l (l.id)}{#if hubOn(l)}
            <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
            <g class="l" class:inf={l.inferred} class:ag={l.agent} class:dim={!edgeOn(l)} data-source={l.source} data-target={l.target} data-p={l.label} data-inferred={l.inferred ? '1' : '0'} onclick={e => { e.stopPropagation(); onPick?.(l.id); }}>
              <path class="hit" d={l.path} />
              <path class="vis" d={l.path} marker-end="url(#{uid}{l.inferred ? 'i' : l.agent ? 'g' : 'a'})" />
              <title>{l.label}{l.inferred ? ' (inferred)' : ''}: select to see why</title>
            </g>
          {/if}{/each}
        </g>
        <g class="labels">
          {#each edges as l (l.id)}{#if labelOn(l)}<text x={l.lx} y={l.ly + 3} class:inf={l.inferred}>{l.label}</text>{/if}{/each}
        </g>
        <g class="nodes">
          {#each nodes as n (n.id)}
            <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
            <g class="n {n.kind}" class:pinned={moved.has(n.id)} class:sel={n.id === selected} class:up={lineage?.up.has(n.id)} class:down={lineage?.down.has(n.id)} class:dim={!nodeOn(n.id)}
              transform="translate({n.x},{n.y})" tabindex="0" role="button" aria-label="{n.label}, {n.kind}" data-id={n.id} data-label={n.label} use:dragNode={n.id}
              onclick={e => { e.stopPropagation(); selected = selected === n.id ? null : n.id; }} onkeydown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selected = selected === n.id ? null : n.id; } }}
              onmouseenter={() => (hovered = n.id)} onmouseleave={() => (hovered = null)} ondblclick={e => { e.stopPropagation(); const m = new Map(moved); m.delete(n.id); moved = m; }}>
              {#if n.kind === 'entity'}<ellipse class="shape" rx={n.w / 2} ry={n.h / 2} />
              {:else if n.kind === 'agent'}<path class="shape" d="M{-n.w / 2},{-n.h / 2 + 11} L0,{-n.h / 2} L{n.w / 2},{-n.h / 2 + 11} L{n.w / 2},{n.h / 2} L{-n.w / 2},{n.h / 2} Z" />
              {:else if n.kind === 'influence'}<path class="shape" d="M{-n.w / 2},0 L0,{-n.h / 2} L{n.w / 2},0 L0,{n.h / 2} Z" />
              {:else}<rect class="shape" x={-n.w / 2} y={-n.h / 2} width={n.w} height={n.h} rx={n.kind === 'activity' ? 2 : 7} />{/if}
              <text text-anchor="middle" y={n.kind === 'agent' ? 5 : 0}>{#each n.lines as line, i}<tspan x="0" dy={i ? '1.2em' : `${0.35 - (n.lines.length - 1) * 0.6}em`}>{line}</tspan>{/each}</text>
              <title>{n.id}{'\n'}{n.types.join(', ') || 'no PROV type'}{'\n'}Select to trace lineage. Drag to move, double-click to return.</title>
            </g>
          {/each}
        </g>
      </g>
    </svg>

    {#if !nodes.length}<p class="empty">Nothing to draw yet. Add a statement and it appears here.</p>{/if}
    {#if notice}<p class="notice" role="status">{notice}</p>{/if}

    {#if nodes.length > 12 && !selected}
      {@const b = bounds}
      <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
      <svg class="mini" viewBox="{b.x0} {b.y0} {b.x1 - b.x0} {b.y1 - b.y0}" onclick={miniClick} role="img" aria-label="Overview map">
        {#each nodes as n (n.id)}<rect class={n.kind} x={n.x - n.w / 2} y={n.y - n.h / 2} width={n.w} height={n.h} />{/each}
        <rect class="view" x={-t.x / t.k} y={-t.y / t.k} width={w / t.k} height={h / t.k} vector-effect="non-scaling-stroke" />
      </svg>
    {/if}

    {#if selNode}
      <div class="sel">
        <div class="selhead"><b>{selNode.label}</b><button class="ic" onclick={() => (selected = null)} aria-label="Clear selection"><Icon name="close" size={14} /></button></div>
        <p>{selNode.types.join(', ') || 'no PROV type'}</p>
        <p class="lin"><span class="uu">{lineage.up.size} {axis ? 'reachable by arrows' : 'in its history'}</span><span class="dd">{lineage.down.size} {axis ? 'reach this node' : 'depend on it'}</span></p>
        <ul>{#each selFacts as f}<li><button class="lk" onclick={() => onPick?.(f.k)}>{disp(f.s)} {disp(f.p)} {disp(f.o)}</button> <span class="rule">{f.rule === 'asserted' ? 'stated' : f.rule}</span></li>{/each}</ul>
      </div>
    {/if}
  </div>
  {@render children?.()}
</div>

<style>
  .gv { flex: 1; min-height: 0; display: flex; flex-direction: column; background: var(--surface); }
  .gv.max { position: fixed; inset: 0; z-index: 100; }
  .bar { flex: none; display: flex; flex-wrap: wrap; align-items: center; gap: 0.35rem 0.5rem; padding: 0.4rem 0.55rem; border-bottom: 1px solid var(--line); background: var(--paper); }
  .grp { display: flex; align-items: center; gap: 1px; background: var(--line); border: 1px solid var(--line); border-radius: var(--radius); overflow: visible; }
  .grp.end { margin-left: auto; }
  .ic, .pct { display: inline-flex; align-items: center; justify-content: center; gap: 0.3rem; min-width: 2rem; height: 2rem; border: 0; background: var(--surface); color: var(--soft); cursor: pointer; font-size: 0.78rem; font-weight: 550; }
  .ic:hover, .pct:hover { color: var(--ink); background: var(--sunken); }
  .ic.on { color: var(--accent); background: var(--accent-soft); }
  .ic.wide { padding: 0 0.55rem; }
  .pct { min-width: 3.1rem; font-variant-numeric: tabular-nums; }
  .menu { position: relative; display: flex; }
  .drop { position: absolute; right: 0; top: calc(100% + 4px); z-index: 20; display: grid; min-width: 9.5rem; background: var(--surface); border: 1px solid var(--line-strong); border-radius: var(--radius); box-shadow: 0 8px 22px rgb(20 25 35 / 0.16); overflow: hidden; }
  .drop button { all: unset; padding: 0.45rem 0.7rem; font-size: 0.84rem; cursor: pointer; }
  .drop button:hover, .drop button:focus-visible { background: var(--accent-soft); }
  .find { display: flex; align-items: center; gap: 0.3rem; flex: 1 1 7rem; max-width: 13rem; height: 2.1rem; padding: 0 0.45rem; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); color: var(--faint); }
  .find input { flex: 1; min-width: 0; border: 0; outline: 0; background: none; color: var(--ink); font-size: 0.82rem; }
  .find span { font-size: 0.72rem; }
  .legend { flex: none; display: flex; flex-wrap: wrap; align-items: center; gap: 0.1rem 0.25rem; padding: 0.22rem 0.55rem; border-bottom: 1px solid var(--line); font-size: 0.76rem; }
  .legend button { all: unset; display: inline-flex; align-items: center; gap: 0.3rem; padding: 0.1rem 0.35rem; border-radius: 4px; color: var(--body); cursor: pointer; }
  .legend button:hover { background: var(--sunken); }
  .legend button:focus-visible { outline: 2px solid var(--accent); }
  .legend button.off { opacity: 0.4; text-decoration: line-through; }
  .legend button span { color: var(--faint); font-variant-numeric: tabular-nums; }
  .legend i { width: 0.85rem; height: 0.7rem; border: 1.4px solid; flex: none; }
  .legend .entity { background: var(--ent); border-color: var(--ent-line); border-radius: 50%; width: 1.05rem; }
  .legend .activity { background: var(--act); border-color: var(--act-line); }
  .legend .agent { background: var(--agt); border-color: var(--agt-line); clip-path: polygon(50% 0, 100% 35%, 100% 100%, 0 100%, 0 35%); }
  .legend .influence { background: var(--inf-soft); border-color: var(--inf); transform: rotate(45deg) scale(0.75); width: 0.75rem; height: 0.75rem; }
  .legend .unknown { background: #E4E6EA; border-color: #80868F; border-style: dotted; }
  .legend .clash { background: #F7BDB6; border-color: var(--bad); }
  .hubnote { color: var(--agt-line); font-size: 0.72rem; margin-left: 0.3rem; }
  .axis { margin-left: auto; color: var(--faint); font-size: 0.72rem; }
  .stage { position: relative; flex: 1; min-height: 0; overflow: hidden; background: #FDFCFA; background-image: radial-gradient(#E5E1D8 0.8px, transparent 0.8px); background-size: 18px 18px; }
  .graph { position: absolute; inset: 0; width: 100%; height: 100%; display: block; cursor: grab; touch-action: none; }
  .graph:active { cursor: grabbing; }
  .graph:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .graph :global(.band) { stroke: #D3CCBE; stroke-width: 1; stroke-dasharray: 2 4; }
  .graph :global(.bandt) { fill: #8A919B; font-family: Inter Variable, system-ui, sans-serif; font-size: 10px; font-weight: 600; letter-spacing: 0.04em; }
  .graph :global(g.l path) { fill: none; }
  .graph :global(g.l .vis) { stroke: #4C5563; stroke-width: 1.35; }
  .graph :global(g.l .hit) { stroke: transparent; stroke-width: 13; cursor: pointer; }
  .graph :global(g.l.ag .vis) { stroke: #C58A3D; stroke-width: 1.05; }
  .graph :global(g.l.inf .vis) { stroke: #7B3596; stroke-dasharray: 5 4; }
  .graph :global(g.l:hover .vis) { stroke-width: 2.7; }
  .graph :global(.labels text) { font-family: Inter Variable, system-ui, sans-serif; font-size: 9.5px; fill: #3F4854; text-anchor: middle; pointer-events: none; paint-order: stroke; stroke: #FDFCFA; stroke-width: 3.5px; stroke-linejoin: round; }
  .graph :global(.labels text.inf) { fill: #7B3596; }
  .graph :global(g.n) { cursor: pointer; outline: none; }
  .graph :global(g.n .shape) { stroke-width: 1.4; }
  .graph :global(g.n text) { font-family: JetBrains Mono Variable, Consolas, monospace; font-size: 11px; font-weight: 500; fill: #18202B; pointer-events: none; }
  .graph :global(g.n.entity .shape) { fill: #FBE88A; stroke: #A98F16; }
  .graph :global(g.n.activity .shape) { fill: #BAC8F7; stroke: #3D57B4; }
  .graph :global(g.n.agent .shape) { fill: #F9CF8F; stroke: #B5701A; }
  .graph :global(g.n.influence .shape) { fill: #F3E9F7; stroke: #7B3596; stroke-dasharray: 4 3; }
  .graph :global(g.n.unknown .shape) { fill: #ECEDEF; stroke: #80868F; stroke-dasharray: 2 2; }
  .graph :global(g.n.clash .shape) { fill: #F7BDB6; stroke: #AE2A1E; stroke-width: 3; }
  .graph :global(g.n:hover .shape), .graph :global(g.n:focus-visible .shape) { stroke-width: 2.6; }
  .graph :global(g.n.up .shape) { stroke: #7B3596; stroke-width: 3; }
  .graph :global(g.n.down .shape) { stroke: #17693B; stroke-width: 3; }
  .graph :global(g.n.sel .shape) { stroke: #18202B; stroke-width: 3.6; }
  .graph :global(.dim) { opacity: 0.12; }
  .empty { position: absolute; inset: 0; display: grid; place-items: center; margin: 0; padding: 1rem; text-align: center; color: var(--soft); font-family: var(--serif); font-size: 1.05rem; pointer-events: none; }
  .notice { position: absolute; left: 50%; top: 0.6rem; transform: translateX(-50%); margin: 0; padding: 0.25rem 0.7rem; background: var(--ink); color: #fff; border-radius: var(--radius); font-size: 0.8rem; }
  .mini { position: absolute; right: 0.5rem; bottom: 0.5rem; width: 150px; height: 96px; background: rgb(255 255 255 / 0.92); border: 1px solid var(--line-strong); border-radius: 4px; cursor: crosshair; }
  .mini rect { fill: #C6CBD3; }
  .mini rect.entity { fill: #EBD25A; } .mini rect.activity { fill: #8FA3EA; } .mini rect.agent { fill: #EDB263; } .mini rect.influence { fill: #C9A4D8; } .mini rect.clash { fill: #DA6A5D; }
  .mini rect.view { fill: rgb(47 79 181 / 0.1); stroke: var(--accent); stroke-width: 1.5; }
  .sel { position: absolute; left: 0.5rem; bottom: 0.5rem; width: min(25rem, calc(100% - 1rem)); max-height: min(55%, 20rem); display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--line-strong); border-radius: var(--radius); box-shadow: 0 8px 24px rgb(20 25 35 / 0.16); padding: 0.45rem 0.65rem; font-size: 0.82rem; }
  .selhead { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; color: var(--ink); font-family: var(--mono); overflow-wrap: anywhere; }
  .selhead .ic { min-width: 1.6rem; height: 1.6rem; flex: none; }
  .sel p { margin: 0 0 0.15rem; color: var(--soft); }
  .lin { display: flex; gap: 0.8rem; font-weight: 600; }
  .uu { color: var(--inf); } .dd { color: var(--ok); }
  .sel ul { list-style: none; padding: 0; margin: 0.15rem 0 0; overflow: auto; }
  .sel li { padding: 0.08rem 0; }
  .rule { font-size: 0.68rem; color: var(--faint); }
</style>
