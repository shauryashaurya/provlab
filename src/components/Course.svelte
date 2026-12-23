<script>
  import Study from './Study.svelte';
  import Practice from './Practice.svelte';
  import Portfolio from './Portfolio.svelte';
  import CourseQuery from './CourseQuery.svelte';
  import GraphQuery from './GraphQuery.svelte';
  import { diagram, question } from '../lib/course/diagrams.js';
  import banner from '../../images/prov-lab-hires-2@0.5x.png';
  let { route, ix, catalog } = $props();
  async function load(name) {
    const response = await fetch('course/' + name + '.json');
    if (!response.ok) throw Error('Could not load ' + name + ' (' + response.status + ')');
    return response.json();
  }
  const request = Promise.all([load('lessons'), load('runs')]);
  const key = 'provlab-course-progress-v1';
  function read() {
    try { return new Set(JSON.parse(localStorage.getItem(key) || '[]')); }
    catch { return new Set(); }
  }
  let openPractice = $state(false);
  let progress = $state.raw(read()), exercise = $state(false), view = $state.raw([]);
  let chapter = $derived(Number(route.split('/')[1] || 0));
  let step = $derived(Number(route.split('/')[2] || 1) - 1);
  const link = (id, part = 1) => '#course/' + id + '/' + part;
  const go = i => location.hash = link(chapter, i + 1);
  const done = i => progress.has(link(chapter, i + 1));
  function completed() {
    progress = new Set([...progress, link(chapter, step + 1)]);
    try { localStorage.setItem(key, JSON.stringify([...progress])); } catch { /* session only */ }
  }
  $effect(() => { void route; exercise = false; openPractice = step === 0; });
  function contents(courses, original) {
    return [
      ...original.map(t => ({ title: t.short, part: 1, partTitle: 'Core tutorials', href: '#' + t.id + '-1', goal: t.title })),
      { title: 'Discover rewrites', part: 2, partTitle: 'Discovery', href: '#discover', goal: 'Find candidate changes in a new plan. Test and measure the result.' },
      ...courses.map((c,i) => ({ ...c, number: i+1, part: 3, partTitle: 'Further tutorials', href: link(i+1) }))
    ];
  }
  const overview = diagram([
    ['Observed result','wasGeneratedBy','Execution'], ['Execution','used','Input rows'],
    ['Execution','used','Plan'], ['Plan','wasDerivedFrom','Code'],
    ['Comparison','used','Observed result'], ['Comparison','used','Candidate result']
  ]);
</script>

{#snippet controls()}
  <label>Diagram
    <select bind:value={exercise} onchange={e => { if (e.currentTarget.selectedIndex === 1) openPractice = true; }}>
      <option value={false}>Lesson</option>
      <option value={true}>Exercise</option>
    </select>
  </label>
{/snippet}

{#await request}
  <p>Reading lessons and recorded runs…</p>
{:then [courses, data]}
  {@const c = courses[chapter - 1]}
  {@const l = c?.lessons[step]}
  {#if !l}
    {@const items = contents(courses, catalog?.tutorials ?? [])}
    <Study {ix} index title="All tutorials" lessons={items} step={0} go={i => location.hash = items[i].href}
      graph={overview} name="prov-overview" focus="Example · Follow the result through its execution to the input and plan.">
      <p class="question">Where does a result come from, and how can you check a proposed change?</p>
      <img src={banner} alt="PROV Lab © 2026 SHAURYA AGARWAL" width="95%" />
      <div class="prose">
        <p>Start with <a href="#t0-1">Foundations</a> to read the arrows in the graph. Follow the core tutorials through code optimization. Then use <a href="#discover">Discover rewrites</a> to analyse an editable plan.</p>
        <p>The further tutorials use twenty pipelines over ten tables. Start with <a href={link(1)}>Plans and executions</a> or go to the <a href={link(16)}>workload capstone</a>.</p>
      </div>
      <p class="small">{progress.size} of {courses.reduce((n,t) => n + t.lessons.length,0)} further tutorial predictions answered correctly in this browser</p>
      {#each items as item,i}
        {#if i === 0 || items[i-1].part !== item.part}<h3 class="section-title">{item.partTitle}</h3>{/if}
        <p><a href={item.href}>{item.title}</a>
          {#if item.lessons}
            <span class="small"> · {item.lessons.filter((_,j) => progress.has(link(item.number,j+1))).length}/{item.lessons.length}</span>
          {/if}
          {#if item.goal !== item.title}<br/>{item.goal}{/if}
        </p>
      {/each}
      <a href="course/lessons.json">Lesson text</a> · <a href="course/runs.json">Inputs, queries, engine versions and timings</a>
    </Study>
  {:else}
    {@const lessonGraph = diagram(l.edges)}
    <Study {ix} title={c.title} lessons={c.lessons} {step} {go} {done} {controls}
      graph={exercise && view.length ? diagram(view) : lessonGraph}
      focus={exercise ? 'Exercise · The diagram follows the controls below the prediction.' : 'Lesson example · ' + l.focus}
      name="prov-course-{chapter}-{step+1}" onanswer={i => { if (i === l.answer) completed(); }}
      next={chapter < courses.length ? link(chapter+1) : '#course'}
      nextLabel={chapter < courses.length ? 'Next tutorial' : 'All tutorials'}>
      {#key l}
        <details open={step > 0}>
          <summary>Query the lesson graph</summary>
          <p class="small">The query uses the stated lesson facts. The case prefix identifies local relationships.</p>
          <GraphQuery task={question(l.edges)} graph={lessonGraph} />
        </details>
      {/key}
      {#key chapter}
        <details bind:open={openPractice}>
          <summary>Tutorial exercise · {c.title}</summary>
          <div class="ex">
            <p>{c.task}</p>
            <button class="btn" onclick={() => exercise = !exercise}>{exercise ? 'Show lesson graph' : 'Show exercise graph'}</button>
            {#if chapter === 16}<Portfolio {data} bind:view />{:else}<Practice {data} id={chapter} bind:view />{/if}
          </div>
        </details>
        <CourseQuery {data} initial={chapter === 1 ? 1 : chapter === 4 ? 2 : chapter === 7 ? 3 : 0} />
      {/key}
    </Study>
  {/if}
{:catch error}
  <p role="alert">{error.message}</p>
{/await}
