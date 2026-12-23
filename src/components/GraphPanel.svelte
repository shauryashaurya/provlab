<script>
  import Graph from './Graph.svelte';
  import Why from './Why.svelte';
  import { short, local } from '../lib/ontology.js';

  let { ix, res, drawn = res, name, status, inference, toggleInference, term = $bindable(null),
    focus = '', axis = '', provOnly = true, available = true, controls } = $props();
  let showGeneric = $state(false), why = $state(null);
  $effect(() => { void drawn; why = null; });
</script>

  <div class="side">
    <div class="opts">
      <label><input type="checkbox" disabled={!available} checked={inference} onchange={toggleInference}> Apply PROV-O axioms</label>
      <label><input type="checkbox" bind:checked={showGeneric}> wasInfluencedBy family</label>
      {@render controls?.()}
      <span class="muted">{status}</span>
    </div>
    {#if res}
      {#if focus}<p class="focus">{focus}</p>{/if}
      <Graph {ix} res={drawn} showInferred={inference} {showGeneric} {provOnly} {name} {axis} onPick={k => (why = k)}>
        {#if (inference && res.clashes.length) || why}
          <div class="under">
            {#if inference && res.clashes.length}<div class="clash">{#each res.clashes as c}<p><b>Clash:</b> {local(c.node)} is both {short(c.a)} and {short(c.b)}, which the ontology declares disjoint.</p>{#each c.because as b}<Why {res} k={b} open={x => (term = x)} />{/each}{/each}</div>{/if}
            {#if why}<div class="whybox"><h3>Why is this here?</h3><Why res={drawn} k={why} open={x => (term = x)} /><button class="ghost" onclick={() => (why = null)}>Close</button></div>{/if}
          </div>
        {/if}
      </Graph>
    {:else}<p class="muted pad">{status}</p>{/if}
  </div>

<style>
  .focus { flex: none; margin: 0; padding: 0.25rem 0.6rem; font-size: 0.75rem; color: var(--soft); background: var(--paper); border-bottom: 1px solid var(--line); }
  .side { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  .opts { flex: none; display: flex; flex-wrap: wrap; align-items: center; gap: 0.15rem 0.9rem; padding: 0.35rem 0.6rem; font-size: 0.82rem; background: var(--surface); border-bottom: 1px solid var(--line); }
  .opts .muted { margin-left: auto; font-size: 0.74rem; }
  .pad { padding: 1rem; }
  .under { flex: 0 1 auto; max-height: 38%; overflow: auto; display: grid; gap: 0.4rem; padding: 0.4rem 0.55rem; border-top: 2px solid var(--ink); background: var(--paper); }
</style>
