<script>
  import { loopExample } from '../lib/discovery/loop.js';
  let { state, result, error, motion } = $props();
  function preset(formula, rows, tax) {
    state.source = loopExample.replace('base + tax', formula);
    state.rows = JSON.stringify(rows);
    state.base = 12;
    state.tax = tax;
  }
</script>
<h3 class="section-title">Loop exercise</h3>
<div class="ex">
  <p>Use the three-line Python form shown. Change the rate operands to base, tax or x. Use +, * or // with spaces. The interpreter models integer arithmetic and a fresh output list. It never executes arbitrary source.</p>
  <div class="controls">
    <button class="btn" onclick={() => preset('base + tax',[1,2,3],2)}>Invariant</button>
    <button class="btn" onclick={() => preset('x + tax',[1,2,3],2)}>Row dependent</button>
    <button class="btn" onclick={() => preset('base // tax',[],0)}>Empty loop</button>
  </div>
  <textarea aria-label="Loop source" spellcheck="false" rows="4" bind:value={state.source}></textarea>
  <div class="controls">
    <label>xs <input bind:value={state.rows} size="14" /></label>
    <label>base <input type="number" bind:value={state.base} /></label>
    <label>tax <input type="number" bind:value={state.tax} /></label>
  </div>
  {#if error}<p role="alert">{error}</p>
  {:else if motion}
    <table><thead><tr><th>Version</th><th>Output or error</th><th>Evaluations</th></tr></thead>
      <tbody>{#each [result.original,result.moved] as row,i}
        {#if row}<tr><td>{i ? 'Unconditional move' : 'Original'}</td><td>{row.error ?? JSON.stringify(row.out)}</td><td>{row.evaluations}</td></tr>{/if}
      {/each}</tbody>
    </table>
    <p class="note">{!result.invariant ? 'Keep the assignment inside the loop. It reads x.' :
      !result.total ? 'Keep the assignment inside the loop. Division can fail.' :
      'The expression is invariant and defined for these parameters.'}
      {#if result.moved}{result.equal ? ' Both observations agree.' : ' The observations differ.'}{/if}</p>
    <p>Selected program</p><pre>{result.candidate}</pre>
  {/if}
</div>
<style>
  input { width: 8rem; max-width: 100%; }
</style>
