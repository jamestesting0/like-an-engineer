// How it works, levels and files, in real Chrome on the sample project (web-app.md, How it works): the whole system
// shows its areas and Fit shows every box at 60 % or more; no box text or label is cut; drilling root → area → part's
// files works by double-click, the Open button and Enter, with the breadcrumb and Back restoring the level, the
// selection and the camera; the Files tab filters; and at phone width the level is a list with Show diagram.
// Chrome and its profile are removed however the script ends.
// Usage: node app_map.mjs <login-url>
import { spawn } from 'node:child_process';
import { mkdtempSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [login] = process.argv.slice(2);
const CHROME = process.env.CHROME || [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
if (!CHROME) { console.log('SKIP no Chrome'); process.exit(0); }
const port = 9100 + Math.floor(Math.random() * 150);
const profile = mkdtempSync(join(tmpdir(), 'lae-chrome-'));
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run',
  ...(process.platform === 'linux' ? ['--no-sandbox'] : []), '--no-default-browser-check', '--window-size=1440,900', 'about:blank'], { stdio: 'ignore' });
const cleanup = () => {
  try { chrome.kill('SIGKILL'); } catch {}
  for (let i = 0; i < 5; i++) { try { rmSync(profile, { recursive: true, force: true }); break; } catch {} }  // Windows may hold files a moment
};
process.on('exit', cleanup);
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => process.exit(1));
process.on('uncaughtException', e => { console.log('FAIL the script stopped: ' + (e.stack || e)); process.exit(1); });
process.on('unhandledRejection', e => { console.log('FAIL the script stopped: ' + (e?.stack || e)); process.exit(1); });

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
let fail = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' :: ' + detail}`); if (!ok) fail++; };
const size = async (width, height, mobile = false) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
const load = async () => {
  await send('Page.navigate', { url: login });
  for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) break; }
};
// A level is ready once its boxes are placed (or, for a part's files, once the list is there).
const go = async hash => { await run(`location.hash = ${JSON.stringify(hash)}`); await settle(); };
const settle = async () => { for (let i = 0; i < 50; i++) { await sleep(60); if (await run(`!!document.querySelector('.mstage.placed, #mfiles, .fsecs, .mcards')`)) break; } await sleep(400); };
const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1, ...extra });
const centre = sel => run(`(() => { const r = document.querySelector(${JSON.stringify(sel)})?.getBoundingClientRect(); return r ? [r.left + r.width / 2, r.top + r.height / 2] : null; })()`);
async function click(sel) { const c = await centre(sel); if (!c) return false; await mouse('mousePressed', ...c); await mouse('mouseReleased', ...c); await sleep(300); return true; }
async function dblclick(sel) {
  const c = await centre(sel); if (!c) return false;
  await mouse('mousePressed', ...c); await mouse('mouseReleased', ...c);
  await mouse('mousePressed', ...c, { clickCount: 2 }); await mouse('mouseReleased', ...c, { clickCount: 2 }); await settle(); return true;
}
async function key(k, code, vk) {
  const base = { key: k, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk };
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base }); await send('Input.dispatchKeyEvent', { type: 'char', text: k === 'Enter' ? '\r' : '', ...base });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base }); await settle();
}
const hash = () => run('location.hash');
const crumbs = () => run(`document.querySelector('.crumbs')?.innerText.replace(/\\s+/g, ' ').trim()`);
const selected = () => run(`document.querySelector('#canvas .mbox.sel')?.dataset.part`);
const transform = () => run(`document.getElementById('cam')?.style.transform`);
// Every box and label wholly inside the canvas, at the zoom Fit chose.
const allInView = `(() => { const c = document.getElementById('canvas').getBoundingClientRect();
  const out = [...document.querySelectorAll('#canvas .mbox')].filter(b => { const r = b.getBoundingClientRect(); return r.left < c.left - 1 || r.top < c.top - 1 || r.right > c.right + 1 || r.bottom > c.bottom + 1; });
  return out.map(b => b.dataset.part); })()`;
// Text cut anywhere in a box or a label: content larger than the space it's shown in, or a title that differs from the record.
const cut = `[...document.querySelectorAll('#canvas .mbox .mt, #canvas .mbox .ms, #canvas .mbox .mk, #canvas .mlabel')]
  .filter(el => el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1).map(el => el.textContent)
  .concat([...document.querySelectorAll('#canvas .mbox')].filter(b => b.querySelector('.mt').textContent !== D.comps[b.dataset.part].title).map(b => b.dataset.part))`;
// Drawn geometry, checked as rendered: no two boxes overlap and no label sits on a box.
const overlaps = `(() => { const R = el => el.getBoundingClientRect(), hit = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  const boxes = [...document.querySelectorAll('#canvas .mbox')], labels = [...document.querySelectorAll('#canvas .mlabel')].filter(l => getComputedStyle(l).visibility !== 'hidden'), out = [];
  boxes.forEach((a, i) => boxes.slice(i + 1).forEach(b => { if (hit(R(a), R(b))) out.push(a.dataset.part + ' on ' + b.dataset.part); }));
  labels.forEach(l => boxes.forEach(b => { if (hit(R(l), R(b))) out.push(l.textContent + ' on ' + b.dataset.part); }));
  return out; })()`;

try {
  await send('Runtime.enable'); await send('Page.enable');
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] });
  await size(1440, 900);
  await load();

  // --- the whole system ---
  await go('#/map/root');
  const areas = await run(`children('root')`);
  check('the whole system shows the top-level parts, each once', JSON.stringify((await run(`[...document.querySelectorAll('#canvas .mbox')].map(b => b.dataset.part)`)).sort()) === JSON.stringify(areas.slice().sort()), JSON.stringify(areas));
  check('…with every part inside one of them reachable by opening it', (await run(`Object.keys(D.comps).filter(id => !children('root').includes(id) && !lineage(id).length)`)).length === 0);
  check('the breadcrumb says where you are', await crumbs() === 'Whole system', await crumbs());
  check('connections are labelled with what one part does with the other', (await run(`[...document.querySelectorAll('#canvas .mlabel')].map(l => l.textContent)`)).includes('saves orders in'));
  await click('[data-fit]');
  check('Fit shows every box at 1440×900', (await run(allInView)).length === 0, JSON.stringify(await run(allInView)));
  check('…at 60 % or more', await run(`UI.cam.root.k`) >= 0.6, String(await run(`UI.cam.root.k`)));
  check('no box text or label is cut', (await run(cut)).length === 0, JSON.stringify(await run(cut)));
  check('no boxes overlap and no label sits on a box', (await run(overlaps)).length === 0, JSON.stringify(await run(overlaps)));

  // --- root → area by double-click ---
  await dblclick('#canvas .mbox[data-part="ordering-online"]');
  check('double-click opens a part', await hash() === '#/map/ordering-online', await hash());
  check('…and the breadcrumb follows', await crumbs() === 'Whole system / Ordering online', await crumbs());
  check('parts outside it that connect to it show, faded', JSON.stringify(await run(`[...document.querySelectorAll('#canvas .mbox.out')].map(b => b.dataset.part).sort()`)) === JSON.stringify(['for-the-bakery', 'saved-orders']));
  check('a planned part shows as planned', await run(`document.querySelector('#canvas .mbox[data-part="card-payments"]')?.classList.contains('planned')`) === true);
  await click('[data-fit]');
  check('Fit shows every box of the area at 60 % or more', (await run(allInView)).length === 0 && await run(`UI.cam['ordering-online'].k`) >= 0.6, `${await run(allInView)} at ${await run(`UI.cam['ordering-online'].k`)}`);
  check('…with nothing cut or overlapping', !(await run(cut)).length && !(await run(overlaps)).length, JSON.stringify([await run(cut), await run(overlaps)]));

  // --- select, then open by the button ---
  const before = await transform();
  await click('#canvas .mbox[data-part="order-server"]');
  check('a click selects a part without moving the map', await selected() === 'order-server' && await transform() === before, `${await selected()} ${before} → ${await transform()}`);
  check('…and its details say its connections in words', (await run(`document.querySelector('#compdetail .conns').innerText`)).includes('saves orders in Saved orders'), await run(`document.querySelector('#compdetail .conns')?.innerText`));
  check('…marking it and its neighbours, fading the rest', await run(`document.querySelector('#canvas .mbox[data-part="order-pages"]').classList.contains('dim')`) === false
    && await run(`[...document.querySelectorAll('#canvas .medge.on')].length`) === 4, String(await run(`[...document.querySelectorAll('#canvas .medge.on')].length`)));
  const cam = await transform();
  await click('#compdetail [data-open]');
  await settle();
  check('Open in the details goes to the part\'s files', await hash() === '#/map/order-server' && await crumbs() === 'Whole system / Ordering online / Order server', `${await hash()} ${await crumbs()}`);
  check('…each with what it is responsible for', (await run(`document.getElementById('mfiles').innerText`)).includes('refuses closed days and builds the order summary'));
  await run('history.back()'); await settle();
  check('Back returns to the level with the part selected', await hash() === '#/map/ordering-online/order-server' && await selected() === 'order-server', `${await hash()} ${await selected()}`);
  check('…and the map where it was', await transform() === cam, `${cam} → ${await transform()}`);

  // --- keyboard: Enter opens, Up returns ---
  await run(`document.querySelector('#canvas .mbox[data-part="order-pages"]').focus()`);
  await key('Enter', 'Enter', 13);
  check('Enter opens the focused part', await hash() === '#/map/order-pages', await hash());
  check('a folder of more than 15 files folds away, its description still shown', await run(`(() => { const g = [...document.querySelectorAll('#mfiles .fgroup')].find(g => g.innerText.includes('shop/static/cakes/'));
    return !!g && g.innerText.includes('a picture of each cake') && !!g.querySelector('details.fmore:not([open])') && g.querySelector('details summary').textContent === '16 files'; })()`));
  check('files nobody described yet say so', (await run(`document.getElementById('mfiles').innerText`)).includes('Not described yet'));
  await run(`document.querySelector('.maptool a[aria-label="Up one level"]').focus()`);
  await key('Enter', 'Enter', 13);
  check('Up returns one level, to the part just left', await hash() === '#/map/ordering-online/order-pages' && await selected() === 'order-pages', `${await hash()} ${await selected()}`);
  await click('.crumbs a[href="#/map/root"]');
  await settle();
  check('the breadcrumb goes back to the whole system', await hash() === '#/map/root', await hash());
  check('a part outside the level goes to its place on the map', await (async () => { await go('#/map/for-the-bakery'); await click('#canvas .mbox.out[data-part="ordering-online"]'); await settle(); return await hash() === '#/map/root/ordering-online'; })(), await hash());

  // --- Files tab ---
  await go('#/map/files');
  const rows = () => run(`[...document.querySelectorAll('.fsecs li[data-find]')].filter(li => !li.hidden && li.offsetParent).map(li => li.innerText.split('\\n')[0])`);
  check('the Files tab lists files by part with what each is for', (await run(`document.querySelector('.fsecs').innerText`)).includes('loads the day\'s orders for the list'));
  check('…and the files on no part, said plainly', (await run(`document.getElementById('files-none')?.innerText`) || '').includes('test_orders.py'));
  await run(`document.getElementById('filefind').focus()`);
  await send('Input.insertText', { text: 'database' }); await sleep(200);
  check('the filter finds a file by what it does', JSON.stringify(await rows()) === JSON.stringify(['db.py']), JSON.stringify(await rows()));
  await run(`(() => { const q = document.getElementById('filefind'); q.value = ''; q.dispatchEvent(new Event('input')); })()`);
  await send('Input.insertText', { text: 'orders.html' }); await sleep(200);
  check('…and by its name', JSON.stringify(await rows()) === JSON.stringify(['orders.html']), JSON.stringify(await rows()));
  await click('.fsecs li[data-find]:not([hidden]) a.frow');
  await settle();
  check('a file opens its part on the map', await hash() === '#/map/for-the-bakery/order-list' && await selected() === 'order-list', `${await hash()} ${await selected()}`);

  // --- phone: a list first, the diagram on request ---
  await size(390, 844, true);
  await load();
  await go('#/map/ordering-online');
  check('phone: the level is a list of the parts', (await run(`[...document.querySelectorAll('.mcards .mct')].map(a => a.textContent)`)).join() === 'Order pages,Order server,Card payments',
    JSON.stringify(await run(`[...document.querySelectorAll('.mcards .mct')].map(a => a.textContent)`)));
  check('…with their connections in words', (await run(`document.querySelector('.mcards').innerText`)).includes('sends orders to Order server'));
  await click('[data-mapview="canvas"]');
  await settle();
  check('phone: Show diagram draws the level inside its frame', await run(`!!document.querySelector('#canvas .mstage.placed') && document.documentElement.scrollWidth <= innerWidth`));
  check('phone: nothing is cut', (await run(cut)).length === 0, JSON.stringify(await run(cut)));
  check('no script errors', !errors.length, errors.join(' | '));
} finally {
  ws.close();
}
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
