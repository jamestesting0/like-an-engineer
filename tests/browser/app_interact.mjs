// Real mouse, touch and key input, the way a person uses the app (Chrome DevTools protocol): on the map, drag to move
// from empty canvas and from on top of a part, click a part, zoom buttons, Fit, Ctrl + wheel, moving the map again
// after selecting a part on a busy map, double-click and Tab on a busy map, double-click and click in one column; a
// flow step opens its part; checking what the agent recorded; a study being written. Then at phone width: the menu, a
// decision, a map part, a flow scrolled sideways, tap target sizes.
// Usage: node app_interact.mjs <login-url>
import { spawn } from 'node:child_process';
import { mkdtempSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [login] = process.argv.slice(2);
const CHROME = process.env.CHROME || [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
if (!CHROME) { console.log('SKIP no Chrome'); process.exit(0); }
const port = 9800 + Math.floor(Math.random() * 150);
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), 'lae-chrome-'))}`,
  '--no-first-run', ...(process.platform === 'linux' ? ['--no-sandbox'] : []), '--no-default-browser-check', '--window-size=1440,1000', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let target;
for (let i = 0; i < 300 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page'); } catch { await sleep(100); }
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let seq = 0; const pending = new Map(); const errors = [];
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
});
const send = (method, params = {}) => new Promise(r => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async expr => (await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: login });
for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) break; }

const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1, ...extra });
async function drag(x, y, dx, dy) {
  await mouse('mousePressed', x, y);
  for (let i = 1; i <= 8; i++) { await mouse('mouseMoved', x + dx * i / 8, y + dy * i / 8); await sleep(15); }
  await mouse('mouseReleased', x + dx, y + dy); await sleep(120);
}
async function click(x, y) { await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); await sleep(250); }
async function dblclick(x, y) {
  await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y);
  await mouse('mousePressed', x, y, { clickCount: 2 }); await mouse('mouseReleased', x, y, { clickCount: 2 }); await sleep(300);
}
async function tap(x, y) {
  await send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
  await send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await sleep(400);
}
async function key(k, code, vk, modifiers = 0) {
  const base = { key: k, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk, modifiers };
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base }); await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base }); await sleep(120);
}
const center = async sel => { await run(`document.querySelector(${JSON.stringify(sel)})?.scrollIntoView({block:'center'})`); await sleep(150); const r = await rect(sel); return r && [r[0] + r[2] / 2, r[1] + r[3] / 2]; };
// An action is done when the page stops saving (`aria-busy`) and has re-rendered.
const settle = async () => { await sleep(300); for (let i = 0; i < 100; i++) { if (!await run(`document.getElementById('main').hasAttribute('aria-busy')`)) break; await sleep(100); } await sleep(300); };
const cam = () => run(`(() => { const t = document.getElementById('cam')?.getAttribute('transform') || ''; const m = t.match(/translate\\(([-\\d.]+) ([-\\d.]+)\\) scale\\(([-\\d.]+)\\)/); return m ? m.slice(1).map(Number) : null; })()`);
const rect = sel => run(`(() => { const r = document.querySelector(${JSON.stringify(sel)})?.getBoundingClientRect(); return r ? [r.left, r.top, r.width, r.height] : null; })()`);
const go = async hash => { await run(`location.hash = ${JSON.stringify(hash)}`); await sleep(500); };
let fail = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' :: ' + detail}`); if (!ok) fail++; };

// --- the parts map ---
await go('#/map/root');
const edges = await run(`D.scopes.root.edges.length`);
check('the test map is busy enough to redraw on selection', edges > 8, `only ${edges} connections`);
const cv = await rect('#canvas');
let before = await cam();
await drag(cv[0] + 24, cv[1] + cv[3] - 24, 140, -60);   // empty canvas near the bottom-left corner
let after = await cam();
check('drag on empty canvas moves the map', after && Math.abs(after[0] - before[0] - 140) < 2 && Math.abs(after[1] - before[1] + 60) < 2, `${before} → ${after}`);

const ids = await run(`[...document.querySelectorAll('#canvas g.node')].map(n => n.dataset.node)`);
const selected = await run(`document.querySelector('#canvas g.node.sel')?.dataset.node`);
const other = ids.find(id => id !== selected);
let nr = await rect(`#canvas g.node[data-node="${other}"] rect`);
before = await cam();
await drag(nr[0] + nr[2] / 2, nr[1] + nr[3] / 2, -90, 40);
after = await cam();
check('drag that starts on a part moves the map', after && Math.abs(after[0] - before[0] + 90) < 2, `${before} → ${after}`);
check('…and doesn\'t select that part', await run(`document.querySelector('#canvas g.node.sel')?.dataset.node`) === selected);
check('dragging selects no text', await run(`String(getSelection())`) === '');

nr = await rect(`#canvas g.node[data-node="${other}"] rect`);
await click(nr[0] + nr[2] / 2, nr[1] + nr[3] / 2);
check('click on a part selects it', await run(`document.querySelector('#canvas g.node.sel')?.dataset.node`) === other);
check('…and its details show beside the map', (await run(`document.getElementById('compdetail').querySelector('h2')?.textContent`)) === (await run(`D.comps[${JSON.stringify(other)}].title`)));
check('…and the address names it', (await run(`location.hash`)).endsWith('/' + other));

before = await cam();
await drag(cv[0] + 24, cv[1] + cv[3] - 24, 80, 30);
after = await cam();
check('after selecting a part (map redrawn), drag still moves the map', after && Math.abs(after[0] - before[0] - 80) < 2, `${before} → ${after}`);

const label = () => run(`document.getElementById('zoomlbl').textContent`);
let z0 = await label();
let zb = await rect('[data-zoom="1"]'); await click(zb[0] + zb[2] / 2, zb[1] + zb[3] / 2);
check('zoom in button', parseInt(await label()) > parseInt(z0), `${z0} → ${await label()}`);
z0 = await label();
zb = await rect('[data-zoom="-1"]'); await click(zb[0] + zb[2] / 2, zb[1] + zb[3] / 2);
check('zoom out button', parseInt(await label()) < parseInt(z0), `${z0} → ${await label()}`);
z0 = await label();
await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: cv[0] + cv[2] / 2, y: cv[1] + cv[3] / 2, deltaX: 0, deltaY: -240, modifiers: 2 });
await sleep(150);
check('Ctrl + wheel zooms', parseInt(await label()) > parseInt(z0), `${z0} → ${await label()}`);
before = await cam();
const fb = await rect('[data-fit]'); await click(fb[0] + fb[2] / 2, fb[1] + fb[3] / 2);
after = await cam();
check('Fit resets the view', after && (after[0] !== before[0] || after[2] !== before[2]), `${before} → ${after}`);

// A busy map once drew only the selected part's connections, so the rest looked like unrelated boxes; Fit measured
// only the parts, cutting off the lines that run above the top row; and selecting a part redrew the map, so a
// double-click's second click landed on a new copy and no double-click happened.
const sel = await run(`document.querySelector('#canvas g.node.sel').dataset.node`);
const lines = await run(`[...document.querySelectorAll('#canvas path.edge')].map(p => [p.dataset.a, p.dataset.b, p.classList.contains('dim')])`);
check('a busy map draws every connection', lines.length === edges, `${lines.length} of ${edges}`);
check('…the selected part\'s in full and the others faintly', lines.every(([a, b, dim]) => dim === (a !== sel && b !== sel)), JSON.stringify(lines));
// Lines between columns run through the gap above the top row, so Fit must leave room above the parts for them.
const lineTop = await run(`(() => { const k = UI.cam.root; return k.y + Math.min(...routes(D.scopes.root).flat().map(p => p[1])) * k.k; })()`);
check('after Fit no connection is cut off at the top', lineTop >= 0, `the highest line is at ${lineTop} px`);
await run(`document.addEventListener('dblclick', e => { window.dblOn = e.target.closest?.('g.node')?.dataset.node || null; })`);
const twice = await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect();
  const n = [...document.querySelectorAll('#canvas g.node:not(.sel)')].find(n => { const r = n.getBoundingClientRect(); return r.left > c.left && r.right < c.right && r.top > c.top && r.bottom < c.bottom; });
  const r = n.querySelector('rect').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, n.dataset.node]; })()`);
await dblclick(twice[0], twice[1]);
check('double-click on a part of a busy map reaches that part', await run('window.dblOn') === twice[2], `${await run('window.dblOn')} ≠ ${twice[2]}`);
check('…and selects it', await run(`document.querySelector('#canvas g.node.sel')?.dataset.node`) === twice[2]);

// --- one column (1080 px or less) ---
// A click on a part scrolls the page to its details below the map. Done at once, that moved the part from under the
// pointer before a double-click's second click, so the double-click never reached it (or reached a link that moved there).
await send('Emulation.setDeviceMetricsOverride', { width: 1000, height: 800, deviceScaleFactor: 1, mobile: false });
await go('#/map/root');
await run(`window.scrollTo(0, 0)`); await sleep(150);
const fit1 = await rect('[data-fit]'); await click(fit1[0] + fit1[2] / 2, fit1[1] + fit1[3] / 2);
const inView = `(() => { const c = document.getElementById('canvas').getBoundingClientRect();
  const n = [...document.querySelectorAll('#canvas g.node:not(.sel)')].find(n => { const r = n.querySelector('rect').getBoundingClientRect();
    return !n.dataset.ctx && r.left > c.left && r.right < c.right && r.top > c.top && r.bottom < Math.min(c.bottom, innerHeight); });
  if (!n) return null; const r = n.querySelector('rect').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, n.dataset.node]; })()`;
const one = await run(inView);
check('one column: a part is in view', !!one);
if (one) {
  await run('window.dblOn = null');
  await dblclick(one[0], one[1]);
  check('one column: double-click on a part reaches that part', await run('window.dblOn') === one[2], `${await run('window.dblOn')} ≠ ${one[2]}`);
  await run(`window.scrollTo(0, 0)`); await sleep(150);
  const other = await run(inView);
  if (other) { await click(other[0], other[1]); await sleep(700); }
  check('one column: a click on a part still brings its details into view', !!other && await run(`(() => { const t = document.getElementById('ct'), r = t.getBoundingClientRect();
    return t.textContent === D.comps[${JSON.stringify(other?.[2])}].title && r.top >= 0 && r.bottom <= innerHeight; })()`));
}
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

// --- a flow ---
const flow = await run(`D.flows.find(f => f.steps.some(s => D.comps[s.c]))?.id`);
if (flow) {
  await go(`#/map/flows/${flow}`);
  await run(`UI.flowView = 'map'; render(true)`); await sleep(300);
  // The first step whose box is in view (a long flow scrolls sideways), and the part its link opens.
  const [step, part] = await run(`(() => { const w = document.querySelector('.flowwrap').getBoundingClientRect();
    for (const a of document.querySelectorAll('.flowwrap a')) { const box = a.querySelector('.fstep rect'); if (!box) continue;
      const r = box.getBoundingClientRect(); if (r.left >= w.left && r.right <= w.right) return [[r.left, r.top, r.width, r.height], a.getAttribute('href').split('/').pop()]; }
    return [null, null]; })()`);
  check('a flow step is in view', !!step);
  if (step) {
    await click(step[0] + step[2] / 2, step[1] + step[3] / 2); await sleep(400);
    check('click on a flow step opens its part', (await run(`location.hash`)).endsWith('/' + part), await run(`location.hash`));
    check('…with that part selected on the map', await run(`document.querySelector('#canvas g.node.sel')?.dataset.node`) === part);
  }
}

// --- Needs you ---
// "Check what your agent recorded" once listed every statement, each with two buttons: a wall on a busy project.
await go('#/needs');
const recorded = await run('D.acks.map(a => a.id)'), listed = await run(`[...document.querySelectorAll('[data-ackyes]')].map(b => b.dataset.ackyes)`);
check('the sample has more statements to check than are shown at first', recorded.length > 3, String(recorded.length));
check('what the agent recorded shows three at first, then "Show n more"', listed.length === 3 && await run(`document.querySelector('[data-ackmore]')?.textContent`) === `Show ${recorded.length - 3} more`, `${listed.length} shown`);
const allRight = await center('[data-ackall]');
if (allRight) { await click(...allRight); await settle(); }
const still = await run('D.acks.map(a => a.id)');
check('"All correct" confirms exactly the ones shown', !!allRight && still.length === recorded.length - 3 && !still.some(id => listed.includes(id)), `${recorded} → ${still}`);
// Earlier suites may have used up the sample's "Not now" items, so measure the same button as the page renders it.
check('"Not now" looks like a link', await run(`(() => { const b = document.querySelector('[data-defer]') || Object.assign(document.createElement('button'), {className: 'linkbtn small', textContent: 'Not now'});
  if (!b.isConnected) document.querySelector('#main').append(b); const u = getComputedStyle(b).textDecorationLine; if (!b.dataset.defer) b.remove(); return u; })()`) === 'underline');

// --- other pages ---
await go('#/studies/should-the-bakery-take-card-payments');
check('a study being written says so, not "Set aside"', await run(`(() => { const t = document.querySelector('#main .head').innerText; return t.includes('Being written') && !t.includes('Set aside'); })()`));
check('…and shows no empty panels', await run(`!document.querySelector('#main .panel')`));
await go('#/features/new');
check('with the idea form open, saving it is the one primary action', await run(`[...document.querySelectorAll('#main .btn.primary')].filter(b => b.offsetParent).length`) === 1);

// --- phone ---
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
await go('#/home');
const isOpen = () => run(`document.getElementById('side').classList.contains('open')`);
const mb = await rect('#menu'), [mx, my] = [mb[0] + mb[2] / 2, mb[1] + mb[3] / 2];
await tap(mx, my);
check('phone: the menu opens', await isOpen());
check('…with a scrim behind it', await run(`getComputedStyle(document.getElementById('scrim')).display`) === 'block');
check('…without covering its own button', await run(`!!document.elementFromPoint(${mx}, ${my})?.closest('#menu')`));
await tap(370, 600);
check('phone: a tap beside the menu closes it', !await isOpen());
await tap(mx, my); await tap(mx, my);
check('phone: the menu\'s own button closes it', !await isOpen());

await go('#/decisions');
const first = await run(`document.querySelector('.ld .list a .t').textContent`), row = await center('.ld .list a');
await tap(...row);
check('phone: tapping a decision shows it at the top of the screen', await run(`(() => { const h = document.querySelector('#main h1'), r = h.getBoundingClientRect(); return h.textContent === ${JSON.stringify(first)} && r.top >= 0 && r.bottom <= innerHeight; })()`), await run(`location.hash + ' ' + document.querySelector('#main h1')?.textContent`));
const back = await center('#main .crumb');
if (back) await tap(...back);
check('…with a way back to the list', !!back && await run(`location.hash`) === '#/decisions' && await run(`document.querySelectorAll('.ld .list a').length`) > 0);

await go('#/map/root');
await tap(...await center('[data-mapview="canvas"]'));
await tap(...await center('[data-fit]'));
await run(`window.scrollTo(0, 0)`); await sleep(200);   // the page as it opens, where the details start near the bottom
const part = await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect(), mid = r => [r.left + r.width / 2, r.top + r.height / 2];
  const n = [...document.querySelectorAll('#canvas g.node:not(.sel)')].find(n => { const [x, y] = mid(n.querySelector('rect').getBoundingClientRect()); return x > c.left + 10 && x < c.right - 10 && y > Math.max(c.top, 80) + 10 && y < Math.min(c.bottom, innerHeight) - 10; });
  return n ? [...mid(n.querySelector('rect').getBoundingClientRect()), n.dataset.node] : null; })()`);
check('phone: a part is on the canvas to tap', !!part);
if (part) await tap(part[0], part[1]);
check('phone: tapping a map part brings its details into view', await run(`(() => { const t = document.getElementById('ct'), r = t.getBoundingClientRect(); return t.textContent === D.comps[${JSON.stringify(part[2])}].title && r.top >= 64 && r.bottom <= innerHeight; })()`),
  await run(`Math.round(document.getElementById('ct').getBoundingClientRect().top) + ' ' + document.getElementById('ct').textContent`));

if (flow) {
  await go(`#/map/flows/${flow}`);
  await tap(...await center('[data-flowview="map"]'));
  const fw = await rect('.flowwrap');
  await drag(fw[0] + fw[2] - 20, fw[1] + 50, -200, 0);
  check('phone: a flow scrolled sideways keeps its lane names in view', await run(`(() => { const w = document.querySelector('.flowwrap'), t = w.querySelector('.lanelab text').getBoundingClientRect();
    return w.scrollLeft > 0 && t.left >= w.getBoundingClientRect().left; })()`), await run(`document.querySelector('.flowwrap').scrollLeft`));
}

// The options compare by row on a phone: each row (Money, What could go wrong, …) is named once and lists every
// option by name, one below the other. (This once looked for the old table's rows, found none and passed.)
await go('#/studies/how-should-the-bakery-get-new-orders/options');
const cmp = await run(`(() => { const names = [...document.querySelectorAll('table.cmp thead th')].map(th => th.textContent);
  return { names, rows: [...document.querySelectorAll('table.cmp tbody tr')].map(tr => { const th = tr.querySelector('th'), tds = [...tr.querySelectorAll('td')];
    return { row: th.innerText, shown: th.getBoundingClientRect().height > 0, labels: tds.map(td => getComputedStyle(td, '::before').content),
      stacked: tds.every((td, i) => !i || td.getBoundingClientRect().top >= tds[i - 1].getBoundingClientRect().bottom) }; }) }; })()`);
check('phone: the options compare row by row, each row naming every option', cmp.names.length === 3 && cmp.rows.length >= 6
  && cmp.rows.some(r => r.row === 'What could go wrong') && cmp.rows.every(r => r.shown && r.stacked && r.labels.length === cmp.names.length
    && r.labels.every((l, i) => l === JSON.stringify(cmp.names[i] + ': '))), JSON.stringify(cmp));

// Links and disclosures, not only link-styled buttons: crumbs, "See all", rows, "Files" were 20 to 23 px tall. (A
// screenshot's link is the picture, and the sample's pictures are 1-pixel stand-ins, so the entry has none.)
const small = [], decision = await run('D.decisions[0].id'), entryId = await run('D.log.find(l => !l.image).id');
for (const page of ['#/home', '#/needs', '#/guide', '#/features/order-a-cake/req/ORD-1', '#/plans/ORD', '#/notes', `#/decisions/${decision}`,
  '#/map/root', `#/activity/${entryId}`, '#/studies/how-should-the-bakery-get-new-orders/evidence']) {
  await go(page);
  small.push(...(await run(`[...document.querySelectorAll('#main .btn, #menu')].filter(b => b.offsetParent && b.getBoundingClientRect().height < 44).map(b => b.textContent.trim() || b.getAttribute('aria-label'))
    .concat([...document.querySelectorAll('#main a, #main summary, #main button.linkbtn')].filter(el => !el.closest('svg') && el.getClientRects().length && el.getBoundingClientRect().height < 24).map(el => el.textContent.trim()))`))
    .map(x => `${page} “${x}”`));
}
check('phone: buttons are at least 44 px tall, and links and disclosures at least 24 px', !small.length, small.join(', '));

// Last at phone width: headless Chrome stops answering touch input after a key press.
await tap(mx, my);
await key('Escape', 'Escape', 27);
check('phone: Escape closes the menu and returns to its button', !await isOpen() && await run(`document.activeElement.id`) === 'menu');

// --- keyboard on a busy map ---
// A part the keyboard reaches off the visible canvas used to stay out of sight.
await send('Emulation.setTouchEmulationEnabled', { enabled: false });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
await go('#/map/root');
await run(`UI.mapView = 'canvas'; render(true)`); await sleep(300);
for (let i = 0; i < 6; i++) { const z = await rect('[data-zoom="1"]'); await click(z[0] + z[2] / 2, z[1] + z[3] / 2); }
await run(`document.querySelector('[data-fit]').focus()`);
const unseen = [];
for (let i = 0; i < ids.length; i++) {
  await key('Tab', 'Tab', 9);
  const at = await run(`(() => { const n = document.activeElement.closest?.('g.node'); if (!n) return null; const a = n.querySelector('rect').getBoundingClientRect(), c = document.getElementById('canvas').getBoundingClientRect();
    return [n.dataset.node, a.left >= c.left - 1 && a.right <= c.right + 1 && a.top >= c.top - 1 && a.bottom <= c.bottom + 1]; })()`);
  if (at && !at[1]) unseen.push(at[0]);
}
check('Tab brings each part it reaches into view', !unseen.length, unseen.join(', '));
check('no script errors', !errors.length, errors.join(' | '));
ws.close(); chrome.kill();
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
