// Real mouse input on the map and the flow diagrams, the way a person uses them (Chrome DevTools protocol):
// drag to move from empty canvas and from on top of a part, click a part, zoom buttons, Fit, Ctrl + wheel, and
// moving the map again after selecting a part on a busy map (which redraws it). Then a flow step opens its part.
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
check('no script errors', !errors.length, errors.join(' | '));
ws.close(); chrome.kill();
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
