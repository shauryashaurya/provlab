<script>
  let { title = '', lessons, lesson, go, done = () => false } = $props();
  let list;
  $effect(() => {
    void lesson;
    const current = list?.querySelector('.cur');
    current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
</script>

<div class="toc" bind:this={list}>
    {#if title}<h2 class="part">{title}</h2>{/if}
    {#each lessons as l, i}
      {#if l.partTitle && (i === 0 || lessons[i - 1].part !== l.part)}
        {#if title}<h3 class="sub">{l.partTitle}</h3>{:else}<h2 class="part">{l.partTitle}</h2>{/if}
      {/if}
      <button class:cur={i === lesson} aria-current={i === lesson ? 'step' : undefined} onclick={() => go(i)}><span class="n">{i + 1}</span><span>{l.title}{#if done(i)}<span class="done" aria-label="Prediction correct"> ✓</span>{/if}</span></button>
    {/each}
</div>

<style>
  .toc { padding: 0.7rem 0.55rem 2rem; display: flex; flex-direction: column; gap: 1px; }
  .part { font-size: 0.7rem; font-weight: 650; letter-spacing: 0.06em; text-transform: uppercase; color: var(--faint); margin: 0.2rem 0.5rem 0.3rem; line-height: 1.35; }
  .sub { font-size: 0.68rem; font-weight: 650; letter-spacing: 0.05em; text-transform: uppercase; color: var(--accent); margin: 0.8rem 0.5rem 0.2rem; }
  .toc button { all: unset; cursor: pointer; display: flex; gap: 0.5rem; padding: 0.34rem 0.5rem; border-radius: 4px; font-size: 0.89rem; line-height: 1.32; color: var(--body); }
  .toc button:hover { background: var(--sunken); }
  .toc button.cur { background: var(--ink); color: #fff; }
  .toc button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .toc .n { flex: none; min-width: 1.25em; text-align: right; font-variant-numeric: tabular-nums; opacity: 0.6; }
  .part:not(:first-child) { margin-top: 1rem; }
  .done { font-weight: 650; }
</style>
