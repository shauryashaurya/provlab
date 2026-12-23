<script>
  import Why from './Why.svelte';
  import { disp as short } from '../lib/ontology.js';
  import { RULES } from '../lib/reasoner.js';
  let { res, k, open, depth = 0 } = $props();
  let f = $derived(res.facts.get(k));
</script>
{#if f}
  <div class="why" style:margin-left={depth ? '14px' : '0'}>
    <div><code>{short(f.s)} {short(f.p)} {short(f.o)}</code></div>
    {#if f.rule === 'asserted'}
      <div class="r">asserted in the graph</div>
    {:else}
      <div class="r"><b>{f.rule}</b>: {RULES[f.rule]}. Axiom from the file: <button class="lk" onclick={() => open(f.axiom[0])}>{short(f.axiom[0])}</button> <code>{f.axiom[1]}</code> <code>{f.axiom[2].startsWith('(') ? f.axiom[2].replace(/http:\/\/www\.w3\.org\/ns\/prov#/g, 'prov:') : short(f.axiom[2])}</code></div>
      {#if depth < 6}{#each f.because as b}<Why {res} k={b} {open} depth={depth + 1} />{/each}{/if}
    {/if}
  </div>
{/if}
<style>
  .why { border-left: 2px solid var(--inf); padding: 2px 0 2px 8px; margin-top: 4px; font-size: 13px; }
  .r { color: var(--soft); }
</style>
