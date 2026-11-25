<script>
  import { short } from '../lib/ontology.js';
  let { ix, name, open, full = false } = $props();
  let t = $derived(ix.terms.get('http://www.w3.org/ns/prov#' + name));
  const bare = x => short(x).replace('prov:', '');
  const side = d => [...d.iris.map(bare), ...d.unions.map(u => u.map(bare).join(' or '))].join(' and ');
  let shape = $derived.by(() => {
    if (!t || t.kind !== 'Class') return t?.kind === 'AnnotationProperty' ? 'note' : 'prop';
    const up = ix.ancestors(t.iri), P = 'http://www.w3.org/ns/prov#';
    return up.has(P + 'Influence') ? 'influence' : up.has(P + 'Activity') ? 'activity' : up.has(P + 'Agent') ? 'agent' : up.has(P + 'Entity') ? 'entity' : 'other';
  });
  let parent = $derived(t ? t.supers.filter(x => x.startsWith('http://www.w3.org/ns/prov#')).map(bare).join(', ') : '');
</script>

{#if t}
  <button class="row" onclick={() => open(t.iri)}>
    <span class="glyph {shape}" aria-hidden="true"></span>
    <span class="txt">
      <span class="head"><span class="name">{name}</span>
        {#if t.kind !== 'Class' && (side(t.domain) || side(t.range))}<span class="sig">{side(t.domain) || 'anything'} &rarr; {side(t.range) || 'anything'}</span>
        {:else if parent}<span class="sig">a kind of {parent}</span>{/if}
      </span>
      {#if t.definition}<span class="def" class:full>{t.definition}</span>{/if}
    </span>
  </button>
{/if}

<style>
  .row { all: unset; box-sizing: border-box; display: flex; gap: 0.6rem; width: 100%; padding: 0.5rem 0.6rem; cursor: pointer; border-radius: 4px; }
  .row:hover { background: var(--sunken); }
  .row:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .glyph { flex: none; width: 1.05rem; height: 0.8rem; margin-top: 0.32rem; border: 1.4px solid var(--line-strong); background: var(--surface); }
  .entity { background: var(--ent); border-color: var(--ent-line); border-radius: 50%; }
  .activity { background: var(--act); border-color: var(--act-line); }
  .agent { background: var(--agt); border-color: var(--agt-line); clip-path: polygon(50% 0, 100% 35%, 100% 100%, 0 100%, 0 35%); }
  .influence { background: var(--inf-soft); border-color: var(--inf); transform: rotate(45deg) scale(0.72); width: 0.8rem; height: 0.8rem; margin-left: 0.12rem; }
  .prop { height: 0; border: 0; border-top: 2px solid var(--ink); margin-top: 0.72rem; position: relative; }
  .prop::after { content: ''; position: absolute; right: -1px; top: -5px; border-left: 6px solid var(--ink); border-top: 4px solid transparent; border-bottom: 4px solid transparent; }
  .note { border-style: dashed; }
  .txt { min-width: 0; display: block; }
  .head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 0.65rem; }
  .name { font-family: var(--mono); font-size: 0.92rem; font-weight: 600; color: var(--ink); overflow-wrap: anywhere; }
  .sig { font-size: 0.78rem; color: var(--soft); overflow-wrap: anywhere; }
  .def { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; margin-top: 0.1rem; font-family: var(--serif); font-size: 0.97rem; line-height: 1.4; color: var(--body); }
  .def.full { display: block; }
</style>
