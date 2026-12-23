<script>
  import { pairs, select, turtle } from '../lib/course/workload.js';
  import { criteria, gradePortfolio, reasons } from '../lib/course/practice.js';
  let { view = $bindable([]), data } = $props();
  let answers = $state(Array(10).fill('')), checks = $state([]), blocks = $state([]);
  let field = $state(1), result = $state.raw(null), inspected = $state(0);
  const seed = Math.floor(Math.random()*100000);
  const pretty = x => JSON.stringify(x,null,2);
  let visible = $derived(pairs(data));
  let eligible = $derived(answers.every(Boolean));
  function submit() {
    result = gradePortfolio(data, [...answers], [...checks], seed, field, [...blocks]);
  }
  function save() {
    const report = { ...result, input: data, provenance: turtle(data,2),
      methods: criteria, plans: select(data,2), assumptions: { scan: 1, write: 1, read: 0.25 } };
    const el = document.createElement('a');
    el.href = URL.createObjectURL(new Blob([pretty(report)], {type:'application/json'}));
    el.download = 'provlab-workload.json';
    el.click();
    setTimeout(() => URL.revokeObjectURL(el.href), 1500);
  }
  $effect(() => {
    const pair = visible[inspected];
    view = pair.jobs.flatMap((job,i) => [[job,'reads',pair.table],[job,'filter','status = ' + pair.status[i]],
      [job,'scope',pair.scopes[i]],[job,'window',pair.windows[i]]]);
  });
</script>
<form onsubmit={e => { e.preventDefault(); submit(); }} onchange={() => result = null}>
  <h3>1. Classify each pair in version 2</h3>
  <p>Two jobs read 24 rows from one immutable table. Both filters, access scopes and refresh windows must match. Share only if 24 + 1.5 × retained rows is strictly below 48 cost units. The first filter produces the proposed intermediate.</p>
  {#each visible as p,i}
    <div class="pair">
      <b>{p.table}</b> · {p.kept} rows after the first filter
      <div class="scroll">
        <table><thead><tr><th>Job</th><th>Status</th><th>Access</th><th>Window</th></tr></thead>
          <tbody>{#each p.jobs as job,j}
            <tr><td>{job}</td><td>{p.status[j]}</td><td>{p.scopes[j]}</td><td>{p.windows[j]}</td></tr>
          {/each}</tbody>
        </table>
      </div>
      <label>Decision
        <select required aria-label={'Decision for '+p.table} bind:value={answers[i]}
          onfocus={() => inspected = i} onchange={() => inspected = i}>
          <option value="">Choose</option>{#each reasons as r}<option>{r}</option>{/each}
        </select>
      </label>
    </div>
  {/each}
  <details><summary>Inspect the two plans, source, observed times and outputs for a table</summary>
    <label>Table <select bind:value={inspected}>{#each visible as p,i}<option value={i}>{p.table}</option>{/each}</select></label>
    <pre>{pretty({ runs: data.recordings.filter(r => visible[inspected].jobs.includes(r.job)), plans: select(data,2).filter(j => j.table === visible[inspected].table) })}</pre>
  </details>
  <h3>2. Apply a policy to ten unseen pairs</h3>
  <p>Choose every requirement your policy enforces. The evaluator changes the input values, selectivity, scope, window and filter assignments. The held-out examples are separate from the recorded runs.</p>
  <div class="controls">
    {#each criteria as text,i}<label><input type="checkbox" bind:group={checks} value={i} />{text}</label>{/each}
  </div>
  <h3>3. Select the blocks to recompute</h3>
  <p>The first row of orders_0 changes. p00 groups by customer and p01 by region. Both sum amount and filter on status. Block 0 holds rows 0–11 and block 1 holds rows 12–23. Select the smallest set of blocks identified by the column read sets. Leave all boxes clear if nothing depends on the field.</p>
  <div class="controls">
    <label>Edited field <select bind:value={field}>{#each data.columns as name,i}<option value={i}>{name}</option>{/each}</select></label>
    {#each ['p00/0','p00/1','p01/0','p01/1'] as block}
      <label><input type="checkbox" bind:group={blocks} value={block} />{block}</label>
    {/each}
  </div>
  <button class="btn primary" type="submit" disabled={!eligible}>Grade workload</button>
  {#if !eligible}<span class="small"> Choose a decision for every table.</span>{/if}
</form>
{#if result}
  <div class="note" role="status">
    <b>{result.score} / 21</b> · {result.decisions.filter(p=>p.right).length}/10 visible decisions · {result.unseen.filter(p=>p.right).length}/10 held-out decisions · {Number(result.exact)}/1 refresh plan
    <p>{result.unsafe} unsafe selections · {result.differences} output mismatches · {result.missed} missed savings.</p>
    <p>Estimated saving for the proposed choices · {result.modelSaving} units. {result.unsafe ? 'Reject the proposal because at least one choice is unsafe.' : 'Review the cost and rejected alternatives before proceeding.'}</p>
    <p>Required refresh · {result.strategies[2].rerun.join(', ') || 'None'}. Changed sharing decisions between versions · {result.changed.join(', ') || 'None'}.</p>
  </div>
  <div class="scroll">
    <table><thead><tr><th>Case</th><th>Your answer</th><th>Expected</th><th>Shared cost</th><th>Outputs match</th></tr></thead>
      <tbody>{#each [...result.decisions,...result.unseen] as d,i}
        <tr class:incorrect={!d.right}><td>{i < 10 ? 'Visible' : 'Held out'} · {d.table}</td><td>{d.answer ?? (d.recommended ? 'Share' : 'Keep separate')}</td><td>{d.reason}</td><td>{d.after}</td><td>{d.equal ? 'Yes' : 'No'}</td></tr>
      {/each}</tbody>
    </table>
  </div>
  <button class="btn" onclick={save}>Download assessment and evidence</button>
  <p class="small">The report includes input rows, source text, plans, recorded times, version 2 provenance, counterexamples, policy decisions, recomputation counts and the seed for the held-out batch. This is a local learning assessment. The generator and marking rules are public.</p>
{/if}
<style>
  h3 { margin-bottom: 0; }
  .incorrect { background: var(--bad-soft); }
  .pair { margin: 1rem 0; padding-top: 0.7rem; border-top: 1px solid var(--line); }
</style>
