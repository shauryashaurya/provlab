<script>
  import { Parser } from 'n3';
  import { buildIndex, enc } from '../lib/ontology.js';
  import { reason } from '../lib/reasoner.js';
  import Workspace from './Workspace.svelte';
  import LessonList from './LessonList.svelte';
  import GraphPanel from './GraphPanel.svelte';
  import TermDrawer from './TermDrawer.svelte';
  import Predict from './Predict.svelte';

  let { ix, title, lessons, step, go, graph, focus, name, children, controls, done, onanswer,
    next = '#course', nextLabel = 'All tutorials', index = false } = $props();
  const empty = buildIndex([]);
  let schema = $derived(ix ?? empty), inference = $state(false), term = $state(null), article;
  let lesson = $derived(lessons[step]);
  let asserted = $derived(new Parser().parse(graph).map(q => ({
    s: enc(q.subject), p: q.predicate.value, o: enc(q.object)
  })));
  let res = $derived(reason(schema, asserted));
  $effect(() => {
    void step; void title;
    term = null;
    article?.closest('.pane')?.scrollTo(0, 0);
  });
</script>

{#snippet navPane()}
  <LessonList {title} {lessons} lesson={index ? -1 : step} {go} {done} />
{/snippet}

{#snippet mainPane()}
  <article class="lesson" bind:this={article}>
    {#if index}
      <p class="kicker">All tutorials</p>
      <h2>Code, data and provenance</h2>
    {:else}
      <p class="kicker">{title} · Lesson {step + 1} of {lessons.length}</p>
      <h2>{lesson.title}</h2>
      <p class="question">{lesson.focus}</p>
      <div class="prose">
        <p>{lesson.case}</p>
        {#if lesson.body}<p>{lesson.body}</p>{/if}
      </div>
      {#key lesson}
        <Predict p={{ ...lesson, q: lesson.question }} {onanswer} />
      {/key}
    {/if}
    <div class="page">{@render children()}</div>
    {#if !index}
      <p class="takeaway"><b>What you can do now</b>{lesson.takeaway || lesson.why}</p>
      <nav class="pager" aria-label="Lesson navigation">
        <button class="btn" disabled={step === 0} onclick={() => go(step - 1)}>Previous</button>
        {#if step + 1 < lessons.length}
          <button class="btn primary" onclick={() => go(step + 1)}>Next lesson</button>
        {:else}
          <button class="btn primary" onclick={() => location.hash = next}>{nextLabel}</button>
        {/if}
      </nav>
    {/if}
  </article>
{/snippet}

{#snippet labPane()}
  <GraphPanel ix={schema} available={!!ix} {res} {name} {controls} {focus}
    {inference} toggleInference={() => inference = !inference} provOnly={false}
    axis="Follow the labelled arrows" bind:term
    status={!ix ? 'Stated facts only · PROV-O not loaded' : inference ? res.facts.size + ' facts including inferred' : asserted.length + ' stated facts'} />
{/snippet}

<Workspace nav={navPane} main={mainPane} lab={labPane} labName="Graph" />
<TermDrawer ix={schema} bind:term />

<style>
  .page { font-size: 0.95rem; overflow-wrap: anywhere; }
  .page :global(.ex) { padding: 0.8rem 0.9rem; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); }
  .page :global(.btn) { white-space: normal; }
  .page :global(textarea) { display: block; resize: vertical; width: 100%; font: 0.84rem/1.55 var(--mono); border: 1px solid var(--line-strong); border-radius: 4px; padding: 0.5rem 0.6rem; background: #FDFCFA; }
  .page :global([role=alert]) { color: var(--bad); }
  .page :global(select), .page :global(input[type=number]) { background: white; border: 1px solid var(--line-strong); border-radius: 4px; padding: 0.32rem; max-width: 100%; }
  .page :global(.controls) { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; margin: 0.85rem 0; }
  .page :global(.controls label) { display: inline-flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; }
  .page :global(summary) { cursor: pointer; color: var(--accent); padding: 0.5rem 0; font-weight: 550; }
  .page :global(.scroll) { overflow: auto; max-width: 100%; margin: 0.7rem 0; }
  .page :global(table) { width: 100%; border-collapse: collapse; font-size: 0.83rem; font-variant-numeric: tabular-nums; }
  .page :global(th), .page :global(td) { overflow-wrap: normal; padding: 0.39rem; border-bottom: 1px solid var(--line); text-align: left; }
  .page :global(th) { background: var(--paper); }
  .page :global(pre) { max-height: 24rem; overflow: auto; margin: 0.5rem 0; padding: 0.75rem; background: var(--paper); font: 0.81rem/1.55 var(--mono); }
  .page :global(.note) { background: var(--accent-soft); padding: 0.75rem; font-size: 0.88rem; }
  .page :global(.small) { color: var(--soft); font-size: 0.85rem; }
</style>
