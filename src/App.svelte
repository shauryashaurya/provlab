<script>
  import { Parser } from 'n3';
  import { buildIndex } from './lib/ontology.js';
  import { ONTOLOGY_SOURCES, configure } from './lib/sources.js';
  import { loadTutorial } from './lib/tutorials.js';
  import OntologyTier from './components/OntologyTier.svelte';
  import DatasetTier from './components/DatasetTier.svelte';

  if (!location.hash) history.replaceState(null, '', '#course');
  const courseHash = () => /^#course(?:\/\d+(?:\/\d+)?)?$/.test(location.hash) ? location.hash : '';
  let course = $state(courseHash());
  const discoveryHash = () => /^#discover(?:\/\d+)?$/.test(location.hash) ? location.hash : '';
  let discovery = $state(discoveryHash());
  const PROV_BASE = 'https://www.w3.org/ns/prov.ttl';
  let catalog = $state.raw(null), tutorial = $state.raw(null), ix = $state.raw(null);
  let tierId = $state('t0'), lesson = $state(0), err = $state('');
  let loaded = $state(null), busy = $state(''), panel = $state(false), panelErr = $state('');
  const cache = new Map();

  // route: #t1-3 = tier 1, lesson 3
  function fromHash() {
    course = courseHash();
    if (course) { discovery = ''; panel = false; return; }
    discovery = discoveryHash();
    if (discovery) { panel = false; return; }
    const m = location.hash.match(/^#(t\d+)-(\d+)$/);
    if (m && catalog?.tutorials.some(t => t.id === m[1])) {
      tierId = m[1];
      const last = tutorial?.id === tierId ? tutorial.lessons.length - 1 : Infinity;
      lesson = Math.min(last, Math.max(0, +m[2] - 1));
    }
  }
  $effect(() => { if (!catalog || course) return; const h = discovery || `#${tierId}-${lesson + 1}`; if (location.hash !== h) history.replaceState(null, '', h); });
  $effect(() => {
    if (!catalog) return;
    const id = tierId, meta = catalog.tutorials.find(t => t.id === id);
    if (!cache.has(id)) cache.set(id, loadTutorial(meta));
    cache.get(id).then(t => {
      if (tierId !== id) return;
      lesson = Math.min(lesson, t.lessons.length - 1);
      tutorial = t;
    }).catch(e => { cache.delete(id); err = `Could not load ${meta.file}: ${e.message}`; });
  });

  function revealTab() {
    const current = document.querySelector('.tiers .on');
    if (!current) return;
    const bar = current.parentElement;
    const left = current.getBoundingClientRect().left - bar.getBoundingClientRect().left;
    if (left < 0) bar.scrollLeft += left;
    else if (left + current.offsetWidth > bar.clientWidth) bar.scrollLeft += left + current.offsetWidth - bar.clientWidth;
  }
  $effect(() => {
    void tierId; void course; void discovery; void catalog;
    revealTab();
  });

  async function digest(text) {
    const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
    return [...new Uint8Array(h)].map(b => b.toString(16).padStart(2, '0')).join('');
  }
  async function useText(text, label, url) {
    const next = buildIndex(new Parser({ baseIRI: PROV_BASE }).parse(text));
    if (!next.terms.size) throw new Error('the file declares no PROV terms');
    ix = next;
    loaded = { label, url, triples: next.triples.length, terms: next.terms.size, at: new Date().toLocaleString(), sha: await digest(text) };
  }
  async function fetchSource(s, cacheMode) {
    const r = await fetch(s.url, { headers: { Accept: 'text/turtle' }, cache: cacheMode });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    await useText(await r.text(), s.label, s.url);
  }
  // at startup, try each W3C source in order
  async function start() {
    const tried = [];
    for (const s of ONTOLOGY_SOURCES) {
      try { await fetchSource(s, 'default'); err = ''; return; } catch (e) { tried.push(`${s.url}: ${e.message || e}`); }
    }
    err = 'Could not load the ontology. ' + tried.join(' / ') + '. Use the W3C PROV menu to retry or open a local copy.';
    panel = !discovery && !course;
  }
  // an explicit load goes to the network and keeps the current ontology if it fails
  async function reload(s) {
    busy = s.url; panelErr = '';
    try { await fetchSource(s, 'reload'); err = ''; } catch (e) { panelErr = `${s.label}: ${e.message || e}`; }
    busy = '';
  }
  async function openFile(ev) {
    const f = ev.target.files[0]; if (!f) return;
    panelErr = '';
    try { await useText(await f.text(), 'local file ' + f.name, ''); err = ''; } catch (e) { panelErr = 'Could not parse ' + f.name + ': ' + (e.message || e); }
    ev.target.value = '';
  }
  async function init() {
    try {
      const r = await fetch('catalog.json');
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const c = await r.json();
      configure(c.sources);
      catalog = c;
      fromHash();
      await start();
    } catch (e) { err = 'Could not load data/catalog.json: ' + e.message; }
  }
  init();
</script>

<svelte:window onresize={revealTab} onhashchange={fromHash} onkeydown={e => { if (e.key === 'Escape') panel = false; }} />

<header>
  <h1><span class="mark" aria-hidden="true"><i class="e"></i><i class="a"></i><i class="g"></i></span>PROV lab</h1>
  <nav class="tiers" aria-label="Tutorials">
    <a href="#course" class:on={!!course} aria-current={course ? 'page' : undefined}>All tutorials</a>
    {#each catalog?.tutorials || [] as t}<button class:on={!course && !discovery && t.id === tierId} aria-current={!course && !discovery && t.id === tierId ? 'page' : undefined} title={t.title} onclick={() => { location.hash = '#' + t.id + '-1'; fromHash(); }}>{t.short}</button>{/each}
    <a href="#discover" class:on={discovery} aria-current={discovery ? 'page' : undefined}>Discover rewrites</a>
  </nav>
  <div class="src">
    <button class="pill" class:bad={!ix} aria-expanded={panel} aria-haspopup="dialog" title={loaded ? `${loaded.label}: ${loaded.triples} triples, ${loaded.terms} terms` : 'Load the PROV ontology'} onclick={() => (panel = !panel)}>
      <i aria-hidden="true"></i>{loaded ? `W3C PROV: ${loaded.terms} terms` : 'Load W3C PROV'}
    </button>
    {#if panel}
      <div class="w3c" role="dialog" aria-label="PROV ontology source">
        <h2>PROV ontology</h2>
        {#if loaded}
          <dl><dt>Loaded from</dt><dd>{loaded.label}</dd>{#if loaded.url}<dt>URL</dt><dd><a href={loaded.url} target="_blank" rel="noreferrer">{loaded.url}</a></dd>{/if}<dt>Contents</dt><dd>{loaded.triples} distinct triples, {loaded.terms} terms</dd><dt>Loaded at</dt><dd>{loaded.at}</dd><dt>SHA-256</dt><dd><code>{loaded.sha.slice(0, 16)}</code></dd></dl>
        {:else}<p>No ontology is loaded.</p>{/if}
        <div class="acts">
          {#each ONTOLOGY_SOURCES as s, i}<button class="btn" class:primary={i === 0} disabled={!!busy} onclick={() => reload(s)}>{busy === s.url ? 'Loading...' : i === 0 ? 'Load from W3C (w3.org)' : 'Load W3C release copy'}</button>{/each}
          <label class="btn">Open a local copy<input type="file" accept=".ttl" onchange={openFile}></label>
        </div>
        {#if panelErr}<p class="perr" role="alert">{panelErr}. The current ontology is unchanged.</p>{/if}
      </div>
    {/if}
  </div>
</header>
{#if err && !discovery && !course}<p class="banner">{err}</p>{/if}

{#if course}
  {#await import('./components/Course.svelte')}
    <p class="wait">Loading tutorials…</p>
  {:then module}
    <module.default route={course} {ix} {catalog} />
  {:catch error}
    <p role="alert" class="banner">{error.message}</p>
  {/await}
{:else if discovery}
  {#await import('./components/Discovery.svelte')}
    <p class="wait">Loading the exercise…</p>
  {:then module}
    <module.default route={discovery} {ix} />
  {:catch error}
    <p class="banner" role="alert">{error.message}</p>
  {/await}
{:else if !ix || tutorial?.id !== tierId}
  <p class="wait">{err ? '' : 'Loading the PROV ontology from w3.org'}</p>
{:else if tutorial.engine === 'reasoner'}
  <OntologyTier {ix} tier={tutorial} bind:lesson />
{:else}
  {#key tutorial.id}<DatasetTier {ix} tier={tutorial} bind:lesson />{/key}
{/if}

<footer>W3C PROV explorer by SHAURYA AGARWAL &copy; 2026</footer>

<style>
  header { flex: none; display: flex; align-items: center; gap: 0.4rem 1.2rem; padding: 0.4rem 0.9rem; background: var(--ink); color: #fff; min-width: 0; }
  h1 { flex: none; font-family: var(--serif); font-size: 1.22rem; font-weight: 620; margin: 0; display: flex; gap: 0.55rem; align-items: center; color: #fff; }
  .mark { display: inline-flex; gap: 3px; align-items: center; }
  .mark i { width: 11px; height: 11px; display: inline-block; }
  .mark .e { background: var(--ent); border-radius: 50%; width: 15px; }
  .mark .a { background: var(--act); }
  .mark .g { background: var(--agt); clip-path: polygon(50% 0, 100% 40%, 100% 100%, 0 100%, 0 40%); }
  .tiers { display: flex; gap: 0.15rem; min-width: 0; overflow-x: auto; scrollbar-width: thin; }
  .tiers a, .tiers button { all: unset; flex: none; cursor: pointer; padding: 0.28rem 0.7rem; border-radius: 4px; font-size: 0.87rem; font-weight: 500; color: #B9C1CD; white-space: nowrap; }
  .tiers a:hover, .tiers button:hover { color: #fff; background: rgb(255 255 255 / 0.09); }
  .tiers a.on, .tiers button.on { background: #fff; color: var(--ink); }
  .tiers a:focus-visible, .tiers button:focus-visible { outline: 2px solid #fff; outline-offset: -2px; }
  .src { position: relative; margin-left: auto; flex: none; display: flex; align-items: center; }
  .pill { display: inline-flex; align-items: center; gap: 0.4rem; border: 1px solid #566072; border-radius: 4px; background: none; padding: 0.2rem 0.6rem; cursor: pointer; font-size: 0.78rem; font-weight: 500; color: #DDE2E9; white-space: nowrap; }
  .pill:hover { border-color: #fff; color: #fff; }
  .pill i { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: #5FD08F; }
  .pill.bad i { background: #F0867A; }
  .w3c { position: absolute; right: 0; top: calc(100% + 8px); z-index: 120; width: min(30rem, calc(100vw - 1.8rem)); padding: 0.9rem 1rem; background: var(--surface); color: var(--body); border: 1px solid var(--line-strong); border-radius: var(--radius); box-shadow: 0 12px 32px rgb(20 25 35 / 0.28); }
  .w3c h2 { margin: 0 0 0.5rem; font-family: var(--serif); font-size: 1.15rem; }
  .w3c p { margin: 0 0 0.6rem; font-size: 0.88rem; }
  dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 0.2rem 0.8rem; margin: 0 0 0.8rem; font-size: 0.84rem; }
  dt { color: var(--soft); }
  dd { margin: 0; overflow-wrap: anywhere; }
  .acts { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .acts label { cursor: pointer; }
  .acts input { display: none; }
  .w3c .perr { margin: 0.6rem 0 0; color: var(--bad); }
  .banner { flex: none; background: var(--bad-soft); margin: 0; padding: 0.4rem 1rem; color: var(--bad); font-size: 0.88rem; }
  .wait { flex: 1; padding: 2.5rem; margin: 0; color: var(--soft); font-family: var(--serif); font-size: 1.15rem; }
  footer { flex: none; padding: 0.16rem 0.9rem; text-align: right; font-size: 0.72rem; color: var(--soft); background: var(--surface); border-top: 1px solid var(--line); }
  @media (max-width: 1350px) { header { flex-wrap: wrap; } .tiers { order: 3; flex-basis: 100%; } }
</style>
