<script>
  import Study from './Study.svelte';
  import GraphQuery from './GraphQuery.svelte';
  import LoopExercise from './LoopExercise.svelte';
  import { engine } from '../lib/lab.js';
  import { example, newCase, parse } from '../lib/discovery/plan.js';
  import { queries, facts } from '../lib/discovery/graph.js';
  import { experiment, median } from '../lib/discovery/experiment.js';
  import { loop, loopExample } from '../lib/discovery/loop.js';
  import { exercise, names, scene, prediction } from '../lib/discovery/lesson.js';
  import lessons from '../lib/discovery/lessons.json';

  let { route, ix } = $props();
  let step = $derived(Math.min(lessons.length, Math.max(1, Number(route.split('/')[1] || 1))) - 1);
  let key = $derived(lessons[step].key), task = $derived(exercise(key));
  const go = i => location.hash = i ? '#discover/' + (i+1) : '#discover';
  const ms = values => median(values) === 0 ? 'Below resolution' : median(values).toPrecision(3);
  const methods = { arrays: 'Direct JavaScript', rdf: 'RDF', prov: 'RDF with PROV' };
  const units = { scans: 'Table copies', comparisons: 'Join comparisons', routedRows: 'Rows routed', arithmetic: 'Arithmetic operations' };
  const pretty = value => JSON.stringify(value, null, 2);
  function compact(doc) {
    return pretty(doc).replace(/\[\s+((?:"[a-z+*]+"|-?\d+)(?:,\s+(?:"[a-z+*]+"|-?\d+))*)\s+\]/g,
      (_, inner) => '[' + inner.replace(/,\s+/g, ', ') + ']');
  }
  function read(fn) {
    try { return { value: fn() }; } catch (e) { return { error: e.message }; }
  }
  let text = $state(compact(example)), enabled = $state(Object.keys(queries)), drafts = $state({});
  let result = $state.raw(null), previous = $state.raw(null), error = $state(''), busy = $state(false);
  let selected = $state(0), guess = $state(''), submitted = $state(false);
  let input = $derived(read(() => parse(text)));
  let doc = $derived(input.value), index = $derived(doc?.pipelines[selected] ? selected : 0);
  let program = $state({ source: loopExample, base: 12, tax: 2, rows: '[1,2,3]' });
  let code = $derived(read(() => loop(program.source, JSON.parse(program.rows), program.base, program.tax)));
  let isLoop = $derived(key === 'invariant' || key === 'motion');
  let graph = $derived(scene(key, doc, index, result, code.value));
  let review = $derived(['evidence','transfer','change'].includes(key));
  let needRun = $derived(review || (!isLoop && !task && !['input','challenge'].includes(key)));
  const done = $state({});
  function edited() { result = null; error = ''; submitted = false; }
  function load(which) {
    const next = which === 'new' ? newCase() : structuredClone(example);
    if (which === 'duplicate') next.tables.sales.push([1,9]);
    if (which === 'none') next.pipelines = [next.pipelines[1]];
    text = compact(next); selected = 0; guess = '';
    enabled = Object.keys(queries); edited();
  }
  function convert(long) {
    const { plans, pipelines, tables } = doc;
    error = '';
    text = long ? pretty({ tables, plans }) : compact({ tables, pipelines });
  }
  function projection() {
    const { tables, pipelines } = structuredClone(doc);
    const p = pipelines[index];
    p.emit[0] = p.emit[0] === 0 ? 1 : 0;
    text = compact({ tables, pipelines }); guess = ''; edited();
  }
  async function run() {
    busy = true;
    edited();
    try {
      const r = await experiment(await engine(), text, previous, [...enabled]);
      result = { ...r, previousEvidence: previous?.evidence ?? null };
      previous = { evidence: r.evidence, records: r.records };
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }
  async function submit() {
    await run();
    submitted = !!result;
  }
  function download(name, value) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([pretty(value)], { type: 'application/json' }));
    a.download = name + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
</script>

{#snippet controls()}
  {#if doc && !isLoop && doc.pipelines.length > 1}
    <label>Pipeline <select value={index} onchange={e => selected = +e.currentTarget.value}>
      {#each doc.pipelines as p,i}<option value={i}>p{i}</option>{/each}
    </select></label>
  {/if}
{/snippet}

{#snippet presets()}
  <div class="controls">
    <button class="btn" disabled={busy} onclick={() => load('example')}>Example</button>
    <button class="btn" disabled={busy} onclick={() => load('new')}>New case</button>
    <button class="btn" disabled={busy} onclick={() => load('duplicate')}>Duplicate key</button>
    <button class="btn" disabled={busy} onclick={() => load('none')}>No change</button>
  </div>
{/snippet}

{#snippet editor()}
  <div class="controls">
    <button class="btn" disabled={!doc || busy} onclick={() => convert(false)}>Compact JSON</button>
    <button class="btn" disabled={!doc || busy} onclick={() => convert(true)}>Substrait JSON</button>
  </div>
  <textarea aria-label="Plans and tables" rows="16" spellcheck="false" disabled={busy} bind:value={text} oninput={edited}></textarea>
  <details><summary>Input format and limits</summary>
    <p>Supply one to four pipelines. Each named table contains up to 64 pairs of required signed 32-bit integers [id, x]. The importer accepts the exact <a href="https://github.com/substrait-io/substrait/tree/v0.58.0/proto/substrait">Substrait 0.58</a> JSON form produced by this editor.</p>
    <p>Join is an inner self-join on id keeping left fields. Each of up to two partition counts from 1 to 32 adds a scatter on id. The simulator uses nonnegative modulo.</p>
    <p>Supply up to 16 expressions, each an integer or an array like ["+", "x", 2]. Use + or * with two fields or integers. Emit selects 1–18 slots starting at zero. Repetitions are allowed. Overflow stops execution.</p>
  </details>
{/snippet}

{#snippet switches()}
  <p>All six queries run. Only enabled rules can change the candidate.</p>
  <div class="controls">
    {#each Object.entries(names) as [rule,label]}
      <label><input type="checkbox" value={rule} disabled={busy} bind:group={enabled} onchange={edited} />{label}</label>
    {/each}
  </div>
{/snippet}

{#snippet plans(r)}
  {#each r.pipelines as p,i}
    <p>p{i} · Before</p><pre>{compact(p)}</pre>
    <p>p{i} · After</p><pre>{compact(r.after[i])}</pre>
  {/each}
  <p>Batch cache · {r.candidate.shared.join(', ') || 'None'}</p>
{/snippet}

{#snippet decisions(r)}
  <div class="scroll"><table><thead><tr><th>Plan</th><th>Rule</th><th>Slot</th><th>Action</th></tr></thead>
    <tbody>{#each r.candidate.decisions as d}
      <tr><td>p{d.i}</td><td>{names[d.rule]}</td><td>{d.slot || '—'}</td><td>{d.status}</td></tr>
    {:else}<tr><td colspan="4">No rules matched.</td></tr>{/each}</tbody>
  </table></div>
{/snippet}

{#snippet history(r)}
  {#each r.transfer as item}
    <p class="note">p{item.i} · Prior join removal from {item.prior.split('#').pop()} on the same snapshot. The plan changed. The new output test ran independently.</p>
  {:else}<p>No previous successful join removal qualifies for a different plan on these rows.</p>{/each}
  {#each r.history as item}
    <p>{item.report.split('#').pop()} · {item.scope} · {item.sameRows ? 'Snapshot still present' : 'Snapshot changed'} · {item.samePolicy ? 'Same policy' : 'Policy changed'}</p>
  {:else}<p>No preceding run in this session. Run the example first.</p>{/each}
  {#each r.checks as check,i}
    <p>p{i} · {check.unique ? 'Unique id' : 'Duplicate id'} · {check.reusedFrom ? 'Reused from ' + check.reusedFrom.split('#').pop() : 'Checked on these rows'}</p>
  {/each}
  <p class="small">The table name and contents identify a snapshot. A positive or negative key check can be reused. Every run repeats output tests and the policy decision. The previous run is retained until you leave this tutorial or clear history.</p>
  {#if r.previousEvidence}<details><summary>Previous evidence</summary><pre>{r.previousEvidence}</pre></details>{/if}
{/snippet}

{#snippet report(r)}
  <div class="report">
    <h3 class="section-title" role="status">{r.outcome}</h3>
    {#each r.blocked as b}
      <p class="note">p{b.i} · Removing the join would change {b.before} rows to {b.after}. First differing sorted entries · {JSON.stringify(b.difference)}. The candidate retains the join.</p>
    {/each}
    {#if key === 'build' || key === 'challenge' || key === 'failure'}
      {@render decisions(r)}
      {#if key === 'build'}{@render plans(r)}{/if}
    {:else if key === 'work' || key === 'timing'}
      <table><thead><tr><th>Per batch</th><th>Original</th><th>Candidate</th></tr></thead>
        <tbody>{#each Object.entries(units) as [k,label]}
          <tr><td>{label}</td><td>{r.execution.result.original.work[k]}</td><td>{r.execution.result.rewritten.work[k]}</td></tr>
        {/each}
        <tr><td>Median ms</td><td>{ms(r.execution.samples.original)}</td><td>{ms(r.execution.samples.rewritten)}</td></tr></tbody>
      </table>
      <p>Eight groups of {r.execution.repetitions} batches per version after warm-up. Times are milliseconds per batch.</p>
      <pre>{pretty(r.execution.samples)}</pre>
    {:else if key === 'control'}
      <table><thead><tr><th>Method</th><th>Triples</th><th>Matches</th><th>Median ms</th></tr></thead>
        <tbody>{#each Object.entries(methods) as [k,label]}
          <tr><td>{label}</td><td>{r.search.result[k].triples}</td><td>{r.search.result[k].hits.length}</td><td>{ms(r.search.samples[k])}</td></tr>
        {/each}</tbody>
      </table>
      <p>Six timed searches per method after warm-up with rotating order. RDF includes loading Turtle and querying a fresh store. Parsing plans, generating Turtle and starting the engine are excluded.</p>
      <p class="note">All three methods agreed on every match. The plain run reproduced the candidate, comparisons and work counts.</p>
      <details><summary>Raw discovery samples and plain control</summary><pre>{pretty(r.search)}</pre><pre>{pretty(r.control)}</pre></details>
    {:else if ['transfer','change'].includes(key)}
      {@render history(r)}
      <p>Prior reports outside the current baseline, snapshot or policy scope · {r.reconsider.map(id => id.split('#').pop()).join(', ') || 'None'}.</p>
      {#if r.previousEvidence}
        <h3 class="section-title">Query the preceding run and current input</h3>
        <GraphQuery {task} graph={r.context} bind:draft={drafts[key]} />
      {/if}
    {:else if key === 'evidence'}
      <GraphQuery {task} graph={r.evidence} bind:draft={drafts[key]} />
    {/if}
    {#each r.comparison as row,i}
      <p>p{i} · {row.before} original rows · {row.after} candidate rows · {row.equal ? 'Equal' : 'First difference ' + JSON.stringify(row.difference)}</p>
    {/each}
    {#if !['build','challenge','failure'].includes(key)}<details><summary>Rule matches and actions</summary>{@render decisions(r)}</details>{/if}
    {#if key !== 'build'}<details><summary>Compare plans</summary>{@render plans(r)}</details>{/if}
    <details open={key === 'verify'}><summary>Inspect all output rows</summary><pre>{pretty(r.execution.result)}</pre></details>
    <details><summary>Static facts and extraction</summary><pre>{r.graph}</pre></details>
    <details><summary>Recorded evidence</summary><pre>{r.evidence}</pre></details>
    <div class="controls">
      <button class="btn" onclick={() => download('experiment', r)}>Save experiment</button>
      <button class="btn" onclick={() => download('inputs', { tables:r.tables, plans:r.plans })}>Save replay input</button>
      {#each r.candidate.plans as plan,i}
        <button class="btn" onclick={() => download('candidate-' + i, plan)}>Save p{i} plan</button>
      {/each}
    </div>
    {#if key === 'challenge'}
      <p>From the repository root, use the saved file path in each command.</p>
      <pre>node capture/replay.mjs experiment.json<br/>node capture/replay.mjs experiment.json --without-graph</pre>
    {/if}
  </div>
{/snippet}

<Study {ix} title="Discover rewrites" {lessons} {step} {go} {controls} {graph}
  name="prov-discovery-{step+1}" next="#course/1/1" nextLabel="Plans and executions"
  done={i => done[i]} onanswer={i => { if (i === lessons[step].answer) done[step] = true; }}
  focus={isLoop ? 'Loop dependencies · The arrows follow the edited code.' :
    key === 'scan' ? 'All pipelines · Each arrow identifies the named table.' :
    'p' + index + ' · ' + (result && needRun ? 'Summary of this comparison.' : 'Plan summary. Queries search all pipelines.')}>
  {#if isLoop}
    <LoopExercise state={program} result={code.value} error={code.error} motion={key === 'motion'} />
    {#if task && code.value}
      <h3 class="section-title">Query the loop</h3>
      <GraphQuery {task} tests={task.tests} graph={code.value.graph} bind:draft={drafts[key]} />
    {/if}
  {:else}
    {#key key}
      <h3 class="section-title">{key === 'challenge' ? 'Independent exercise' : 'Current input'}</h3>
      {#if doc}
        <p class="small">{doc.pipelines.length} pipelines · p{index} reads {doc.pipelines[index].table} · {doc.tables[doc.pipelines[index].table].length} rows</p>
      {:else}<p role="alert">{input.error}</p>{/if}
      {#if key === 'input'}
        {@render presets()}{@render editor()}
        <p class="small">The editor, query drafts and history stay in this tab while moving between lessons. Leaving Discover rewrites clears them.</p>
      {:else}
        {#if ['challenge','failure','change','transfer'].includes(key)}{@render presets()}{/if}
        <details open={!doc}><summary>Edit plans and tables</summary>
          {#if !['challenge','failure','change','transfer'].includes(key)}{@render presets()}{/if}
          {@render editor()}
        </details>
      {/if}
      {#if doc && task && !review}
        <pre>{compact(doc.pipelines[index])}</pre>
        <h3 class="section-title">Query the plan</h3>
        <p>The diagram summarises the selected plan. Open “Inspect the query graph” for the exact predicates. The editor checks this batch and three test batches. The comparison runs the six built-in queries.</p>
        <GraphQuery {task} tests={task.tests} graph={facts(doc.pipelines)} bind:draft={drafts[key]} />
      {/if}
      {#if key === 'challenge'}
        {#if doc}<pre>{compact({tables:doc.tables,pipelines:doc.pipelines})}</pre>{/if}
        <details><summary>Selected rules · {enabled.length} of 6</summary>{@render switches()}</details>
        <p>Write one match per line, for example <code>p0 unused 3 apply</code>. Use unused, duplicate, constant, scan, join or exchange. Use a dash for rules without slots. Mark each apply, block or skip. Leave the editor empty for no matches.</p>
        <textarea aria-label="Predicted matches" rows="6" bind:value={guess} disabled={busy} oninput={() => submitted = false}></textarea>
        <div class="controls"><button class="btn primary" disabled={!doc || busy} onclick={submit}>Check predictions</button></div>
        {#if submitted && result}
          {@const actual = prediction(result)}
          {@const expected = guess.trim().split(/\n/).map(s => s.trim().replace(/\s+/g,' ')).filter(Boolean).sort()}
          <p class="note" role="status">{JSON.stringify(actual) === JSON.stringify(expected) ? 'All matches and actions agree.' : 'Compare your prediction with the computed matches below.'}</p>
          <pre>{actual.join('\n') || 'No matches'}</pre>
          {@render report(result)}
        {/if}
      {:else if needRun}
        {#if key === 'build'}{@render switches()}{:else}
          <details><summary>Selected rules · {enabled.length} of 6</summary>{@render switches()}</details>
        {/if}
        <div class="controls">
          {#if key === 'transfer' || key === 'change'}
            <button class="btn" disabled={busy || !doc} onclick={projection}>Change projection</button>
          {/if}
          <button class="btn primary" disabled={busy || !doc} onclick={run}>{busy ? 'Checking…' : 'Discover and compare'}</button>
          {#if previous}<button class="ghost" disabled={busy} onclick={() => { previous = null; edited(); }}>Clear history</button>{/if}
        </div>
        {#if result}{@render report(result)}{:else}<p class="small">Run the comparison to inspect the results for this input.</p>{/if}
      {/if}
      {#if error}<p role="alert">{error}</p>{/if}
    {/key}
  {/if}
</Study>
