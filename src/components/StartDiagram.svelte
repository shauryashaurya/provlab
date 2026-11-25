<script>
  import { short, NS } from '../lib/ontology.js';
  let { ix, open } = $props();
  // Entity left, Activity right, Agent below; each arrow's ends come from the property's domain and range in prov.ttl
  const POS = { Entity: { x: 150, y: 170 }, Activity: { x: 610, y: 170 }, Agent: { x: 380, y: 440 } };
  const name = x => short(x || '').replace('prov:', '');
  const ROUTES = {
    'Entity>Activity': { d: 'M214,150 C320,92 440,92 546,150', x: 380, y: 106 },
    'Activity>Entity': { d: 'M546,192 C440,250 320,250 214,192', x: 380, y: 236 },
    'Entity>Agent': { d: 'M178,201 C205,300 255,375 318,420', x: 208, y: 318 },
    'Activity>Agent': { d: 'M582,202 C555,300 505,375 442,420', x: 552, y: 318 },
    'Entity>Entity': { d: 'M112,142 C60,50 240,50 188,142', x: 150, y: 58 },
    'Activity>Activity': { d: 'M572,142 C520,50 700,50 648,142', x: 610, y: 58 },
    'Agent>Agent': { d: 'M345,476 C285,560 475,560 415,476', x: 380, y: 548 },
  };
  let props = $derived([...ix.terms.values()].filter(t => t.category === 'starting-point' && t.kind !== 'Class'));
  let arrows = $derived(props.filter(t => t.kind === 'ObjectProperty').map(t => ({ t, r: ROUTES[`${name(t.domain.iris[0])}>${name(t.range.iris[0])}`] })).filter(a => a.r));
  let attrs = $derived(props.filter(t => t.kind === 'DatatypeProperty'));
</script>

<svg viewBox="0 0 760 580" role="img" aria-label="The starting-point terms of PROV-O, drawn from their domains and ranges">
  <defs><marker id="sa" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#18202B" /></marker></defs>
  {#each arrows as a}<path class="arc" d={a.r.d} marker-end="url(#sa)" />{/each}
  <g transform="translate({POS.Entity.x},{POS.Entity.y})"><ellipse rx="64" ry="32" class="e" /></g>
  <g transform="translate({POS.Activity.x},{POS.Activity.y})"><rect x="-64" y="-32" width="128" height="64" class="a" /></g>
  <g transform="translate({POS.Agent.x},{POS.Agent.y})"><path d="M-64,-8 L0,-36 L64,-8 L64,34 L-64,34 Z" class="g" /></g>
  {#each ['Entity', 'Activity', 'Agent'] as c}
    <foreignObject x={POS[c].x - 60} y={POS[c].y - (c === 'Agent' ? 6 : 14)} width="120" height="30"><button class="cls" onclick={() => open(NS.prov + c)}>{c}</button></foreignObject>
  {/each}
  {#each arrows as a}
    <foreignObject x={a.r.x - 90} y={a.r.y - 13} width="180" height="26"><button class="lbl" onclick={() => open(a.t.iri)}>{name(a.t.iri)}</button></foreignObject>
  {/each}
  {#each attrs as t, i}
    <foreignObject x="606" y={224 + i * 24} width="150" height="24"><button class="attr" onclick={() => open(t.iri)}>{name(t.iri)}</button></foreignObject>
  {/each}
  <text class="cap" x="610" y={224 + attrs.length * 24 + 14}>both: {short(attrs[0]?.range.iris[0])}</text>
</svg>

<style>
  svg { width: 100%; max-width: 44rem; display: block; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); }
  .arc { fill: none; stroke: var(--ink); stroke-width: 1.5; }
  .e { fill: var(--ent); stroke: var(--ent-line); stroke-width: 1.6; }
  .a { fill: var(--act); stroke: var(--act-line); stroke-width: 1.6; }
  .g { fill: var(--agt); stroke: var(--agt-line); stroke-width: 1.6; }
  button { all: unset; cursor: pointer; display: block; width: 100%; text-align: center; }
  .cls { font-family: var(--serif); font-weight: 650; font-size: 19px; color: var(--ink); }
  .lbl { width: max-content; margin: 0 auto; padding: 1px 6px; font-family: var(--mono); font-size: 14px; color: var(--accent); background: var(--surface); border-radius: 3px; }
  .attr { text-align: left; font-family: var(--mono); font-size: 13px; color: var(--soft); }
  .cap { font-family: var(--sans); font-size: 12px; fill: var(--faint); }
  button:hover { text-decoration: underline; }
  button:focus-visible { outline: 2px solid var(--accent); }
</style>
