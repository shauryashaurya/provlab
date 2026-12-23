<script>
  import { engine } from '../lib/lab.js';
  import { prefix, turtle } from '../lib/course/workload.js';
  import { gradeQuery, tasks } from '../lib/course/practice.js';
  let { data, initial } = $props();
  let version = $state(2), task = $state(0), result = $state.raw(null), error = $state(''), busy = $state(false);
  const starter = 'SELECT ?plan WHERE { ?job c:plan ?plan }';
  let text = $state(starter);
  $effect(() => { task = initial; });
  function clear() { result = null; error = ''; }
  async function check() {
    clear();
    busy = true;
    try { result = gradeQuery(await engine(), data, version, task, text); }
    catch (e) { error = e.message; }
    finally { busy = false; }
  }
</script>
<details class="course-details">
  <summary>SPARQL practice · Check a query on both versions</summary>
  <p>Each graph describes one representative execution per primary pipeline. The input is a fixed snapshot. The additional engine comparisons and timing repetitions are in the capture file.</p>
  <div class="controls">
    <label>Task <select bind:value={task} disabled={busy} onchange={() => { text = starter; clear(); }}>
      {#each ['Input and predicate','Result lineage','Common filters','Eligible pairs'] as label,i}<option value={i}>{label}</option>{/each}
    </select></label>
    <label>Version <select bind:value={version} disabled={busy} onchange={clear}><option value={1}>1</option><option value={2}>2</option></select></label>
  </div>
  <p>{tasks[task][0]} Both prefixes are supplied.</p>
  <pre>{prefix}</pre>
  <textarea aria-label="Course SPARQL" spellcheck="false" bind:value={text} oninput={clear} disabled={busy}></textarea>
  <div class="controls">
    <button class="btn primary" disabled={busy} onclick={check}>Run and check</button>
    <button class="btn" disabled={busy} onclick={() => { text = tasks[task][1]; clear(); }}>Use reference query</button>
  </div>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if result}
    <p class="note" role="status">{result.replay ? 'Correct on both versions.' : result.matches ? 'This version matches. The other version differs.' : 'Check the variable names, values and duplicate counts.'}</p>
    <pre>{JSON.stringify(result.rows, null, 2)}</pre>
  {/if}
  <details><summary>Inspect the selected graph</summary><pre>{turtle(data,version)}</pre></details>
</details>
<style>
  .course-details { margin-top: 1rem; }
  textarea { width: 100%; min-height: 8rem; border: 1px solid var(--line); font: 0.9rem/1.5 var(--mono); padding: 0.6rem; }
</style>
