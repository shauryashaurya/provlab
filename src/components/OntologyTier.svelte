<script>
  import { short, expand, isLit, TYPE, NS } from '../lib/ontology.js';
  import { reason, RULES, key } from '../lib/reasoner.js';
  import TermCard from './TermCard.svelte';
  import TermRow from './TermRow.svelte';
  import Why from './Why.svelte';
  import Graph from './Graph.svelte';
  import StartDiagram from './StartDiagram.svelte';
  import Workspace from './Workspace.svelte';
  import Predict from './Predict.svelte';
  import Atlas from './Atlas.svelte';
  import Icon from './Icon.svelte';

  let { ix, tier, lesson = $bindable(0) } = $props();
  let LESSONS = $derived(tier.lessons);
  let term = $state(null), work = $state({}), inverse = $state(false), showInferred = $state(true), showGeneric = $state(false), why = $state(null);
  let fs = $state(''), fp = $state(NS.prov + 'used'), fo = $state(''), bn = $state(0), dock = $state('statements');
  let scroller;

  let L = $derived(LESSONS[lesson]);
  let asserted = $derived(work[lesson] ?? L.seed);
  const setA = v => { work[lesson] = v; };
  let res = $derived(reason(ix, asserted, { inverse }));
  let goalState = $derived(L.goals.map(g => g.check({ ix, asserted, res })));
  let terms = $derived([...ix.terms.values()]);
  let preds = $derived(terms.filter(t => t.kind === 'ObjectProperty' || t.kind === 'DatatypeProperty'));
  let classes = $derived(terms.filter(t => t.kind === 'Class'));
  let cats = $derived([...new Set(['starting-point', 'expanded', 'qualified', ...preds.map(t => t.category || 'other')])]);
  let pTerm = $derived(ix.terms.get(fp));
  let nodes = $derived([...new Set([...res.facts.values()].flatMap(f => [f.s, f.p === TYPE || isLit(f.o) ? null : f.o]).filter(Boolean))]);
  let inferred = $derived([...res.facts.values()].filter(f => f.rule !== 'asserted' && (showGeneric || !/#(wasInfluencedBy|qualifiedInfluence|influencer|influenced)$/.test(f.p))));
  let done = $derived(goalState.filter(Boolean).length);

  const open = iri => { term = iri; };
  function go(i) { lesson = i; term = null; why = null; inverse = false; if (scroller) scroller.closest('.pane')?.scrollTo(0, 0); }

  function addStmt() {
    if (!fs.trim() || !fo.trim()) return;
    const o = pTerm && pTerm.kind === 'DatatypeProperty' ? JSON.stringify({ v: fo.trim(), dt: pTerm.range.iris[0] || NS.xsd + 'string', lang: '' }) : expand(fo);
    const s = { s: expand(fs), p: fp, o };
    if (!asserted.some(a => a.s === s.s && a.p === s.p && a.o === s.o)) setA([...asserted, s]);
    fo = '';
  }
  const remove = i => { setA(asserted.filter((_, j) => j !== i)); why = null; };
  const qualifiable = a => !isLit(a.o) && ix.chains.find(c => c.prop === a.p);
  function qualify(i) {
    const a = asserted[i], c = qualifiable(a), b = '_:q' + (++bn);
    setA([...asserted.filter((_, j) => j !== i), { s: a.s, p: c.first, o: b }, ...(c.cls ? [{ s: b, p: TYPE, o: c.cls }] : []), { s: b, p: c.second, o: a.o }]);
  }
  function solve(g) {
    if (g.inverse) inverse = true;
    const base = g.replace ? [] : asserted;
    setA([...base, ...g.solution.filter(x => !base.some(a => a.s === x.s && a.p === x.p && a.o === x.o))]);
  }
  function setPred(p) { fp = p; const t = ix.terms.get(p); if (t?.kind === 'DatatypeProperty' && !fo) fo = new Date().toISOString().slice(0, 19) + 'Z'; }
  const byCat = c => terms.filter(t => t.category === c);
  const tree = root => ({ iri: root, kids: ix.terms.get(root).subs.filter(x => ix.terms.has(x)).map(tree) });
  const label = x => short(x).replace('ex:', ':');
  const stated = a => (L.seed.some(x => x.s === a.s && x.p === a.p && x.o === a.o) ? 'seed' : 'new');
</script>

{#snippet lk(x)}{#if ix.terms.has(x)}<button class="lk" onclick={() => open(x)}>{short(x)}</button>{:else}<code>{short(x)}</code>{/if}{/snippet}
{#snippet treeView(n)}<li>{@render lk(n.iri)}{#if n.kids.length}<ul>{#each n.kids as k}{@render treeView(k)}{/each}</ul>{/if}</li>{/snippet}
{#snippet dr(d)}{#each d.iris as x, i}{#if i}{' and '}{/if}{@render lk(x)}{/each}{#each d.unions as u}{#if d.iris.length}{' and '}{/if}one of ({#each u as x, j}{#if j}{' | '}{/if}{@render lk(x)}{/each}){/each}{/snippet}

{#snippet navPane()}
  <div class="toc">
    {#each LESSONS as l, i}
      {#if i === 0 || LESSONS[i - 1].part !== l.part}<h2 class="part">{l.partTitle}</h2>{/if}
      <button class:cur={i === lesson} aria-current={i === lesson ? 'step' : undefined} onclick={() => go(i)}><span class="n">{i + 1}</span><span>{l.title}</span></button>
    {/each}
  </div>
{/snippet}

{#snippet mainPane()}
  <article class="lesson" class:wide={L.panel === 'atlas'} bind:this={scroller}>
    <p class="kicker">{L.partTitle} &middot; Lesson {lesson + 1} of {LESSONS.length}</p>
    <h2>{L.title}</h2>
    <p class="question">{L.question}</p>
    <div class="prose">{@html L.body}</div>

    {#if L.panel === 'starting'}<div class="fig"><StartDiagram {ix} {open} /></div>
    {:else if L.panel === 'atlas'}<Atlas {ix} {open} />
    {:else if L.panel === 'inference'}
      <h3 class="section-title">What each core property concludes</h3>
      <div class="t-wrap"><table class="t"><thead><tr><th>if you write</th><th>the subject is</th><th>the object is</th></tr></thead>
        <tbody>{#each byCat('starting-point').filter(t => t.kind !== 'Class') as t}<tr><td>{@render lk(t.iri)}</td><td>{@render dr(t.domain)}</td><td>{#if t.kind === 'DatatypeProperty'}a value: {/if}{@render dr(t.range)}</td></tr>{/each}</tbody></table></div>
    {:else if L.panel === 'disjoint'}
      <h3 class="section-title">Every disjointness axiom in prov.ttl</h3>
      <div class="t-wrap"><table class="t"><tbody>{#each ix.disjointPairs as [a, b]}<tr><td>{@render lk(a)}</td><td>cannot also be</td><td>{@render lk(b)}</td></tr>{/each}</tbody></table></div>
    {:else if L.panel === 'hierarchy'}
      <div class="trees">
        <div><h3 class="section-title">Classes</h3><ul class="tree">{#each ['Entity', 'Activity', 'Agent'] as c}{@render treeView(tree(NS.prov + c))}{/each}</ul></div>
        <div><h3 class="section-title">Under wasDerivedFrom</h3><ul class="tree">{@render treeView(tree(NS.prov + 'wasDerivedFrom'))}</ul></div>
      </div>
    {:else if L.panel === 'qualified'}
      <h3 class="section-title">The {ix.chains.length} property chains in prov.ttl</h3>
      <div class="t-wrap"><table class="t"><thead><tr><th>plain statement</th><th>follows from</th><th>then</th><th>node class</th></tr></thead>
        <tbody>{#each ix.chains as c}<tr><td>{@render lk(c.prop)}</td><td>{@render lk(c.first)}</td><td>{@render lk(c.second)}</td><td>{#if c.cls}{@render lk(c.cls)}{/if}</td></tr>{/each}</tbody></table></div>
    {:else if L.panel === 'inverses'}
      <h3 class="section-title">Reverse names declared in prov.ttl</h3>
      <div class="t-wrap inv"><table class="t"><thead><tr><th>term</th><th>reverse name</th><th>owl:inverseOf</th></tr></thead>
        <tbody>{#each terms.filter(t => t.inverseName) as t}<tr><td>{@render lk(t.iri)}</td><td><code>{t.inverseName}</code></td><td>{#each t.inverseOf as x}{@render lk(x)}{/each}</td></tr>{/each}</tbody></table></div>
    {/if}

    {#if L.concept.length}
      <h3 class="section-title">New terms, as defined in prov.ttl</h3>
      <div class="concepts">{#each L.concept as n (n)}<TermRow {ix} name={n} {open} full />{/each}</div>
    {/if}

    {#key lesson}{#if L.predict}<Predict p={L.predict} />{/if}{/key}

    {#if L.goals.length}
      <h3 class="section-title">Do it ({done} of {L.goals.length})</h3>
      <ol class="goals">
        {#each L.goals as g, i}
          <li class:done={goalState[i]}><span class="tick" aria-label={goalState[i] ? 'done' : 'not yet'}>{goalState[i] ? 'Done' : 'Goal'}</span><span class="gt">{g.text}</span>
            {#if !goalState[i]}<button class="ghost" onclick={() => solve(g)}>Show me</button>{/if}</li>
        {/each}
      </ol>
    {/if}

    <p class="takeaway"><b>What you can do now</b>{L.takeaway}</p>
    <nav class="pager" aria-label="Lesson navigation">
      <button class="btn" onclick={() => go(Math.max(0, lesson - 1))} disabled={lesson === 0}>Previous</button>
      <button class="btn primary" onclick={() => go(Math.min(LESSONS.length - 1, lesson + 1))} disabled={lesson === LESSONS.length - 1}>Next lesson</button>
    </nav>
  </article>
{/snippet}

{#snippet labPane()}
  <div class="sandbox">
    <Graph {ix} {res} {showInferred} {showGeneric} name="prov-foundations-{lesson + 1}" onPick={k => { why = k; dock = 'why'; }} />
    <section class="dock" aria-label="Statements and inference">
      <div class="dtabs" role="tablist">
        <button role="tab" aria-selected={dock === 'statements'} class:on={dock === 'statements'} onclick={() => (dock = 'statements')}>Statements <span>{asserted.length}</span></button>
        <button role="tab" aria-selected={dock === 'inferred'} class:on={dock === 'inferred'} onclick={() => (dock = 'inferred')}>Inferred <span>{inferred.length}</span></button>
        <button role="tab" aria-selected={dock === 'why'} class:on={dock === 'why'} onclick={() => (dock = 'why')}>Why</button>
        {#if res.clashes.length}<span class="clashn">{res.clashes.length} clash{res.clashes.length > 1 ? 'es' : ''}</span>{/if}
      </div>
      <div class="dbody">
        {#if res.clashes.length}
          <div class="clash">{#each res.clashes as c}<p><b>Clash:</b> {label(c.node)} is both {short(c.a)} and {short(c.b)}, which prov.ttl declares disjoint.</p>{#each c.because as b}<Why {res} k={b} {open} />{/each}{/each}</div>
        {/if}
        {#if dock === 'statements'}
          <form class="composer" onsubmit={e => { e.preventDefault(); addStmt(); }}>
            <input bind:value={fs} list="nodes" placeholder="subject" aria-label="Subject">
            <select value={fp} onchange={e => setPred(e.currentTarget.value)} aria-label="Property">
              <option value={TYPE}>a (rdf:type)</option>
              {#each cats as c}<optgroup label={c}>{#each preds.filter(t => (t.category || 'other') === c) as t}<option value={t.iri}>{t.name}</option>{/each}</optgroup>{/each}
            </select>
            {#if fp === TYPE}
              <select bind:value={fo} aria-label="Class"><option value="">class</option>{#each classes as c}<option value={c.name}>{c.name}</option>{/each}</select>
            {:else}<input bind:value={fo} list="nodes" placeholder={pTerm?.kind === 'DatatypeProperty' ? 'value' : 'object'} aria-label="Object">{/if}
            <button class="btn primary" type="submit">Add</button>
          </form>
          <datalist id="nodes">{#each nodes as n}<option value={short(n).replace('ex:', '')}></option>{/each}</datalist>
          {#if asserted.length}
            <ul class="stmts">
              {#each asserted as a, i}
                <li class={stated(a)}><button class="lk" onclick={() => { why = key(a.s, a.p, a.o); dock = 'why'; }}>{label(a.s)} {short(a.p)} {label(a.o)}</button>
                  <span class="acts">{#if qualifiable(a)}<button class="mini" onclick={() => qualify(i)}>Qualify</button>{/if}<button class="mini icon" onclick={() => remove(i)} aria-label="Remove statement" title="Remove"><Icon name="close" size={12} /></button></span></li>
              {/each}
            </ul>
          {:else}<p class="muted">No statements yet. Write one above, or use "Show me" on a goal.</p>{/if}
          <div class="opts">
            <label><input type="checkbox" bind:checked={showInferred}> Show inferred</label>
            <label><input type="checkbox" bind:checked={showGeneric}> wasInfluencedBy family</label>
            <label title={RULES['prp-inv']}><input type="checkbox" bind:checked={inverse}> Apply inverses</label>
            <button class="ghost" onclick={() => { delete work[lesson]; why = null; }}>Reset lesson</button>
          </div>
        {:else if dock === 'inferred'}
          {#if inferred.length}<ul class="stmts">{#each inferred as f}<li><button class="lk" onclick={() => { why = f.k; dock = 'why'; }}>{label(f.s)} {short(f.p)} {label(f.o)}</button> <span class="rule">{f.rule}</span></li>{/each}</ul>
          {:else}<p class="muted">Nothing inferred yet.</p>{/if}
        {:else}
          {#if why}<div class="whybox"><h3>Why is this here?</h3><Why {res} k={why} {open} /></div>
          {:else}<p class="muted">Select an edge in the graph, or a statement, to see the axiom behind it.</p>{/if}
        {/if}
      </div>
    </section>
  </div>
{/snippet}

<Workspace nav={navPane} main={mainPane} lab={labPane} labName="Graph" labOff={L.panel === 'atlas'} />
{#if term}
  <button class="scrim" aria-label="Close term" onclick={() => (term = null)}></button>
  <aside class="drawer" aria-label="Term details"><button class="x" onclick={() => (term = null)} aria-label="Close"><Icon name="close" /></button><TermCard {ix} iri={term} {open} /></aside>
{/if}

<style>
  .toc { padding: 0.7rem 0.55rem 2rem; display: flex; flex-direction: column; gap: 1px; }
  .part { font-size: 0.7rem; font-weight: 650; letter-spacing: 0.06em; text-transform: uppercase; color: var(--faint); margin: 1rem 0.5rem 0.3rem; }
  .part:first-child { margin-top: 0.2rem; }
  .toc button { all: unset; cursor: pointer; display: flex; gap: 0.5rem; padding: 0.34rem 0.5rem; border-radius: 4px; font-size: 0.89rem; line-height: 1.32; color: var(--body); }
  .toc button:hover { background: var(--sunken); }
  .toc button.cur { background: var(--ink); color: #fff; }
  .toc button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .n { flex: none; min-width: 1.25em; text-align: right; font-variant-numeric: tabular-nums; opacity: 0.6; }
  .fig { margin: 1rem 0; }
  .concepts { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 0.2rem; display: grid; }
  .goals { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.35rem; }
  .goals li { display: flex; flex-wrap: wrap; align-items: center; gap: 0.3rem 0.6rem; background: var(--surface); border: 1px solid var(--line); border-left: 3px solid var(--act-line); padding: 0.45rem 0.7rem; border-radius: 4px; }
  .goals li.done { border-left-color: var(--ok); background: var(--ok-soft); }
  .gt { flex: 1 1 15rem; color: var(--ink); }
  .tick { flex: none; font-weight: 650; font-size: 0.72rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--soft); min-width: 2.4rem; }
  .done .tick { color: var(--ok); }
  .trees { display: grid; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); gap: 0.5rem 1.5rem; }
  .tree, .tree ul { list-style: none; padding-left: 0.9rem; margin: 0; border-left: 1px solid var(--line-strong); }
  .tree { border: none; padding: 0; font-size: 0.95rem; }
  .inv { max-height: 22rem; overflow: auto; }
  .sandbox { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  .sandbox > :global(.gv) { flex: 1 1 60%; }
  .dock { flex: 0 0 min(40%, 21rem); min-height: 11rem; display: flex; flex-direction: column; border-top: 2px solid var(--ink); background: var(--paper); }
  .dtabs { flex: none; display: flex; align-items: stretch; gap: 0.1rem; padding: 0 0.4rem; border-bottom: 1px solid var(--line); background: var(--surface); }
  .dtabs button { all: unset; cursor: pointer; padding: 0.38rem 0.65rem; font-size: 0.83rem; font-weight: 550; color: var(--soft); }
  .dtabs button.on { color: var(--ink); box-shadow: inset 0 -2px 0 var(--ink); }
  .dtabs button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .dtabs span { color: var(--faint); font-variant-numeric: tabular-nums; }
  .clashn { margin: auto 0.3rem auto auto; color: var(--bad) !important; font-size: 0.78rem; font-weight: 650; }
  .dbody { flex: 1; min-height: 0; overflow: auto; padding: 0.55rem 0.7rem; display: grid; align-content: start; gap: 0.5rem; }
  .composer { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr) minmax(0, 1fr) auto; gap: 0.3rem; }
  .composer input, .composer select { min-height: 2rem; padding: 0.15rem 0.4rem; border: 1px solid var(--line-strong); border-radius: 4px; background: var(--surface); min-width: 0; font-size: 0.83rem; }
  .stmts { list-style: none; padding: 0; margin: 0; display: grid; font-size: 0.86rem; }
  .stmts li { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding: 0.14rem 0.25rem; border-radius: 3px; }
  .stmts li:hover { background: var(--sunken); }
  .stmts li.new { box-shadow: inset 2px 0 0 var(--ok); }
  .acts { flex: none; display: flex; gap: 0.2rem; }
  .mini { border: 1px solid var(--line); background: var(--surface); border-radius: 3px; padding: 0 0.35rem; font-size: 0.72rem; line-height: 1.5; cursor: pointer; color: var(--soft); }
  .mini.icon { display: grid; place-items: center; width: 1.3rem; padding: 0; }
  .rule { flex: none; font-size: 0.7rem; color: var(--faint); }
  .opts { display: flex; flex-wrap: wrap; align-items: center; gap: 0.2rem 0.8rem; font-size: 0.8rem; color: var(--soft); }
  .scrim { position: fixed; inset: 0; z-index: 110; border: 0; background: rgb(20 25 35 / 0.32); }
  .drawer { position: fixed; z-index: 111; inset: 0 0 0 auto; width: min(34rem, 100vw); overflow: auto; background: var(--surface); box-shadow: -10px 0 30px rgb(20 25 35 / 0.22); padding: 0.8rem; }
  .x { float: right; display: grid; place-items: center; width: 2.1rem; height: 2.1rem; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); cursor: pointer; position: relative; z-index: 1; }
  @media (max-width: 520px) { .composer { grid-template-columns: 1fr 1fr; } .composer select { grid-column: 1 / -1; grid-row: 2; } .composer .btn { grid-column: 1 / -1; justify-content: center; } }
</style>
