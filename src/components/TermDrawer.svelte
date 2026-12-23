<script>
  import TermCard from './TermCard.svelte';
  import Icon from './Icon.svelte';
  let { ix, term = $bindable(null) } = $props();
</script>
<svelte:window onkeydown={e => { if (e.key === 'Escape') term = null; }} />
{#if term}
  <button class="scrim" aria-label="Close term" onclick={() => (term = null)}></button>
  <aside class="drawer" aria-label="Term details"><button class="x" onclick={() => (term = null)} aria-label="Close"><Icon name="close" /></button><TermCard {ix} iri={term} open={x => (term = x)} /></aside>
{/if}

<style>
  .scrim { position: fixed; inset: 0; z-index: 110; border: 0; background: rgb(20 25 35 / 0.32); }
  .drawer { position: fixed; z-index: 111; inset: 0 0 0 auto; width: min(34rem, 100vw); overflow: auto; background: var(--surface); box-shadow: -10px 0 30px rgb(20 25 35 / 0.22); padding: 0.8rem; }
  .x { float: right; display: grid; place-items: center; width: 2.1rem; height: 2.1rem; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); cursor: pointer; position: relative; z-index: 1; }
</style>
