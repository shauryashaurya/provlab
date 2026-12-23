# End-to-end: serves dist/ with vite preview; W3C URLs answered from a local clone at the pinned commit
import subprocess, time, re, sys, os
from playwright.sync_api import sync_playwright
COMMIT = 'aa82bd71b6bb1f7b735bf3f7f5b948fae87764f0'
REPO = os.environ.get('PROV_REPO', '/tmp/w3cprov') + '/'
RAWP = f'https://raw.githubusercontent.com/w3c/prov/{COMMIT}/'
CHROME = os.environ.get('CHROME_PATH', '/usr/bin/google-chrome')
srv = subprocess.Popen(['node', 'node_modules/vite/bin/vite.js', 'preview', '--port', '4173', '--strictPort'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
import socket
for _ in range(100):
    try: socket.create_connection(('localhost', 4173), 0.2).close(); break
    except OSError: time.sleep(0.2)
reqs, blocked = [], []
fail_w3 = [False]
def route(r):
    u = r.request.url; reqs.append(u)
    if u.startswith('http://localhost:4173'): return r.continue_()
    if u == 'https://www.w3.org/ns/prov.ttl' and fail_w3[0]: return r.abort()
    if u == 'https://www.w3.org/ns/prov.ttl':
        return r.fulfill(path=REPO + 'namespace/releases/prov-20130430/prov.ttl', headers={'content-type': 'text/turtle', 'access-control-allow-origin': '*'})
    if u.startswith(RAWP):
        p = REPO + '' + u[len(RAWP):]
        try: return r.fulfill(path=p, headers={'content-type': 'text/plain', 'access-control-allow-origin': '*'})
        except Exception: return r.fulfill(status=404, body='404', headers={'access-control-allow-origin': '*'})
    blocked.append(u); r.abort()
fails = []
ORDER_JS = """() => { const pos = new Map([...document.querySelectorAll('svg.graph g.n')].map(e => { const m = e.getAttribute('transform').match(/translate\\(([-\\d.]+),([-\\d.]+)\\)/); return [e.dataset.id, document.querySelector('button[aria-label="Top to bottom layout"]').getAttribute('aria-pressed') === 'true' ? +m[2] : +m[1]]; }));
  const L = [...document.querySelectorAll('svg.graph g.l')].filter(e => e.dataset.inferred === '0' && !e.classList.contains('ag'));
  return [L.filter(e => pos.get(e.dataset.target) < pos.get(e.dataset.source)).length, L.length]; }"""
OVERLAP_JS = """() => { const r = [...document.querySelectorAll('svg.graph g.n .shape')].map(e => e.getBoundingClientRect()); let c = 0;
  for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) if (r[i].left < r[j].right && r[j].left < r[i].right && r[i].top < r[j].bottom && r[j].top < r[i].bottom) c++; return c; }"""
INVIEW_JS = """() => { const s = document.querySelector('svg.graph').getBoundingClientRect(); return [...document.querySelectorAll('svg.graph g.n')].every(e => { const r = e.getBoundingClientRect(); return r.left >= s.left - 1 && r.right <= s.right + 1 && r.top >= s.top - 1 && r.bottom <= s.bottom + 1; }); }"""
def settle(pg):
    pg.wait_for_function("document.querySelector('svg.graph') && document.querySelector('svg.graph').dataset.settled === '1'", timeout=20000)
    pg.wait_for_timeout(120)
def graph_checks(pg):
    settle(pg)
    nodes = pg.locator('svg.graph g.n')
    expect(nodes.count() >= 10, f'graph renders {nodes.count()} nodes')
    ok, n = pg.evaluate(ORDER_JS)
    expect(ok == n, f'first view: {ok}/{n} causal edges point to the earlier node')
    expect(pg.evaluate(OVERLAP_JS) == 0, 'first view: no nodes overlap')
    expect(pg.evaluate(INVIEW_JS), 'first view: the whole graph fits the panel')
    vt0 = pg.get_attribute('svg.graph g.viewport', 'transform')
    pg.locator('button[aria-label="Zoom in"]').click(); pg.wait_for_timeout(100)
    expect(pg.get_attribute('svg.graph g.viewport', 'transform') != vt0, 'zoom in button changes the view')
    pg.locator('button[aria-label="Fit"]').click(); pg.wait_for_timeout(100)
    expect(pg.evaluate(INVIEW_JS), 'fit button returns the whole graph to view')
    box = pg.locator('svg.graph').bounding_box()
    vt1 = pg.get_attribute('svg.graph g.viewport', 'transform')
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + 30); pg.mouse.wheel(0, -400); pg.wait_for_timeout(200)
    expect(pg.get_attribute('svg.graph g.viewport', 'transform') != vt1, 'scroll wheel zooms the viewport')
    pg.locator('button[aria-label="Fit"]').click(); pg.wait_for_timeout(100)
    for label, ext in (('SVG', 'svg'), ('PNG', 'png')):
        pg.locator('button', has_text='Save').first.click()
        with pg.expect_download(timeout=8000) as d:
            pg.locator('[role=menuitem]', has_text=label).click()
        path = d.value.path(); data = open(path, 'rb').read()
        good = (b'<svg' in data and b'crimeData' in data) if ext == 'svg' else data[:4] == b'\x89PNG'
        expect(good and d.value.suggested_filename.endswith('.' + ext), f'save {label}: {d.value.suggested_filename}, {len(data)} bytes')
    pg.locator('button[aria-label="Top to bottom layout"]').click(); settle(pg); pg.wait_for_timeout(200)
    expect(pg.evaluate(OVERLAP_JS) == 0 and pg.evaluate(INVIEW_JS), 'top-to-bottom layout: no overlap, fits the panel')
    pg.locator('button[aria-label="Left to right layout"]').click(); settle(pg); pg.wait_for_timeout(200)
    node = pg.locator('svg.graph g.n', has_text='crimeData')
    b0 = node.bounding_box()
    pg.mouse.move(b0['x'] + b0['width'] / 2, b0['y'] + b0['height'] / 2); pg.mouse.down()
    pg.mouse.move(b0['x'] + b0['width'] / 2 + 60, b0['y'] + b0['height'] / 2 + 40, steps=8); pg.mouse.up(); pg.wait_for_timeout(100)
    b1 = node.bounding_box()
    expect('pinned' in node.get_attribute('class') and abs(b1['x'] - b0['x']) > 30, f'dragging crimeData moves it (dx={b1["x"] - b0["x"]:.0f})')
    pg.locator('button[aria-label="Reset layout"]').click(); pg.wait_for_timeout(200)
    other = pg.locator('svg.graph g.n', has_text='government')
    other.hover(); pg.wait_for_timeout(120)
    expect(pg.locator('svg.graph g.n.dim').count() > 0, f'hover dims non-neighbours ({pg.locator("svg.graph g.n.dim").count()} dimmed)')
    pg.mouse.move(box['x'] + 4, box['y'] + 4)
    pg.locator('svg.graph g.n', has_text='bar_chart').click(); pg.wait_for_timeout(150)
    up = pg.evaluate("() => [...document.querySelectorAll('svg.graph g.n.up')].map(e => e.dataset.label).sort()")
    expect('crimeData' in up and 'nationalRegionsList' in up, f'selecting bar_chart marks its history upstream: {up}')
    expect(pg.locator('.side div.sel').count() == 1, 'selection panel lists the node statements')
    pg.locator('.sel button[aria-label="Clear selection"]').click(); pg.wait_for_timeout(120)
    expect(pg.locator('svg.graph g.n.up').count() == 0, 'clearing the selection clears the lineage')
    pg.evaluate("() => document.querySelector('svg.graph g.l').dispatchEvent(new MouseEvent('click', {bubbles: true}))")
    pg.wait_for_timeout(150)
    expect(pg.locator('.side .whybox').count() >= 1, 'selecting an edge opens the explanation')
    pg.locator('button[aria-label="Full view"]').click(); pg.wait_for_timeout(250)
    gv = pg.locator('.gv').bounding_box()
    expect(gv['width'] == pg.viewport_size['width'], 'full view fills the window')
    pg.locator('button[aria-label="Exit full view"]').click(); pg.wait_for_timeout(150)
FOOTER = 'W3C PROV explorer by SHAURYA AGARWAL \u00a9 2026'
def footer_check(pg, where):
    f = pg.locator('footer')
    box = f.bounding_box()
    vp = pg.viewport_size
    align = pg.evaluate("getComputedStyle(document.querySelector('footer')).textAlign")
    expect(f.text_content().strip() == FOOTER and abs(box['y'] + box['height'] - vp['height']) < 2 and align == 'right', f'footer at bottom right: {where}')
def source_checks(pg):
    pg.locator('.pill').click(); pg.wait_for_selector('.w3c')
    expect('w3.org namespace document' in pg.locator('.w3c').text_content(), 'W3C panel names the loaded source')
    n = len([u for u in reqs if u == 'https://www.w3.org/ns/prov.ttl'])
    pg.locator('.w3c button', has_text='Load from W3C').click(); pg.wait_for_function("!document.querySelector('.w3c button').disabled")
    expect(len([u for u in reqs if u == 'https://www.w3.org/ns/prov.ttl']) == n + 1, 'Load from W3C fetches prov.ttl again')
    fail_w3[0] = True
    pg.locator('.w3c button', has_text='Load from W3C').click(); pg.wait_for_selector('.perr')
    fail_w3[0] = False
    expect('unchanged' in pg.locator('.perr').text_content() and '133 terms' in pg.locator('.pill').text_content(), 'a failed W3C load reports it and keeps the current ontology')
    pg.locator('.w3c button', has_text='release copy').click(); pg.wait_for_function("document.querySelector('.w3c dd').textContent.includes('release')")
    expect('prov-20130430' in pg.locator('.w3c').text_content(), 'the W3C release copy loads')
    pg.locator('.w3c button', has_text='Load from W3C').click(); pg.wait_for_function("document.querySelector('.w3c dd').textContent.includes('namespace')")
    pg.keyboard.press('Escape')
def responsive_checks(b):
    ctx = b.new_context(viewport={'width': 1600, 'height': 1000}, accept_downloads=True)
    pg = ctx.new_page(); pg.route('**/*', route); pg.goto('http://localhost:4173/#t1-1'); pg.wait_for_selector('svg.graph g.n', timeout=20000); settle(pg)
    seps = pg.locator('[role=separator]')
    expect(seps.count() == 2, 'desktop has two resize handles')
    nav0 = pg.locator('nav.nav').bounding_box()['width']; lab0 = pg.locator('aside.lab').bounding_box()['width']
    s = seps.nth(0).bounding_box(); pg.mouse.move(s['x'] + 3, 400); pg.mouse.down(); pg.mouse.move(s['x'] + 83, 400, steps=5); pg.mouse.up()
    expect(pg.locator('nav.nav').bounding_box()['width'] > nav0 + 60, 'dragging resizes the lesson list')
    s = seps.nth(1).bounding_box(); pg.mouse.move(s['x'] + 3, 400); pg.mouse.down(); pg.mouse.move(s['x'] - 150, 400, steps=5); pg.mouse.up(); pg.wait_for_timeout(200)
    lab1 = pg.locator('aside.lab').bounding_box()['width']
    expect(lab1 > lab0 + 80, f'dragging resizes the graph panel ({lab0:.0f} to {lab1:.0f})')
    expect(pg.evaluate(INVIEW_JS), 'graph refits after the panel is resized')
    pg.reload(); pg.wait_for_selector('svg.graph g.n', timeout=20000)
    expect(abs(pg.locator('aside.lab').bounding_box()['width'] - lab1) < 4, 'panel sizes persist across reload')
    for hash_ in ('#discover/3', '#course/2/4', '#t0-1', '#t1-1'):
        pg.goto('http://localhost:4173/' + hash_)
        pg.wait_for_timeout(350)
        settle(pg)
        expect(abs(pg.locator('aside.lab').bounding_box()['width'] - lab1) < 4,
               f'{hash_}: reuses the graph width')
        expect(pg.locator('.toc button.cur').count() == 1 and pg.locator('.ws .split').count() == 2,
               f'{hash_}: one current lesson and two separators')
    pg.evaluate("localStorage.clear()")
    for (w, h, name) in ((1024, 768, 'tablet'), (390, 844, 'phone')):
        pg.set_viewport_size({'width': w, 'height': h})
        for hash_ in ('#t0-1', '#t0-14', '#t1-4', '#t5-1', '#t5-10', '#t6-6', '#t6-12', '#t7-10', '#t16-1', '#t16-11', '#course/1/2', '#course/16/1', '#discover', '#discover/7', '#discover/10'):
            pg.goto('http://localhost:4173/' + hash_); pg.wait_for_selector('.lesson h2', timeout=20000); pg.wait_for_timeout(500)
            footer_check(pg, f'{name} {hash_}')
            wide = pg.evaluate("() => document.documentElement.scrollWidth > innerWidth || document.body.scrollWidth > innerWidth")
            inner = pg.evaluate("() => { const m = document.querySelector('main.pane'); return m.scrollWidth > m.clientWidth + 1; }")
            expect(not wide and not inner, f'{name} {hash_}: no sideways scroll')
        if name == 'phone':
            pg.goto('http://localhost:4173/#t1-1'); pg.wait_for_selector('.lesson h2', timeout=20000)
            pg.locator('.tabs button', has_text='Graph').click(); pg.wait_for_selector('svg.graph g.n', timeout=20000); settle(pg); pg.wait_for_timeout(350)
            expect(pg.evaluate(INVIEW_JS) and pg.evaluate(OVERLAP_JS) == 0, 'phone: graph tab fits with no overlap')
            pg.screenshot(path='test/shot-phone-graph.png')
            pg.locator('.tabs button', has_text='Lessons').click(); pg.wait_for_timeout(100)
            pg.locator('.toc button').nth(1).click(); pg.wait_for_timeout(250)
            expect(pg.locator('.lesson h2').text_content().startswith('Trace'), 'phone: choosing a lesson returns to the reading view')
    ctx.close()
def expect(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond: fails.append(msg)
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
        pg = b.new_page(viewport={'width': 1600, 'height': 1000}, accept_downloads=True)
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_FAILED' not in m.text and 'net::' not in m.text else None)
        pg.route('**/*', route)
        pg.goto('http://localhost:4173/')
        pg.wait_for_selector('.toc button.cur', timeout=15000)
        print('ONTOLOGY:', pg.text_content('.pill'))
        # tier 0
        print('TIER 0')
        for i in range(pg.locator('.toc button').count()):
            pg.locator('.toc button').nth(i).click(); pg.wait_for_timeout(120)
            goals = pg.locator('.goals li')
            for g in range(goals.count()):
                if goals.nth(g).locator('.tick').text_content() != 'Done':
                    goals.nth(g).locator('button').click(); pg.wait_for_timeout(150)
                expect(goals.nth(g).locator('.tick').text_content() == 'Done', f'L{i+1} goal {g+1} reaches Done')
        pg.locator('.toc button').nth(1).click(); pg.wait_for_timeout(150)
        pg.locator('.concepts button').first.click(); pg.wait_for_timeout(150)
        pg.locator('.card').first.locator('button', has_text='Official example').click(); pg.wait_for_timeout(400)
        expect('prov:Activity' in pg.locator('.card pre.ex').first.text_content(), 'official example for prov:Activity loads into the term drawer')
        pg.locator('.drawer button[aria-label="Close"]').click(); pg.wait_for_timeout(100)
        expect(not any(u.endswith('.wasm') for u in reqs), 'no WebAssembly requested while in tier 0')
        pg.screenshot(path='test/shot-t0.png')
        # tiers 1, 2 and 7 (button positions 1, 2, 3)
        footer_check(pg, 'desktop, tier 0')
        source_checks(pg)
        for t in range(1, pg.locator('.tiers button').count()):
            pg.locator('.tiers button').nth(t).click(); pg.wait_for_timeout(300)
            print(f'TIER {t}')
            pg.wait_for_selector('.side .muted', timeout=20000)
            footer_check(pg, f'desktop, tutorial {t}')
            for i in range(pg.locator('.toc button').count()):
                pg.locator('.toc button').nth(i).click()
                pg.wait_for_function("document.querySelector('.side .muted') && document.querySelector('.side .muted').textContent.includes('quads')", timeout=20000)
                pg.wait_for_timeout(200)
                for fx in range(pg.locator('.fix button').count()):
                    pg.locator('.fix button').first.click(); pg.wait_for_timeout(700)
                files = pg.locator('.files li')
                errs_left = [files.nth(k).text_content()[:80] for k in range(files.count()) if 'Parse error' in files.nth(k).text_content()]
                expect(not errs_left, f'T{t} L{i+1}: all source files parse ({files.count()} files) {errs_left}')
                inf = pg.locator('.side input[type=checkbox]').first
                exs = pg.locator('section.ex')
                for e in range(exs.count()):
                    ex = exs.nth(e)
                    needs = ex.locator('.tag').count() > 0
                    if inf.is_checked() != needs: inf.click(); pg.wait_for_timeout(250)
                    ex.locator('button', has_text='Check answer').click(); pg.wait_for_timeout(150)
                    starter_ok = ex.locator('.ok').count() > 0
                    ex.locator('button', has_text='reference answer').click()
                    ref = ex.locator('pre.code').text_content()
                    ex.locator('textarea').fill(ref)
                    ex.locator('button', has_text='Check answer').click(); pg.wait_for_timeout(200)
                    nrows = ex.locator('table.t tbody tr').count()
                    expect(ex.locator('.ok').count() == 1 and not starter_ok, f'T{t} L{i+1} ex{e+1}{" [inf]" if needs else ""}: starter graded wrong, reference graded correct, {nrows} rows')
                    if needs:
                        inf.click(); pg.wait_for_timeout(250)
                        ex.locator('button', has_text='Check answer').click(); pg.wait_for_timeout(150)
                        expect('needs inference' in ex.text_content(), f'T{t} L{i+1} ex{e+1}: without inference the app asks to switch it on')
                        inf.click(); pg.wait_for_timeout(250)
                if t == 1 and i == 2: pg.screenshot(path='test/shot-t1-l3.png')
                if t == 1 and i == 1: graph_checks(pg)
                if t == 2 and i == 2:
                    if not inf.is_checked(): inf.click()
                    pg.wait_for_selector('.side div.clash', timeout=5000)
                    n_cl = pg.locator('.side div.clash').count(); txt = pg.locator('.side div.clash').first.text_content()
                    print('    clash boxes', n_cl, txt[:90])
                    expect(n_cl == 1 and 'publicationActivity1124' in txt, 'T2 L3: clash on publicationActivity1124 shown with inference')
                    pg.screenshot(path='test/shot-t2-l3.png')
            expect(any(u.endswith('.wasm') for u in reqs), f'WebAssembly loaded once dataset tiers open')
        print('DISCOVERY')
        pg.get_by_role('link', name='Discover rewrites').click()
        def step(n):
            pg.locator('.toc button').nth(n-1).click()
            pg.wait_for_function("n => document.querySelector('.toc .cur .n')?.textContent === String(n)", arg=n)
            settle(pg)
            expect(pg.evaluate(INVIEW_JS) and pg.evaluate(OVERLAP_JS) == 0, f'discovery {n}: graph fits without overlap')
        step(3)
        pg.get_by_text('Reference query', exact=True).click()
        pg.get_by_role('button', name='Use reference query').click()
        pg.get_by_role('button', name='Run query').click()
        pg.get_by_text('urn:provlab:discovery:p0', exact=True).first.wait_for()
        step(11)
        run = pg.get_by_role('button', name='Discover and compare')
        run.click()
        pg.get_by_text('Matched on these rows', exact=True).wait_for()
        expect(pg.locator('.report tbody').first.locator('tr').count() == 6, 'all six rules matched')
        step(18)
        pg.get_by_role('button', name='Change projection').click()
        run.click()
        pg.get_by_text('Prior join removal', exact=False).first.wait_for()
        step(19)
        pg.get_by_role('button', name='Duplicate key', exact=True).click()
        run.click()
        pg.get_by_text('Removing the join would change', exact=False).wait_for()
        expect('Out of scope' in pg.inner_text('main'), 'changed data invalidates the earlier check')
        pg.get_by_text('Edit plans and tables', exact=True).click()
        pg.get_by_role('button', name='Substrait JSON').click()
        run.click()
        pg.get_by_text('Reused from', exact=False).first.wait_for()
        expect('Removing the join would change' in pg.inner_text('main'), 'replay reuses the negative uniqueness check')
        pg.get_by_role('button', name='New case').click()
        run.click()
        pg.get_by_text('Matched on these rows', exact=True).wait_for()
        with pg.expect_download() as saved:
            pg.get_by_role('button', name='Save experiment').click()
        path = str(saved.value.path())
        for args in ([], ['--without-graph']):
            subprocess.run(['node', 'capture/replay.mjs', path, *args], check=True)
        print('RESPONSIVE')
        responsive_checks(b)
        expect(not errs, f'no page errors {errs[:3]}')
        print('BLOCKED (not served):', sorted(set(blocked)))
        b.close()
finally:
    srv.terminate()
print('FAILURES:', len(fails))
sys.exit(1 if fails else 0)
