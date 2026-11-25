<script>
  import TermRow from './TermRow.svelte';
  let { ix, open } = $props();
  let q = $state(''), LEVELS = $state([]);
  fetch('atlas.json').then(r => r.json()).then(x => { LEVELS = x.levels; });
  const hit = n => { const s = q.trim().toLowerCase(), t = ix.terms.get('http://www.w3.org/ns/prov#' + n); return !s || n.toLowerCase().includes(s) || (t?.definition || '').toLowerCase().includes(s); };
  let shown = $derived(LEVELS.map(l => ({ ...l, groups: l.groups.map(g => ({ ...g, terms: g.terms.filter(hit) })).filter(g => g.terms.length) })).filter(l => l.groups.length));
  let total = $derived(shown.reduce((s, l) => s + l.groups.reduce((a, g) => a + g.terms.length, 0), 0));
</script>

<div class="atlas">
  <div class="tools">
    <input bind:value={q} type="search" placeholder="Find a term by name or meaning" aria-label="Find a term">
    <span class="muted">{total} of {ix.terms.size} terms</span>
  </div>
  <ol class="jump" aria-label="Levels">{#each LEVELS as l, i}<li><a href="#level-{l.id}" onclick={e => { e.preventDefault(); document.getElementById('level-' + l.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}><span>{i + 1}</span>{l.title}</a></li>{/each}</ol>
  {#each shown as l}
    <section id="level-{l.id}" class="level">
      <header><span class="num">{LEVELS.findIndex(x => x.id === l.id) + 1}</span><div><h3>{l.title}</h3><p>{l.why}</p></div></header>
      {#each l.groups as g}
        <h4>{g.q}</h4>
        <div class="rows">{#each g.terms as n (n)}<TermRow {ix} name={n} {open} />{/each}</div>
      {/each}
    </section>
  {/each}
  {#if !total}<p class="muted">No term matches "{q}".</p>{/if}
</div>

<style>
  .atlas { margin-top: 1.2rem; }
  .tools { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; margin-bottom: 0.8rem; }
  input { flex: 1 1 15rem; min-height: 2.35rem; padding: 0.3rem 0.7rem; border: 1px solid var(--line-strong); border-radius: var(--radius); background: var(--surface); }
  .jump { list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(12.5rem, 1fr)); gap: 0.1rem 0.8rem; padding: 0.6rem 0.7rem; margin: 0 0 1.4rem; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); }
  .jump a { display: flex; gap: 0.45rem; padding: 0.12rem 0; font-size: 0.86rem; color: var(--body); text-decoration: none; }
  .jump a:hover { color: var(--accent); }
  .jump span { color: var(--faint); font-variant-numeric: tabular-nums; min-width: 1em; }
  .level { padding-top: 1.1rem; margin-bottom: 1.4rem; border-top: 2px solid var(--ink); scroll-margin-top: 0.5rem; }
  header { display: flex; gap: 0.8rem; margin-bottom: 0.3rem; }
  .num { font-family: var(--serif); font-size: 2.2rem; line-height: 1; font-weight: 300; color: var(--accent); min-width: 1.5rem; }
  h3 { font-family: var(--serif); font-size: 1.42rem; font-weight: 620; line-height: 1.15; margin: 0 0 0.15rem; }
  header p { margin: 0; font-family: var(--serif); font-size: 1.02rem; color: var(--soft); }
  h4 { margin: 1rem 0 0.2rem; font-size: 0.78rem; font-weight: 650; letter-spacing: 0.03em; color: var(--soft); }
  .rows { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 21rem), 1fr)); gap: 0.05rem 0.6rem; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 0.2rem; }
</style>
