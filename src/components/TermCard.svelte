<script>
  import { short } from '../lib/ontology.js';
  import { RAW, BLOB, termExamplePath, fetchText } from '../lib/sources.js';
  let { ix, iri, open } = $props();
  let t = $derived(ix.terms.get(iri));
  let raw = $state(false);
  let example = $state(null);
  $effect(() => { iri; example = null; });
  async function loadExample() {
    const path = termExamplePath(t.name, t.kind);
    example = { path, text: 'Loading...' };
    try { example = { path, text: await fetchText(RAW + path) }; }
    catch (e) { example = { path, text: 'No official example file for this term (' + e.message + ').' }; }
  }
  const dr = d => [...d.iris.map(x => [x]), ...d.unions.map(u => u)];
  const KIND = { Class: 'Class', ObjectProperty: 'Relation between two nodes', DatatypeProperty: 'Property with a value', AnnotationProperty: 'Documentation property' };
</script>
{#snippet link(x)}{#if ix.terms.has(x)}<button class="lk" onclick={() => open(x)}>{short(x)}</button>{:else}<code>{short(x)}</code>{/if}{/snippet}
{#snippet many(xs)}{#each xs as x, i}{#if i}{', '}{/if}{@render link(x)}{/each}{/snippet}
{#snippet side(d)}{#each dr(d) as g, i}{#if i}{' and '}{/if}{#if g.length > 1}one of {#each g as x, j}{#if j}{', '}{/if}{@render link(x)}{/each}{:else}{@render link(g[0])}{/if}{/each}{/snippet}
{#if t}
  <div class="card">
    <p class="kind">{KIND[t.kind] || t.kind}{#if t.category} &middot; {t.category}{/if}</p>
    <h3>{t.name}</h3>
    {#if t.definition}<p class="def">{t.definition}</p>{/if}
    <dl>
      {#if t.domain.iris.length || t.domain.unions.length}<dt>Subject is</dt><dd>{@render side(t.domain)}</dd>{/if}
      {#if t.range.iris.length || t.range.unions.length}<dt>Object is</dt><dd>{@render side(t.range)}</dd>{/if}
      {#if t.supers.length}<dt>Refines</dt><dd>{@render many(t.supers)}</dd>{/if}
      {#if t.subs.length}<dt>Refined by</dt><dd>{@render many(t.subs)}</dd>{/if}
      {#if t.disjoint.length}<dt>Disjoint with</dt><dd>{@render many(t.disjoint)}</dd>{/if}
      {#if t.inverseName}<dt>Reverse name</dt><dd><code>{t.inverseName}</code></dd>{/if}
      {#if t.inverseOf.length}<dt>owl:inverseOf</dt><dd>{@render many(t.inverseOf)}</dd>{/if}
      {#if t.chain.length}<dt>Implied by</dt><dd>{@render link(t.chain[0])}{' then '}{@render link(t.chain[1])}</dd>{/if}
      {#if t.qualifiedForm.length}<dt>Qualified form</dt><dd>{@render many(t.qualifiedForm)}</dd>{/if}
      {#if t.unqualifiedForm.length}<dt>Plain form</dt><dd>{@render many(t.unqualifiedForm)}</dd>{/if}
    </dl>
    <div class="acts">
      {#if t.kind !== 'AnnotationProperty'}<button class="ghost" onclick={loadExample}>Official example from the PROV-O cross reference</button>{/if}
      <button class="ghost" onclick={() => (raw = !raw)}>{raw ? 'Hide' : 'Show'} all {t.raw.length} triples from the file</button>
    </div>
    {#if example}<p class="src"><a href={BLOB + example.path} target="_blank" rel="noreferrer">{example.path.split('/').pop()}</a> (W3C PROV repository)</p><pre class="ex">{example.text}</pre>{/if}
    {#if raw}<div class="t-wrap"><table class="t raw"><tbody>{#each t.raw as r}<tr><td>{short(r.p)}</td><td>{short(r.o)}</td></tr>{/each}</tbody></table></div>{/if}
  </div>
{/if}
<style>
  .card { padding: 0.5rem 0.4rem; }
  .kind { margin: 0 2.4rem 0.2rem 0; font-size: 0.72rem; font-weight: 650; letter-spacing: 0.05em; text-transform: uppercase; color: var(--accent); }
  h3 { margin: 0 2.4rem 0.5rem 0; font-family: var(--mono); font-size: 1.45rem; font-weight: 600; line-height: 1.2; overflow-wrap: anywhere; }
  .def { margin: 0 0 1rem; font-family: var(--serif); font-size: 1.14rem; line-height: 1.5; }
  dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 0.3rem 0.9rem; margin: 0 0 1rem; font-size: 0.9rem; padding-top: 0.75rem; border-top: 1px solid var(--line); }
  dt { color: var(--soft); }
  dd { margin: 0; }
  .acts { display: flex; flex-wrap: wrap; gap: 0.35rem; margin-bottom: 0.6rem; }
  .raw { font-family: var(--mono); font-size: 0.74rem; }
  .ex { font-family: var(--mono); font-size: 0.76rem; background: var(--sunken); padding: 0.6rem; overflow: auto; max-height: 22rem; margin: 0.25rem 0 0.6rem; border-radius: 4px; }
  .src { font-size: 0.78rem; margin: 0.5rem 0 0; }
</style>
