<script>
  import Icon from './Icon.svelte';
  let { nav, main, lab, labName = 'Graph', labOff = false } = $props();

  const KEY = 'provlab.panes.v1';
  const NAV = [190, 460], MAIN_MIN = 340, LAB_MIN = 320;
  function stored() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } }
  const s = stored();
  let width = $state(typeof innerWidth === 'number' ? innerWidth : 1400);
  let navW = $state(s.navW ?? 272), labShare = $state(s.labShare ?? 0.5);
  let navOpen = $state(s.navOpen ?? true), labOpen = $state(s.labOpen ?? true);
  let drawer = $state(false), tab = $state('main'), dragging = $state(false);
  let mode = $derived(width < 760 ? 'phone' : width < 1180 ? 'tablet' : 'desktop');
  let navPx = $derived(mode === 'desktop' && navOpen ? navW : 0);
  let free = $derived(Math.max(0, width - navPx));
  let labPx = $derived(!labOpen || labOff ? 0 : Math.round(Math.min(free - MAIN_MIN, Math.max(LAB_MIN, free * labShare))));
  let columns = $derived(mode === 'phone' ? '1fr' : `${navPx ? navPx + 'px 7px ' : ''}minmax(0, 1fr)${labPx ? ' 7px ' + labPx + 'px' : ''}`);

  $effect(() => { if (labOff && tab === 'lab') tab = 'main'; });
  $effect(() => { const v = { navW, labShare, navOpen, labOpen }; try { localStorage.setItem(KEY, JSON.stringify(v)); } catch {} });

  function startDrag(e, which) {
    e.preventDefault();
    const el = e.currentTarget;
    el.setPointerCapture(e.pointerId);
    dragging = true;
    const move = ev => {
      if (which === 'nav') navW = Math.min(NAV[1], Math.max(NAV[0], ev.clientX));
      else labShare = Math.min(0.78, Math.max(0.22, (width - ev.clientX) / Math.max(1, width - navPx)));
    };
    const up = () => { dragging = false; el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); };
    el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
  }
  function keyDrag(e, which) {
    const d = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
    if (!d) return;
    e.preventDefault();
    if (which === 'nav') navW = Math.min(NAV[1], Math.max(NAV[0], navW + d * 20));
    else labShare = Math.min(0.78, Math.max(0.22, labShare - d * 0.03));
  }
  function picked(e) { if (e.target.closest('button') && mode !== 'desktop') { drawer = false; if (mode === 'phone') tab = 'main'; } }
  function toggleNav() { if (mode === 'desktop') navOpen = !navOpen; else if (mode === 'tablet') drawer = !drawer; else tab = 'nav'; }
</script>

<svelte:window bind:innerWidth={width} onkeydown={e => { if (e.key === 'Escape') drawer = false; }} />

<div class="ws {mode}" class:dragging style:grid-template-columns={columns} data-tab={tab}>
  {#if mode === 'tablet' && drawer}<button class="scrim" aria-label="Close lessons" onclick={() => (drawer = false)}></button>{/if}
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
  <nav class="pane nav" class:open={drawer} class:hide={mode === 'desktop' && !navOpen} aria-label="Lessons" onclick={picked}>{@render nav()}</nav>
  {#if navPx}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
    <div class="split" role="separator" aria-orientation="vertical" aria-label="Resize lesson list" aria-valuenow={navW} aria-valuemin={NAV[0]} aria-valuemax={NAV[1]} tabindex="0"
      onpointerdown={e => startDrag(e, 'nav')} onkeydown={e => keyDrag(e, 'nav')} ondblclick={() => (navW = 272)}></div>
  {/if}
  <main class="pane main">
    {#if mode !== 'phone'}
      <div class="pane-tools">
        <button class="tool" onclick={toggleNav} aria-label="Show or hide lessons" title="Show or hide lessons"><Icon name="panel" /></button>
        {#if !labOff}<button class="tool" onclick={() => (labOpen = !labOpen)} aria-label="Show or hide the graph" title="Show or hide the graph"><Icon name="panelr" /></button>{/if}
      </div>
    {/if}
    {@render main()}
  </main>
  {#if labPx && mode !== 'phone'}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
    <div class="split" role="separator" aria-orientation="vertical" aria-label="Resize graph panel" aria-valuenow={Math.round(labShare * 100)} aria-valuemin="22" aria-valuemax="78" tabindex="0"
      onpointerdown={e => startDrag(e, 'lab')} onkeydown={e => keyDrag(e, 'lab')} ondblclick={() => (labShare = 0.5)}></div>
  {/if}
  <aside class="pane lab" class:hide={mode !== 'phone' && !labPx} aria-label={labName}>{@render lab()}</aside>
</div>

{#if mode === 'phone'}
  <div class="tabs" class:two={labOff} role="tablist" aria-label="Views">
    <button role="tab" aria-selected={tab === 'nav'} class:on={tab === 'nav'} onclick={() => (tab = 'nav')}><Icon name="menu" size={19} />Lessons</button>
    <button role="tab" aria-selected={tab === 'main'} class:on={tab === 'main'} onclick={() => (tab = 'main')}><Icon name="book" size={19} />Read</button>
    {#if !labOff}<button role="tab" aria-selected={tab === 'lab'} class:on={tab === 'lab'} onclick={() => (tab = 'lab')}><Icon name="graph" size={19} />{labName}</button>{/if}
  </div>
{/if}

<style>
  .ws { flex: 1; min-height: 0; display: grid; grid-template-rows: minmax(0, 1fr); position: relative; }
  .ws.dragging { cursor: col-resize; user-select: none; }
  .pane { min-width: 0; min-height: 0; overflow: auto; }
  .pane.hide { display: none; }
  .nav { background: var(--surface); }
  .main { position: relative; background: var(--paper); }
  .lab { background: var(--surface); display: flex; flex-direction: column; overflow: hidden; }
  .split { background: var(--line); background-clip: content-box; padding: 0 3px; cursor: col-resize; touch-action: none; transition: background-color 0.12s; }
  .split:hover, .split:focus-visible, .dragging .split:active { background-color: var(--accent); padding: 0 2px; outline: none; }
  .pane-tools { position: sticky; top: 0; z-index: 4; height: 0; display: flex; justify-content: space-between; padding: 0.45rem 0.5rem; pointer-events: none; }
  .tool { pointer-events: auto; width: 2rem; height: 2rem; display: grid; place-items: center; background: var(--paper); border: 1px solid var(--line); border-radius: var(--radius); color: var(--soft); cursor: pointer; }
  .tool:hover { color: var(--ink); border-color: var(--ink); }
  .tablet .nav { position: absolute; z-index: 30; inset: 0 auto 0 0; width: min(330px, 85vw); box-shadow: 8px 0 28px rgb(20 25 35 / 0.2); transform: translateX(-105%); transition: transform 0.16s; visibility: hidden; }
  .tablet .nav.open { transform: none; visibility: visible; }
  .scrim { position: absolute; inset: 0; z-index: 25; border: 0; background: rgb(20 25 35 / 0.3); }
  .phone .pane { grid-column: 1; grid-row: 1; visibility: hidden; pointer-events: none; }
  .phone[data-tab='nav'] .nav, .phone[data-tab='main'] .main, .phone[data-tab='lab'] .lab { visibility: visible; pointer-events: auto; z-index: 1; }
  .tabs { flex: none; display: grid; grid-template-columns: repeat(3, 1fr); background: var(--surface); border-top: 1px solid var(--line); padding-bottom: env(safe-area-inset-bottom); }
  .tabs.two { grid-template-columns: repeat(2, 1fr); }
  .tabs button { all: unset; display: flex; flex-direction: column; align-items: center; gap: 1px; padding: 0.4rem 0 0.35rem; font-size: 0.72rem; font-weight: 550; color: var(--soft); cursor: pointer; }
  .tabs button.on { color: var(--accent); box-shadow: inset 0 2px 0 var(--accent); }
  .tabs button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  @media (prefers-reduced-motion: reduce) { .tablet .nav, .split { transition: none; } }
</style>
