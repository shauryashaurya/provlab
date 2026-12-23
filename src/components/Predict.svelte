<script>
  let { p, onanswer } = $props();
  let picked = $state(null);
</script>

<section class="predict" aria-label="Predict before you continue">
  <h3>Predict first</h3>
  <p class="q">{p.q}</p>
  <div class="opts">
    {#each p.options as o, i}
      <button class:right={picked !== null && i === p.answer} class:wrong={picked === i && i !== p.answer} aria-pressed={picked === i} onclick={() => { picked = i; onanswer?.(i); }}>{o}</button>
    {/each}
  </div>
  {#if picked !== null}<p class="why" class:good={picked === p.answer} role="status"><b>{picked === p.answer ? 'Correct.' : 'Not quite.'}</b> {p.why}</p>{/if}
</section>

<style>
  .predict { margin: 1.5rem 0; padding: 0.9rem 1rem; background: var(--accent-soft); border-radius: var(--radius); }
  h3 { margin: 0 0 0.2rem; font-size: 0.74rem; font-weight: 650; letter-spacing: 0.06em; text-transform: uppercase; color: var(--accent); }
  .q { margin: 0 0 0.6rem; font-family: var(--serif); font-size: 1.1rem; line-height: 1.4; color: var(--ink); }
  .opts { display: grid; gap: 0.35rem; }
  button { text-align: left; padding: 0.45rem 0.7rem; background: var(--surface); border: 1px solid #C8D2EF; border-radius: var(--radius); cursor: pointer; font-size: 0.92rem; color: var(--ink); overflow-wrap: anywhere; }
  button:hover { border-color: var(--accent); }
  .right { background: var(--ok-soft); border-color: var(--ok); }
  .wrong { background: var(--bad-soft); border-color: var(--bad); }
  .why { margin: 0.6rem 0 0; font-size: 0.93rem; color: var(--bad); }
  .why.good { color: var(--ok); }
  .why b { font-weight: 650; }
</style>
