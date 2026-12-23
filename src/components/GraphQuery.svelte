<script>
  import { engine, rows } from '../lib/lab.js';
  let { task, graph, tests = [], draft = $bindable() } = $props();
  let answer = $state.raw(null), message = $state(''), busy = $state(false), correct = $state(false);
  function clear() { answer = null; message = ''; correct = false; }
  $effect(() => { void graph; clear(); });
  function signature(result) {
    // Preserve multiplicity, binding names, term types and datatypes.
    if (!Array.isArray(result) || result.some(r => !(r instanceof Map))) throw Error('Use a SELECT query.');
    return JSON.stringify(result.map(row => JSON.stringify([...row].map(([k,v]) => [k, v.toString()]).sort())).sort());
  }
  async function run(check) {
    clear();
    busy = true;
    try {
      const ox = await engine();
      for (const [i, text] of [graph, ...tests].entries()) {
        const store = new ox.Store();
        try {
          store.load(text, { format: 'text/turtle' });
          const data = store.query(draft ?? task.starter);
          if (!i) answer = rows(data);
          if (!check) return;
          if (signature(data) !== signature(store.query(task.ref))) {
            message = i ? 'The query matches this input and fails a second case. Check the conditions.' :
              'Check the bindings, variable names and duplicate counts against the graph.';
            return;
          }
        } finally { store.free?.(); }
      }
      correct = true;
      message = tests.length ? 'Correct on all ' + (tests.length + 1) + ' inputs.' : 'Correct on this graph.';
    } catch (e) { message = e.message; }
    finally { busy = false; }
  }
</script>
<div class="ex">
  <p class="prompt">{task.prompt}</p>
  <textarea rows="7" aria-label="SPARQL query" spellcheck="false" disabled={busy} value={draft ?? task.starter}
    oninput={e => { draft = e.target.value; clear(); }}></textarea>
  <div class="controls">
    <button class="btn primary" disabled={busy} onclick={() => run(false)}>Run query</button>
    <button class="btn" disabled={busy} onclick={() => run(true)}>Check answer</button>
    <button class="ghost" disabled={busy} onclick={() => { draft = task.starter; clear(); }}>Reset</button>
  </div>
  {#if message}<p role="status" class:correct>{message}</p>{/if}
  {#if answer}
    <div class="scroll"><table><thead><tr>{#each answer.cols as c}<th>{c}</th>{/each}</tr></thead>
      <tbody>{#each answer.rows.slice(0,100) as row}<tr>{#each row as v}<td>{v}</td>{/each}</tr>{/each}</tbody>
    </table></div>
    <p class="small">{answer.rows.length} rows{answer.rows.length > 100 ? ' · first 100 shown' : ''}</p>
  {/if}
  <details><summary>Hint</summary>{task.hint}</details>
  <details><summary>Reference query</summary><pre>{task.ref}</pre>
    <button class="btn" disabled={busy} onclick={() => { draft = task.ref; clear(); }}>Use reference query</button>
  </details>
  <details><summary>Inspect the query graph</summary><pre>{graph}</pre></details>
</div>
<style>
  .prompt { font: 1.08rem/1.4 var(--serif); color: var(--ink); margin: 0 0 0.6rem; }
  [role=status] { color: var(--bad); }
  .correct { color: var(--ok); }
</style>
