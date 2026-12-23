<script>
  import { engine } from '../lib/lab.js';
  import { compareMethods, evaluate, pairs, refresh, select, sharedQuery } from '../lib/course/workload.js';
  import { contract, counterfactual, dependency, enumerate, equivalence, invalidation, traceImpact } from '../lib/course/practice.js';
  let { view = $bindable([]), data, id } = $props();
  let version = $state(2), index = $state(null), option = $state(0), write = $state(1), read = $state(0.25);
  let table = $state('orders_0'), column = $state(4), change = $state('edit'), missing = $state(false);
  let x = $state(2), divisor = $state(0), samples = $state.raw(null), busy = $state(false), error = $state('');
  let impact = $state.raw(null), custom = $state.raw(null), input = $state('');
  async function trace(changes) {
    busy = true; error = '';
    try { impact = traceImpact(await engine(), changes); }
    catch (e) { error = e.message; }
    finally { busy = false; }
  }
  function tryInput() {
    error = '';
    try { custom = enumerate(0, input); }
    catch (e) { error = e.message; }
  }
  const choices = {
    6: ['Edited code','Different arithmetic','New rows','Engine upgrade','Worker count','New policy'],
    8: ['Integer addition','Floating-point grouping','SQL null comparison','Duplicate elimination'],
    11: ['Unique required keys','Duplicate key','Missing key'],
    13: ['Remove filter','Add 3 to the first amount','Double input rows'],
    14: ['Repeated product and unused work','Two constant sums','No useful rewrite'],
    15: ['January · baseline','February · more rows','March · engine upgrade','April · resize workers','May · new policy','June · code change']
  };
  const months = [[], ['rows'], ['engine'], ['workers'], ['policy'], ['code']];
  const pretty = v => JSON.stringify(v, null, 2);
  let jobs = $derived(select(data, version));
  let job = $derived(jobs[index ?? (id === 1 ? 1 : 0)]);
  async function compare() {
    busy = true; error = '';
    try { samples = compareMethods(data, version, await engine()); }
    catch (e) { error = e.message; }
    finally { busy = false; }
  }
  function exerciseGraph() {
    if ([1,2,10].includes(id)) {
      const run = job.id + ' v' + version;
      const recording = data.recordings.find(r => r.job === job.id && r.version === version);
      return [['Result · ' + recording.rows.length + ' groups','wasGeneratedBy',run],
        [run,'used',job.table],[run,'used',recording.engine + ' source'],
        [run,'statusFilter',String(job.status)], [run,'groupBy',data.columns[job.key]]];
    }
    if (id === 3) return [['a','reads','x = ' + x],['b','reads','x = ' + (x+1)],
      ['x = ' + (x+1),'updates','x = ' + x],['Return','requires','a'],['Return','requires','b'],
      ['Return','guard','divisor = ' + divisor]];
    if (id === 4 || id === 9) {
      const decisions = pairs(data,version,write,read);
      const total = decisions.filter(p => p.reason === 'Share').length + ' pairs shared';
      return [[total,'version',String(version)],[total,'writeCost',String(write)],[total,'readCost',String(read)]];
    }
    if (id === 5 || id === 12) {
      const r = refresh(data,table,column,change,missing)[2];
      return [['Refresh','source',table],['Refresh','change',change === 'edit' ? data.columns[column] : change],
        ['Refresh','coverage',missing ? 'Table' : 'Columns'],['Refresh','recompute',r.rerun.length + ' blocks']];
    }
    if (id === 6 || id === 15) {
      const changed = id === 15 ? months[option] : [['code','arithmetic','rows','engine','workers','policy'][option]];
      return invalidation(changed).map(c => [c.claim,c.repeat ? 'repeatFor' : 'retainFor',choices[id][option]]);
    }
    if (id === 7) return ['Plain records','Substrait','RDF','RDF with PROV'].map((m,i) =>
      [m,'finds',samples ? samples[i].matches.length + ' pairs' : 'Compare v' + version]);
    if (id === 8) {
      const rows = equivalence(option);
      return [[choices[id][option],'inputs',rows.length + ' samples'],
        [choices[id][option],'differences',rows.filter(([,a,b]) => a !== b).length + ' mismatches']];
    }
    if (id === 11) {
      const keys = [[1,2,3],[1,1,3],[1,null,3]][option];
      return [['Scan · 3 rows','input',JSON.stringify(keys)],['Join · ' + contract(keys).rows.length + ' rows','input',JSON.stringify(keys)]];
    }
    if (id === 13) {
      const r = counterfactual(data,job.id,option);
      return [['Baseline','input',job.table],[choices[id][option],'changes',job.table],
        [choices[id][option],'output',JSON.stringify(r.before) === JSON.stringify(r.after) ? 'Same groups and sums' : 'Changed result']];
    }
    const s = custom || enumerate(option);
    return [['Selected plan','input',s.p.table],['Selected plan','cost',s.winner.cost + ' operations'],
      ...(s.winner.rules.length ? s.winner.rules : ['Baseline']).map(r => ['Selected plan','rule',r])];
  }
  $effect(() => { view = exerciseGraph(); });
</script>

{#snippet grid(head, rows)}
  <div class="scroll">
    <table><thead><tr>{#each head as h}<th>{h}</th>{/each}</tr></thead>
      <tbody>{#each rows as cells}<tr>{#each cells as v}<td>{v}</td>{/each}</tr>{/each}</tbody>
    </table>
  </div>
{/snippet}
<div class="controls">
  {#if [1,2,4,7,9,10].includes(id)}
    <label>Version <select bind:value={version} disabled={busy} onchange={() => samples = null}><option value={1}>1</option><option value={2}>2</option></select></label>
  {/if}
  {#if [1,2,10,13].includes(id)}
    <label>Pipeline <select value={jobs.indexOf(job)} onchange={e => index = +e.currentTarget.value}>{#each jobs as j,i}
      <option value={i}>{j.id}</option>
    {/each}</select></label>
  {/if}
  {#if choices[id]}
    <label>Case <select bind:value={option} disabled={busy} onchange={() => { impact = null; error = ''; custom = null; input = ''; }}>{#each choices[id] as label, i}<option value={i}>{label}</option>{/each}</select></label>
  {/if}
</div>

{#if [1,2,10].includes(id)}
  {@const recordings = data.recordings.filter(r => r.job === job.id && r.version === version)}
  {@const expected = evaluate(job, data.tables[job.table])}
  <p class="note">{job.table} → status = {job.status} → group by {data.columns[job.key]} → sum amount</p>
  <p>Recorded outputs for {job.id} · version {version}</p>
  {@render grid(['Engine','Output check','Median ms'], recordings.map(r => [r.engine, JSON.stringify(r.rows) === JSON.stringify(expected) ? 'Matches' : 'Differs', [...r.ms].sort((a,b)=>a-b)[1]]))}
  {#each recordings as r}
    <details open={id === 10 || id === 1}><summary>{r.engine} {data.versions[r.engine]} · query, rows and elapsed ms</summary>
      <pre>{r.source}</pre><p>Rows · {JSON.stringify(r.rows)}</p><p>Milliseconds · {r.ms.join(' / ')}</p></details>
  {/each}
  <p class="small">Each engine ran once to warm up, then three times with result collection. Input preparation and sorting for comparison are excluded. Engines use different execution paths. Only p00 version 2 has all three recordings.</p>
  <details open={id === 2}><summary>Substrait 0.58 plan</summary><pre>{pretty(job.plan)}</pre></details>
  <details><summary>Table snapshot</summary>{@render grid(data.columns, data.tables[job.table])}</details>
  <p class="small">The plan is generated from the workload definition. It describes the logical query. The recorded engine outputs provide a check on this mapping for these rows.</p>
{:else if id === 3}
  <div class="controls">
    <label>x <select bind:value={x}>{#each [-2,0,2,4] as n}<option value={n}>{n}</option>{/each}</select></label>
    <label>Divisor <select bind:value={divisor}>{#each [0,1,5] as n}<option value={n}>{n}</option>{/each}</select></label>
  </div>
  <pre>{'a = x * 10\nx = x + 1\nb = x * 10\nunused = 10 // divisor\nreturn a + b'}</pre>
  {@const result = dependency(x,divisor)}
  {@render grid(['Program','Observed outcome in the model'], [['Original',result.original],['Remove division',result.deleteDivision],['Use a for b',result.reuseProduct]])}
  <p class="note">A zero divisor masks the stale product because the return is never reached. Try a nonzero divisor. This is a fixed integer model with explicit division failure.</p>
{:else if id === 4 || id === 9}
  <div class="controls">{#each ['Write','Read'] as label,i}
    <label>{label} cost
      {#if i === 0}<select bind:value={write}>{#each [0.25,0.5,1,2,4] as n}<option value={n}>{n}</option>{/each}</select>
      {:else}<select bind:value={read}>{#each [0,0.25,0.5,1] as n}<option value={n}>{n}</option>{/each}</select>{/if}
    </label>
  {/each}</div>
  {@const decision = pairs(data,version,write,read)}
  <p>Two scans cost 48 units. One scan plus a write and two reads costs 24 + retained rows × ({write} + 2 × {read}).</p>
  {@render grid(['Table','Kept','Shared cost','Decision'],decision.map(d=>[d.table,d.kept,d.after,d.reason]))}
  <p class="note">{decision.filter(p=>p.reason==='Share').length} pairs qualify. Estimated saving · {decision.reduce((n,p)=>n+(p.reason==='Share'?p.before-p.after:0),0)} cost units.</p>
  <details><summary>Inputs and output checks for each pair</summary><pre>{pretty(decision)}</pre></details>
  <p class="small">Costs are assumptions. Sharing uses the first filter for both consumers. The simulation checks grouped outputs even when policy would prohibit reuse.</p>
{:else if id === 5 || id === 12}
  <div class="controls">
    <label>Table <select bind:value={table}>{#each Object.keys(data.tables) as t}<option>{t}</option>{/each}</select></label>
    <label>Change <select bind:value={change}><option value="edit">Edit first row</option><option value="append">Append</option><option value="delete">Delete first row</option></select></label>
    {#if change === 'edit'}<label>Field <select bind:value={column}>{#each data.columns as k,i}<option value={i}>{k}</option>{/each}</select></label>{/if}
    <label><input type="checkbox" bind:checked={missing} /> Hide column dependencies</label>
  </div>
  {@const runs = refresh(data,table,column,change,missing)}
  {@render grid(['Strategy','Blocks','Rows read','Extra key bytes','Equal'], runs.map(r=>[r.mode,r.rerun.length,r.scanned,r.extraBytes,r.equal?'Yes':'No']))}
  <p class="note">Recomputed blocks · {runs[2].rerun.join(', ') || 'None'}<br/>Changed outputs · {runs[2].changedOutputs.join(', ') || 'None'}</p>
  <p class="small">Two blocks per pipeline split at row 12. Counts cover rows processed by the aggregation, excluding key checks. Bytes measure serialized projected keys only. The experiment compares the merged partial sums against full recomputation.</p>
  <details><summary>Block lists and single-run timings</summary><pre>{pretty(runs)}</pre></details>
{:else if id === 6 || id === 15}
  {@const changed = id === 15 ? months[option] : [['code','arithmetic','rows','engine','workers','policy'][option]]}
  {@const claims = invalidation(changed)}
  <p>Changed inputs · {changed.join(', ') || 'None'}</p>
  {@render grid(['Claim','Depends on','Action'], claims.map(r=>[r.claim,r.inputs.join(', '),r.repeat?'Repeat':'Retain']))}
  <p class="note">{claims.filter(r=>r.repeat).length} of {claims.length} checks depend on the change. A decision is reassessed whenever any supporting check changes.</p>
  <p class="small">This exercise uses declared dependencies. The proof assumes fixed arithmetic. Each simulated month starts with a verified previous month.</p>
  <button class="btn primary" disabled={busy} onclick={() => trace(changed)}>Trace affected reports with PROV</button>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if impact}
    <p class="note" role="status">Both traversals identify {impact.reports.join(', ') || 'no affected reports'}.</p>
    <p>The path starts at each report, visits its generating activity and follows the inputs it used. Repeating those two steps reaches the original premise.</p>
    <pre>{impact.sparql}</pre>
    <details><summary>Simulated history in Turtle</summary><pre>{impact.graph}</pre></details>
  {/if}
  {#if id === 15}
    {@render grid(['Month','Checks repeated'],months.map((m,i)=>[choices[15][i].split(' · ')[0],invalidation(m).filter(c=>c.repeat).map(c=>c.claim).join(', ') || 'Baseline']))}
  {/if}
{:else if id === 7}
  <button class="btn primary" disabled={busy} onclick={compare}>{busy ? 'Comparing…' : 'Compare four methods'}</button>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if samples}
    {@render grid(['Method','Pairs','Bytes','Mean ms'],samples.map(s=>[s.method,s.matches.length,s.bytes,(s.times.reduce((a,b)=>a+b,0)/4).toFixed(3)]))}
    <p class="note">All four returned the same pairs · {samples[0].matches.join(', ')}.</p>
    <details><summary>Raw samples and query</summary><pre>{sharedQuery}</pre><pre>{pretty(samples)}</pre></details>
  {/if}
  <p>Compare input, filter, access scope and refresh window. Cost is excluded. Plain records and plan objects start in memory. RDF timings include parsing and store creation. Four timed rounds rotate execution order after warm-up. Bytes refer to each serialized representation and include different fields.</p>
  <p class="small">Use the result lineage query below to inspect the extra evidence. The comparison covers a single selection task.</p>
{:else if id === 8}
  {@const labels = [['x + 3','3 + x'],['(a − a) + x','a + (−a + x)'],['WHERE x = x','No filter'],['Projection count','DISTINCT count']][option]}
  {@const results = equivalence(option)}
  {#if option === 1}<p>a = 10¹⁶ using binary64.</p>{/if}
  {@render grid(['x',...labels,'Equal'],results.map(([x,a,b])=>[x,a,b,a===b?'Yes':'No']))}
  <p class="note">{results.some(([,a,b])=>a!==b)?'A differing row refutes equivalence under these semantics.':'All samples agree. A general proof needs a separate argument.'}</p>
{:else if id === 11}
  {@const keys = [[1,2,3],[1,1,3],[1,null,3]][option]}
  {@const test = contract(keys)}
  <p>Input keys · {JSON.stringify(keys)}</p>
  <pre>SELECT a.id FROM t a JOIN t b ON a.id = b.id</pre>
  <p>Join output · {JSON.stringify(test.rows)}</p>
  {@render grid(['Check','Outcome'],[['Distinct keys',test.unique?'Yes':'No'],['All keys present',test.required?'Yes':'No'],['Same multiset as input',test.equal?'Yes':'No']])}
  <p class="note">{test.unique && test.required ? 'The scan preserves this result on these keys.' : 'Retain the join. The scan changes the result.'}</p>
{:else if id === 13}
  {@const result = counterfactual(data,job.id,option)}
  <p>Version 2 · {job.table} · status = {job.status} · grouped by {data.columns[job.key]}</p>
  {@render grid(['Scenario','Input rows','Grouped sums'],[['Baseline',result.read[0],JSON.stringify(result.before)],['Hypothetical',result.read[1],JSON.stringify(result.after)]])}
  <p class="note">{JSON.stringify(result.before) === JSON.stringify(result.after) ? 'The output is unchanged.' : 'The output differs.'} The original table and capture remain intact.</p>
{:else if id === 14}
  {@const search = custom || enumerate(option)}
  <details>
    <summary>Supply a new pipeline</summary>
    <p>Paste one compact pipeline with its tables or use the current case as a starting point. The search varies three expression rules. It leaves joins and exchanges unchanged.</p>
    <button class="btn" onclick={() => { input = pretty({ tables: search.tables, pipelines: [search.p] }); error = ''; }}>Copy case to editor</button>
    <textarea aria-label="New pipeline" bind:value={input} oninput={() => { error = ''; custom = null; }}></textarea>
    <button class="btn primary" onclick={tryInput}>Search this input</button>
    {#if error}<p role="alert">{error} The table below shows the selected example.</p>{/if}
  </details>
  {#if custom}<p class="note">Showing the submitted pipeline.</p>{/if}
  <pre>{JSON.stringify(search.p.expressions)}<br/>emit {JSON.stringify(search.p.emit)}</pre>
  {@render grid(['Enabled rules','Arithmetic','Equal'],search.alternatives.map(a=>[a.rules.join(', ')||'Baseline',a.cost,a.equal?'Yes':'No']))}
  <p class="note">Selected · {search.winner.rules.join(', ') || 'Baseline'} · {search.winner.cost} arithmetic evaluations.</p>
  <details><summary>Input and selected plan</summary><pre>{pretty([search.tables,search.winner.plan])}</pre></details>
  <p>Only equal multisets qualify. Minimise arithmetic, then the number of enabled rules. <a href="#discover">Try an editable input in Discover rewrites.</a></p>
{/if}

<style>
  textarea { width: 100%; min-height: 11rem; margin: 0.6rem 0; font: 0.85rem/1.4 var(--mono); }
</style>
