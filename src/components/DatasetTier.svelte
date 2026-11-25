<script>
  import { Parser } from 'n3';
  import { short, local, disp } from '../lib/ontology.js';
  import { sourceUrl, sourceLink, sourceBase, fetchText, graphFor, applyPatch } from '../lib/sources.js';
  import { createLab, rows, compare } from '../lib/lab.js';
  import { reason } from '../lib/reasoner.js';
  import { enc } from '../lib/ontology.js';
  import CodeView from './CodeView.svelte';
  import Graph from './Graph.svelte';
  import Why from './Why.svelte';
  import TermCard from './TermCard.svelte';
  import Workspace from './Workspace.svelte';
  import Predict from './Predict.svelte';
  import Icon from './Icon.svelte';

  let { ix, tier, lesson = $bindable(0) } = $props();
  let L = $derived(tier.lessons[lesson]);
  let lab = $state.raw(null), res = $state.raw(null), drawn = $state.raw(null), focused = $state(false), status = $state('');
  let files = $state([]), patched = $state({}), inference = $state(false), showGeneric = $state(false), why = $state(null), term = $state(null);
  let work = $state([]), worked = $state(null), scroller;

  // the editor holds the query body; prefixes are shown once and added when the query runs
  const prefixOf = q => (q.match(/^(?:PREFIX[^\n]*\n)+/) || [''])[0];
  const bodyOf = q => q.slice(prefixOf(q).length);
  const prefixNames = q => [...prefixOf(q).matchAll(/PREFIX\s+([a-z]*):/g)].map(m => m[1] || '(default)');
  function starter(e) {
    if (e.starter) return bodyOf(e.starter);
    const head = bodyOf(e.ref).match(/^SELECT\s+(DISTINCT\s+)?(.*?)\s+WHERE/s);
    return `SELECT ${head && !head[2].includes('(') ? (head[1] || '') + head[2] : '*'} WHERE {\n  \n}`;
  }
  const hintTerms = e => [...new Set(bodyOf(e.ref).match(/\b(?:prov|pl|foaf|sioc):[A-Za-z_]+/g) || [])];

  let gen = 0;
  async function build() {
    const my = ++gen;
    status = 'Loading the SPARQL engine and the source files';
    const l = await createLab();
    const out = [], shown = [];
    for (const s of L.sources) {
      // a display source only chooses what the graph draws; it never enters the query store
      if (s.display) {
        const text = await fetchText(sourceUrl(s));
        shown.push(...new Parser({ baseIRI: sourceBase(s) }).parse(text).map(q => ({ s: enc(q.subject), p: q.predicate.value, o: enc(q.object) })));
        continue;
      }
      const f = { label: s.label, path: s.path, href: sourceLink(s), base: sourceBase(s), patch: s.patch, triples: 0, error: '', patched: false, text: '', show: false };
      try {
        let text = await fetchText(sourceUrl(s));
        f.text = text;
        if (patched[s.path] && s.patch) { const t = applyPatch(text, s.patch); if (t) { text = t; f.patched = true; } }
        try {
          const quads = new Parser({ baseIRI: f.base }).parse(text);
          l.add(graphFor(s, text), quads); f.triples = quads.length; f.graph = graphFor(s, text);
        } catch (e) { f.error = e.message; }
      } catch (e) { f.error = 'Could not fetch: ' + e.message; }
      out.push(f);
    }
    if (my !== gen) return;
    files = out; lab = l;
    res = l.infer(ix, inference);
    focused = shown.length > 0;
    drawn = focused ? reason(ix, shown) : res;
    status = `${l.size()} quads in the store${inference ? ', including inferred' : ''}`;
  }
  $effect(() => { L; patched; why = null; term = null; build(); });
  $effect(() => { worked = null; work = L.exercises.map(e => ({ text: starter(e), result: null, grade: null, error: '', showRef: false, hint: false })); });

  function go(i) { lesson = i; scroller?.closest('.pane')?.scrollTo(0, 0); }
  function toggleInference() {
    inference = !inference;
    if (lab) { res = lab.infer(ix, inference); if (!focused) drawn = res; status = `${lab.size()} quads in the store${inference ? ', including inferred' : ''}`; }
  }
  function run(i, check) {
    const e = L.exercises[i], w = work[i];
    w.error = ''; w.grade = null;
    try { w.result = rows(lab.query(prefixOf(e.ref) + w.text)); } catch (err) { w.error = String(err.message || err); w.result = null; return; }
    if (!check) return;
    if (e.needsInference && !inference) { w.grade = { note: 'This exercise needs inference: switch it on and run again.' }; return; }
    w.grade = compare(w.result, rows(lab.query(e.ref)));
  }
  function runWorked() { try { worked = { result: rows(lab.query(L.worked.query)) }; } catch (e) { worked = { error: String(e.message || e) }; } }
  const cell = v => (/^(https?|mailto|file|urn):/.test(v) ? disp(v) : v);
  const termIri = x => 'http://www.w3.org/ns/prov#' + x.slice(5);
</script>

{#snippet table(result)}
  <div class="t-wrap res"><table class="t"><thead><tr>{#each result.cols as c}<th>{c}</th>{/each}</tr></thead>
    <tbody>{#each result.rows as r}<tr>{#each r as v}<td>{cell(v)}</td>{/each}</tr>{/each}</tbody></table></div>
  {#if !result.rows.length}<p class="muted">No rows.</p>{:else}<p class="muted">{result.rows.length} row{result.rows.length > 1 ? 's' : ''}</p>{/if}
{/snippet}

{#snippet navPane()}
  <div class="toc">
    <h2 class="part">{tier.title}</h2>
    {#each tier.lessons as l, i}
      {#if l.partTitle && (i === 0 || tier.lessons[i - 1].part !== l.part)}<h3 class="sub">{l.partTitle}</h3>{/if}
      <button class:cur={i === lesson} aria-current={i === lesson ? 'step' : undefined} onclick={() => go(i)}><span class="n">{i + 1}</span><span>{l.title}</span></button>
    {/each}
  </div>
{/snippet}

{#snippet mainPane()}
  <article class="lesson" bind:this={scroller}>
    <p class="kicker">{tier.short} &middot; Lesson {lesson + 1} of {tier.lessons.length}</p>
    <h2>{L.title}</h2>
    <p class="question">{L.question}</p>
    <div class="prose">{@html L.body}</div>
    {#if L.code}{#each L.code as item (item.label)}<CodeView {item} base="captures/{tier.id}/src" />{/each}{/if}

    {#key lesson}{#if L.predict}<Predict p={L.predict} />{/if}{/key}

    {#if L.worked}
      <h3 class="section-title">Worked example</h3>
      <div class="worked">
        <p>{L.worked.text}</p>
        <pre class="stmt-block">{bodyOf(L.worked.query)}</pre>
        <button class="btn" onclick={runWorked} disabled={!lab}>Run this query</button>
        {#if worked?.error}<p class="err">{worked.error}</p>{/if}
        {#if worked?.result}{@render table(worked.result)}{/if}
      </div>
    {/if}

    <h3 class="section-title">Source files</h3>
    <ul class="files">
      {#each files as f, i}
        <li class:bad={f.error}>
          <a href={f.href} target="_blank" rel="noreferrer">{f.label}</a>
          {#if f.error}<span class="err">Parse error: {f.error}</span>
            {#if f.patch && !f.patched}<p class="fix">{f.patch.why} <button class="btn primary" onclick={() => (patched = { ...patched, [f.path]: true })}>Load with the fix</button></p>{/if}
          {:else}<span class="muted">{f.triples} triples{f.patched ? ', loaded with the fix' : ''}</span>{/if}
          <button class="ghost" onclick={() => (files[i].show = !files[i].show)}>{f.show ? 'Hide' : 'Show'} source</button>
          {#if f.show}<pre class="code">{f.text}</pre>{/if}
        </li>
      {/each}
    </ul>

    <h3 class="section-title">Exercises</h3>
    {#each L.exercises as e, i}
      {#if work[i]}
        <section class="ex">
          <p class="prompt"><span class="n">{i + 1}</span><span>{e.prompt}{#if e.needsInference}<span class="tag">needs inference</span>{/if}</span></p>
          <p class="prefixes">Prefixes ready: {prefixNames(e.ref).join(', ')}</p>
          <textarea bind:value={work[i].text} spellcheck="false" rows={Math.max(4, work[i].text.split('\n').length + 1)} aria-label="SPARQL for exercise {i + 1}" onkeydown={ev => { if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); run(i, true); } }}></textarea>
          <div class="bar">
            <button class="btn" onclick={() => run(i, false)} disabled={!lab}>Run</button>
            <button class="btn primary" onclick={() => run(i, true)} disabled={!lab} title="Ctrl+Enter">Check answer</button>
            <button class="ghost" onclick={() => (work[i].hint = !work[i].hint)}>{work[i].hint ? 'Hide' : 'Show'} hint</button>
            <button class="ghost" onclick={() => (work[i].showRef = !work[i].showRef)}>{work[i].showRef ? 'Hide' : 'Show'} reference answer</button>
          </div>
          {#if work[i].hint}<p class="hint">Terms the reference query uses: {#each hintTerms(e) as x, j}{#if j}{', '}{/if}{#if x.startsWith('prov:') && ix.terms.has(termIri(x))}<button class="lk" onclick={() => (term = termIri(x))}>{x}</button>{:else}<code>{x}</code>{/if}{/each}</p>{/if}
          {#if work[i].showRef}<pre class="code">{bodyOf(e.ref)}</pre>{/if}
          {#if work[i].error}<p class="err">{work[i].error}</p>{/if}
          {#if work[i].grade}
            {#if work[i].grade.note}<p class="warn">{work[i].grade.note}</p>
            {:else if work[i].grade.ok}<p class="ok">Correct: same rows as the reference answer.</p>
            {:else}<div class="wrong"><p>Not yet.{work[i].grade.colsOk ? '' : ' The number of columns differs from the reference.'}</p>
              {#if work[i].grade.missing.length}<p>Missing {work[i].grade.missing.length} row(s), e.g. <code>{work[i].grade.missing[0].map(cell).join(' | ')}</code></p>{/if}
              {#if work[i].grade.extra.length}<p>{work[i].grade.extra.length} extra row(s), e.g. <code>{work[i].grade.extra[0].map(cell).join(' | ')}</code></p>{/if}</div>{/if}
          {/if}
          {#if work[i].result}{@render table(work[i].result)}{/if}
        </section>
      {/if}
    {/each}

    <p class="takeaway"><b>What you can do now</b>{L.takeaway}</p>
    <nav class="pager" aria-label="Lesson navigation">
      <button class="btn" onclick={() => go(Math.max(0, lesson - 1))} disabled={lesson === 0}>Previous</button>
      <button class="btn primary" onclick={() => go(Math.min(tier.lessons.length - 1, lesson + 1))} disabled={lesson === tier.lessons.length - 1}>Next lesson</button>
    </nav>
  </article>
{/snippet}

{#snippet labPane()}
  <div class="side">
    <div class="opts">
      <label><input type="checkbox" checked={inference} onchange={toggleInference}> Apply PROV-O axioms</label>
      <label><input type="checkbox" bind:checked={showGeneric}> wasInfluencedBy family</label>
      <span class="muted">{status}</span>
    </div>
    {#if res}
      {#if focused}<p class="focus">The graph shows the part this lesson is about. Queries run on the full files.</p>{/if}
      <Graph {ix} res={drawn} showInferred={inference} {showGeneric} provOnly name="prov-{tier.id}-{lesson + 1}" onPick={k => (why = k)}>
        {#if (inference && res.clashes.length) || why}
          <div class="under">
            {#if inference && res.clashes.length}<div class="clash">{#each res.clashes as c}<p><b>Clash:</b> {local(c.node)} is both {short(c.a)} and {short(c.b)}, which the ontology declares disjoint.</p>{#each c.because as b}<Why {res} k={b} open={x => (term = x)} />{/each}{/each}</div>{/if}
            {#if why}<div class="whybox"><h3>Why is this here?</h3><Why res={drawn} k={why} open={x => (term = x)} /><button class="ghost" onclick={() => (why = null)}>Close</button></div>{/if}
          </div>
        {/if}
      </Graph>
    {:else}<p class="muted pad">{status}</p>{/if}
  </div>
{/snippet}

<Workspace nav={navPane} main={mainPane} lab={labPane} labName="Graph" />
{#if term}
  <button class="scrim" aria-label="Close term" onclick={() => (term = null)}></button>
  <aside class="drawer" aria-label="Term details"><button class="x" onclick={() => (term = null)} aria-label="Close"><Icon name="close" /></button><TermCard {ix} iri={term} open={x => (term = x)} /></aside>
{/if}

<style>
  .toc { padding: 0.7rem 0.55rem 2rem; display: flex; flex-direction: column; gap: 1px; }
  .part { font-size: 0.7rem; font-weight: 650; letter-spacing: 0.06em; text-transform: uppercase; color: var(--faint); margin: 0.2rem 0.5rem 0.3rem; line-height: 1.35; }
  .sub { font-size: 0.68rem; font-weight: 650; letter-spacing: 0.05em; text-transform: uppercase; color: var(--accent); margin: 0.8rem 0.5rem 0.2rem; }
  .focus { flex: none; margin: 0; padding: 0.25rem 0.6rem; font-size: 0.75rem; color: var(--soft); background: var(--paper); border-bottom: 1px solid var(--line); }
  .toc button { all: unset; cursor: pointer; display: flex; gap: 0.5rem; padding: 0.34rem 0.5rem; border-radius: 4px; font-size: 0.89rem; line-height: 1.32; color: var(--body); }
  .toc button:hover { background: var(--sunken); }
  .toc button.cur { background: var(--ink); color: #fff; }
  .toc button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .toc .n { flex: none; min-width: 1.25em; text-align: right; font-variant-numeric: tabular-nums; opacity: 0.6; }
  .worked { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 0.8rem 0.9rem; }
  .worked > p { margin: 0 0 0.6rem; font-family: var(--serif); font-size: 1.05rem; }
  .worked .stmt-block { white-space: pre-wrap; margin-bottom: 0.6rem; }
  .files { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.3rem; }
  .files li { background: var(--surface); border: 1px solid var(--line); border-left: 3px solid var(--ok); border-radius: 4px; padding: 0.35rem 0.7rem; display: flex; flex-wrap: wrap; gap: 0.2rem 0.7rem; align-items: center; font-size: 0.9rem; }
  .files li.bad { border-left-color: var(--bad); }
  .files .ghost { margin-left: auto; }
  .fix { flex-basis: 100%; margin: 0.25rem 0; }
  .code { flex-basis: 100%; min-width: 0; font-family: var(--mono); font-size: 0.76rem; background: var(--sunken); padding: 0.6rem; max-height: 22rem; overflow: auto; margin: 0.3rem 0 0; white-space: pre; border-radius: 4px; }
  .ex { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 0.8rem 0.9rem; margin-bottom: 0.7rem; }
  .prompt { margin: 0 0 0.3rem; display: flex; gap: 0.55rem; font-family: var(--serif); font-size: 1.08rem; line-height: 1.4; color: var(--ink); }
  .prompt .n { color: var(--accent); font-weight: 650; }
  .prefixes { margin: 0 0 0.3rem; font-size: 0.74rem; color: var(--faint); }
  .tag { font-family: var(--sans); font-size: 0.72rem; color: var(--inf); background: var(--inf-soft); border-radius: 999px; padding: 0.05rem 0.5rem; margin-left: 0.5rem; white-space: nowrap; }
  textarea { width: 100%; font-family: var(--mono); font-size: 0.84rem; line-height: 1.55; border: 1px solid var(--line-strong); border-radius: 4px; background: #FDFCFA; padding: 0.5rem 0.6rem; resize: vertical; }
  .bar { display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap; margin: 0.45rem 0; }
  .hint { margin: 0.3rem 0; padding: 0.4rem 0.6rem; background: var(--warn-soft); border-radius: 4px; font-size: 0.86rem; color: var(--warn); }
  .ok { color: var(--ok); font-weight: 650; margin: 0.3rem 0; }
  .warn { color: var(--warn); margin: 0.3rem 0; }
  .wrong p { margin: 0.1rem 0; color: var(--bad); font-size: 0.9rem; }
  .err { color: var(--bad); font-size: 0.84rem; margin: 0.3rem 0; overflow-wrap: anywhere; }
  .res { margin-top: 0.4rem; max-height: 20rem; overflow: auto; }
  .res :global(td) { font-family: var(--mono); font-size: 0.77rem; }
  .side { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  .opts { flex: none; display: flex; flex-wrap: wrap; align-items: center; gap: 0.15rem 0.9rem; padding: 0.35rem 0.6rem; font-size: 0.82rem; background: var(--surface); border-bottom: 1px solid var(--line); }
  .opts .muted { margin-left: auto; font-size: 0.74rem; }
  .pad { padding: 1rem; }
  .under { flex: 0 1 auto; max-height: 38%; overflow: auto; display: grid; gap: 0.4rem; padding: 0.4rem 0.55rem; border-top: 2px solid var(--ink); background: var(--paper); }
  .scrim { position: fixed; inset: 0; z-index: 110; border: 0; background: rgb(20 25 35 / 0.32); }
  .drawer { position: fixed; z-index: 111; inset: 0 0 0 auto; width: min(34rem, 100vw); overflow: auto; background: var(--surface); box-shadow: -10px 0 30px rgb(20 25 35 / 0.22); padding: 0.8rem; }
  .x { float: right; display: grid; place-items: center; width: 2.1rem; height: 2.1rem; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); cursor: pointer; position: relative; z-index: 1; }
</style>
