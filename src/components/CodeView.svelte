<script>
  import { fetchText } from '../lib/sources.js';
  let { item, base } = $props();
  let lines = $state([]), error = $state('');

  // longest common subsequence diff, enough for short functions
  function diff(a, b, o) {
    const t = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
    for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    const out = [];
    let i = 0, j = 0;
    while (i < a.length || j < b.length) {
      if (i < a.length && j < b.length && a[i] === b[j]) { out.push({ kind: 'same', n: j + 1 + o, text: b[j] }); i++; j++; }
      else if (j < b.length && (i === a.length || t[i][j + 1] >= t[i + 1][j])) { out.push({ kind: 'add', n: j + 1 + o, text: b[j] }); j++; }
      else { out.push({ kind: 'del', n: '', text: a[i] }); i++; }
    }
    return out;
  }
  // a diff shows each change with two lines of context; the unchanged lines between them fold away
  function fold(rows) {
    const near = rows.map((_, i) => rows.slice(Math.max(0, i - 2), i + 3).some(r => r.kind !== 'same'));
    const out = [];
    rows.forEach((r, i) => {
      if (near[i]) out.push(r);
      else if (i === 0 || near[i - 1]) { let n = 0; while (i + n < rows.length && !near[i + n]) n++; out.push({ kind: 'fold', n: '', text: `${n} unchanged line${n > 1 ? 's' : ''}` }); }
    });
    return out;
  }
  const split = s => s.replace(/\n$/, '').split('\n');
  $effect(() => {
    const it = item;
    error = '';
    Promise.all([fetchText(`${base}/${it.to}.py`), it.from ? fetchText(`${base}/${it.from}.py`) : null])
      .then(([to, from]) => { const o = (it.start || 1) - 1; lines = from ? fold(diff(split(from), split(to), o)) : split(to).map((text, i) => ({ kind: (it.mark || []).includes(i + 1 + o) ? 'mark' : 'same', n: i + 1 + o, text })); })
      .catch(e => { error = e.message; });
  });
</script>

<figure class="cv">
  <figcaption>{item.label}</figcaption>
  {#if error}<p class="err">{error}</p>{/if}
  <div class="scroll"><table><tbody>
    {#each lines as l}<tr class={l.kind}><td class="n">{l.n}</td><td class="s" aria-hidden="true">{l.kind === 'add' ? '+' : l.kind === 'del' ? '-' : ''}</td><td class="c">{l.text}</td></tr>{/each}
  </tbody></table></div>
</figure>

<style>
  .cv { margin: 0 0 0.8rem; background: var(--ink); border-radius: var(--radius); overflow: hidden; }
  figcaption { padding: 0.4rem 0.8rem; font-size: 0.8rem; font-weight: 550; color: #DDE2E9; border-bottom: 1px solid #333E4D; }
  .scroll { overflow-x: auto; padding: 0.35rem 0; }
  table { border-collapse: collapse; width: max-content; min-width: 100%; font-family: var(--mono); font-size: 0.8rem; line-height: 1.6; color: #E8ECF3; }
  td { padding: 0; white-space: pre; }
  .n { width: 2.6rem; min-width: 2.6rem; padding-right: 0.7rem; text-align: right; color: #7D8797; user-select: none; }
  .s { width: 1rem; color: #AEB7C4; user-select: none; }
  .c { padding-right: 1rem; }
  .add { background: rgb(46 160 96 / 0.3); }
  .del { background: rgb(218 80 66 / 0.3); }
  .fold .c { color: #8995A6; font-family: var(--sans); font-size: 0.72rem; font-style: italic; }
  .mark { background: rgb(250 214 90 / 0.2); }
  .err { color: #FFB4A8; padding: 0.5rem 0.8rem; margin: 0; }
</style>
