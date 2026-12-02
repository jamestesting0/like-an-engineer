// The Workflows section with real mouse, keyboard and typing, the way the owner uses it (Chrome DevTools protocol):
// the list, a procedure's old link, selecting a step with the mouse and the keyboard, the diagram's scroll position
// and the selected step surviving a refresh and Back, a note to the agent surviving both, Not now, Decline, an
// approval refused for a page that's out of date and then installed, a copy edited outside LAE, Retire with a
// reason, taking back an approval the agent recorded, and the phone layout.
// Built for the sample project in tests/sample_project.py. Usage: node app_workflows.mjs <login-url> <project-folder> <python>
import { spawn, execFileSync } from 'node:child_process';
import { mkdtempSync, existsSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [login, root, python] = process.argv.slice(2);
const CHROME = process.env.CHROME || [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
if (!CHROME) { console.log('SKIP no Chrome'); process.exit(0); }
const port = 9950 + Math.floor(Math.random() * 40);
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
const loaded = async () => { for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) return; } };
await send('Runtime.enable'); await send('Page.enable');
const screen = (width, height, mobile = false) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 2 : 1, mobile });
await screen(1440, 1000);
await send('Page.navigate', { url: login });
await loaded();

const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1, ...extra });
async function click(x, y) { await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); await sleep(250); }
async function drag(x, y, dx, dy) {
  await mouse('mousePressed', x, y);
  for (let i = 1; i <= 8; i++) { await mouse('mouseMoved', x + dx * i / 8, y + dy * i / 8); await sleep(15); }
  await mouse('mouseReleased', x + dx, y + dy); await sleep(150);
}
async function tap(x, y) {
  await send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
  await send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await sleep(400);
}
async function key(k, code, vk) {
  const base = { key: k, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk };
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base }); await send('Input.dispatchKeyEvent', { type: 'char', text: k === 'Enter' ? '\r' : k, ...base });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base }); await sleep(150);
}
const type = async text => { for (const ch of text) { await send('Input.insertText', { text: ch }); await sleep(15); } };
const q = sel => JSON.stringify(sel);
const rect = sel => run(`(() => { const r = document.querySelector(${q(sel)})?.getBoundingClientRect(); return r ? [r.left, r.top, r.width, r.height] : null; })()`);
const waitFor = async sel => { for (let i = 0; i < 50; i++) { if (await run(`!!document.querySelector(${q(sel)})`)) return; await sleep(100); } throw new Error('missing ' + sel); };
// A real click in the middle of an element, scrolled into the window first if it isn't in it.
async function press(sel) {
  await waitFor(sel);
  let r = await rect(sel);
  if (r[1] < 0 || r[1] + r[3] > await run('innerHeight')) { await run(`document.querySelector(${q(sel)}).scrollIntoView({block:'center'})`); await sleep(150); r = await rect(sel); }
  await click(r[0] + r[2] / 2, r[1] + r[3] / 2);
}
const settle = async () => { await sleep(300); for (let i = 0; i < 100; i++) { if (!await run(`document.getElementById('main').hasAttribute('aria-busy')`)) break; await sleep(100); } await sleep(300); };
const go = async hash => { await run(`location.hash = ${q(hash)}`); await sleep(400); };
const state = () => run(`fetch('/api/state').then(r => r.json())`);
const wf = async id => (await state()).workflows.find(w => w.id === id);
const text = sel => run(`document.querySelector(${q(sel)})?.textContent ?? null`);
const scrollLeft = () => run(`document.querySelector('.flowwrap[data-wf]')?.scrollLeft`);
const selected = () => run(`document.querySelector('.wstep.sel')?.dataset.wstep`);
const reload = async () => { await send('Page.reload'); await loaded(); await sleep(300); };
let fail = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' :: ' + detail}`); if (!ok) fail++; };
const lae = (...args) => execFileSync(python, ['-m', 'lae', ...args], { cwd: root, encoding: 'utf8' });

// --- the list, and procedures moved here from How it works ---
await go('#/workflows');
const groups = await run(`[...document.querySelectorAll('#main h2')].map(h => h.textContent)`);
check('the list groups what waits for you, what is in use and the documented procedures', groups.join('|') === 'Waiting for you|In use|Documented procedures', groups.join('|'));
await go('#/map/flows');
check('How it works no longer offers the procedure', !(await run(`document.querySelector('#main').innerText`)).includes('The bakery packs the morning orders'));
await go('#/map/flows/the-bakery-packs-the-morning-orders');
check('an old link to the procedure opens it under Workflows', await run('location.hash') === '#/workflows/the-bakery-packs-the-morning-orders'
  && await text('#main h1') === 'The bakery packs the morning orders' && await run(`document.querySelector('.nav[aria-current="page"]').textContent`) === 'Workflows');
await go('#/needs');
const cards = await run(`[...document.querySelectorAll('#main [data-card^="workflow:"]')].map(c => c.dataset.card)`);
check('Needs you has a card for each workflow waiting', cards.sort().join() === 'workflow:add-a-cake,workflow:put-it-live', cards.join());

// --- selecting a step ---
await go('#/workflows/put-it-live');
await press('[data-flowview="map"]');
await press('.wstep[data-wstep="5"][tabindex] rect');
check('clicking a step selects it and says who does it, what leaves this computer and its stop point',
  await selected() === '5' && (await text('#wfdetail')).includes('Step 5 · Your agent') && (await text('#wfdetail')).includes('Publishes the new version at cornerbakery.example')
  && (await text('#wfdetail')).includes('Only after you said yes in step 4'), await text('#wfdetail'));
check('…and the address names the step', (await run('location.hash')).endsWith('/put-it-live/flow/5'), await run('location.hash'));
await run(`document.querySelector('.wstep[data-wstep="3"][tabindex]').focus()`);
await key('Enter', 'Enter', 13);
check('Enter on a step selects it', await selected() === '3' && (await text('#wfdetail')).includes('If the build fails → Your agent stops and tells you what failed'), await text('#wfdetail'));
check('a loop is drawn back to the step it returns to', (await run(`[...document.querySelectorAll('.flowwrap text.el')].map(t => t.textContent)`)).includes('If it looks wrong · back to 3'));

// --- the diagram's scroll position and the selection survive a refresh and Back ---
await screen(900, 1000);
await go('#/workflows'); await go('#/workflows/put-it-live/flow/3');
const wrap = await rect('.flowwrap[data-wf]');
check('at this width the diagram is wider than its frame', await run(`(() => { const w = document.querySelector('.flowwrap[data-wf]'); return w.scrollWidth > w.clientWidth; })()`));
await drag(wrap[0] + wrap[2] - 30, wrap[1] + 30, -220, 0);
const moved = await scrollLeft();
check('dragging the diagram moves it sideways', moved > 100, String(moved));
const visible = await run(`(() => { const w = document.querySelector('.flowwrap[data-wf]').getBoundingClientRect();
  const g = [...document.querySelectorAll('.wstep[tabindex]')].find(g => { const r = g.querySelector('rect').getBoundingClientRect(); return r.left > w.left + 120 && r.right < w.right && !g.classList.contains('sel'); });
  const r = g.querySelector('rect').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, g.dataset.wstep]; })()`);
await click(visible[0], visible[1]);
check('selecting a step doesn\'t move the diagram', await selected() === visible[2] && Math.abs(await scrollLeft() - moved) < 1, `${await selected()} ${await scrollLeft()} vs ${moved}`);
await reload();
check('after a refresh the same step is selected and the diagram is where it was', await selected() === visible[2] && Math.abs(await scrollLeft() - moved) < 2
  && (await text('#wfdetail')).startsWith(`Step ${visible[2]}`), `${await selected()} ${await scrollLeft()} vs ${moved}`);
await press('#main .crumb');
check('the crumb goes back to the list', await run('location.hash') === '#/workflows');
await run('history.back()'); await sleep(500);
check('Back returns to the same step and scroll position', await selected() === visible[2] && Math.abs(await scrollLeft() - moved) < 2, `${await selected()} ${await scrollLeft()}`);
await screen(1440, 1000);

// --- a note to the agent survives a refresh and Back, then is sent ---
await go('#/workflows/put-it-live');
await press('[data-wf-changes="put-it-live"]');
check('Ask for changes opens a field with the cursor in it', await run(`document.activeElement.id`) === 'wf-changes');
await type('Say which tests run first');
await reload();
check('a note not sent yet is still there after a refresh', await run(`document.getElementById('wf-changes')?.value`) === 'Say which tests run first'
  && !await run(`document.querySelector('[data-wf-form="changes:put-it-live"]').hidden`));
await go('#/home'); await run('history.back()'); await sleep(500);
check('…and after going elsewhere and Back', await run(`document.getElementById('wf-changes')?.value`) === 'Say which tests run first');
await press('[data-wf-form="changes:put-it-live"] button[type=submit]'); await settle();
let s = await state();
check('Save request sends it to the agent and shows it on the version row', s.pending.some(p => p.request === 'workflow-changes' && p.ref === 'put-it-live')
  && (await text('.verrow')).includes('You asked for changes: “Say which tests run first”') && !await run(`sessionStorage.getItem('lae-workflows').includes('Say which tests')`));
check('…and the sidebar says what waits for the agent in plain words', (await text('#bridge')).includes('Changes asked for: Put a new version live'), await text('#bridge'));
await go('#/search/cake');
check('search finds a workflow and opens its page', await run(`document.querySelector('#main section[aria-label="Workflows"] a[href="#/workflows/add-a-cake"]')?.textContent.includes('Add a cake to the order page')`));

// --- Not now and Decline ---
await go('#/needs');
await press('[data-wf-notnow="put-it-live"]'); await settle();
let w = await wf('put-it-live');
check('Not now on the Needs card sets the workflow aside', !w.waiting && w.aside && !await run(`!!document.querySelector('[data-card="workflow:put-it-live"]')`));
await go('#/workflows/add-a-cake');
await press('[data-wf-decline="add-a-cake"]'); await settle();
w = await wf('add-a-cake');
check('Decline on a waiting version keeps the version in use', !w.waiting && w.installed?.version === 1 && (await text('.verrow')).startsWith('In use · version 1'));

// --- Approve, refused while the page is out of date, then installed ---
lae('workflows', 'propose', 'put-it-live');   // the agent proposes it again
for (let i = 0; i < 300 && !await run(`!!wfOf('put-it-live')?.waiting`); i++) await sleep(100);
await go('#/workflows/put-it-live');
// This page stops noticing updates, and another tab saves something: the project moves on to a new commit.
await run(`(() => { const real = window.fetch; window.realFetch = real; window.fetch = (u, o) => String(u).startsWith('/api/version') ? Promise.resolve(new Response(JSON.stringify({v: version}))) : real(u, o); })()`);
await run(`realFetch('/api/act', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'workflow-changes', id:'add-a-cake', text:'Use the shop photo size'})}).then(r => r.status)`);
await press('[data-wf-approve="put-it-live"]'); await settle();
check('Approve on a page that is out of date is refused, in plain words beside the button', !(await wf('put-it-live')).installed
  && (await text('.verrow .note-amber') || '').includes('This workflow changed since you opened it'), await text('.verrow'));
// Noticing updates again, the page first catches up, so no update redraws it under the next click.
await run('window.fetch = window.realFetch; reload()');
await press('[data-wf-approve="put-it-live"]'); await settle();
w = await wf('put-it-live');
check('…and approving the page as it now is installs it for every coding app', w.installed?.version === 1 && existsSync(join(root, '.claude/skills/put-it-live/SKILL.md'))
  && existsSync(join(root, '.agents/skills/put-it-live/SKILL.md')) && (await text('#toast')).includes('nothing runs now'), await text('#toast'));

// --- a copy edited outside LAE ---
const copy = join(root, '.claude/skills/add-a-cake/SKILL.md'), was = readFileSync(copy, 'utf8');
writeFileSync(copy, was + '\nAlways ask for two photos.\n');
await run('reload()');
await go('#/workflows/add-a-cake');
await press('#main details.tech > summary');
check('a copy edited by hand shows as Changed outside LAE, with which file', (await text('#main details.tech summary')).includes('Changed outside LAE')
  && (await text('#main details.tech')).includes('.claude/skills/add-a-cake/SKILL.md · Changed outside LAE'));
writeFileSync(copy, was);

// --- Retire, with a reason ---
await go('#/workflows/put-it-live');
await press('[data-wf-retire="put-it-live"]');
await type('We release from the hosting dashboard now');
await press('[data-wf-form="retire:put-it-live"] button[type=submit]'); await settle();
w = await wf('put-it-live');
check('Retire with a reason takes it out of every coding app and keeps the record', w.status === 'retired' && !existsSync(join(root, '.claude/skills/put-it-live'))
  && (await text('.verrow')).includes('We release from the hosting dashboard now'));
await go('#/workflows');
check('…and the list folds it under Retired and declined', await run(`(() => { const d = [...document.querySelectorAll('#main details.group')].find(x => x.querySelector('h2').textContent === 'Retired and declined'); return !!d && !d.open && d.textContent.includes('Put a new version live'); })()`));

// --- taking back an approval the agent recorded from a chat ---
const ack = (await state()).acks.find(a => a.kind === 'workflow-approve');
await go('#/needs');
if (!await run(`!!document.querySelector('[data-ackno="${ack.id}"]')`)) await press('[data-ackmore]');
await press(`[data-ackno="${ack.id}"]`);
check('“That’s not right” on a recorded approval asks first', (await text(`[data-card="ack:"]`)).includes('Take back your approval of Prepare the weekly order summary, version 1?'));
await press(`[data-ackno-sure="${ack.id}"]`); await settle();
check('…and confirming takes the workflow out of the coding apps', !(await wf('weekly-order-summary')).installed && !existsSync(join(root, '.claude/skills/weekly-order-summary')));

// --- phone ---
await screen(390, 844, true);
await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
await go('#/workflows/add-a-cake/flow');
const sw = await rect('[data-flowview="map"]'); await tap(sw[0] + sw[2] / 2, sw[1] + sw[3] / 2);
check('phone: tabs and the Map switch share one line', await run(`(() => { const t = document.querySelector('.wfbar .tabs').getBoundingClientRect(), s = document.querySelector('.wfbar .seg-switch').getBoundingClientRect(); return s.top < t.bottom && s.bottom > t.top; })()`));
// The second step, moved into view beside the row names the way a swipe would.
const other = await run(`(() => { const w = document.querySelector('.flowwrap[data-wf]'), g = document.querySelector('.wstep[tabindex]:not(.sel)'), box = g.querySelector('rect');
  w.scrollIntoView({block:'start'}); scrollBy(0, -80); w.scrollLeft = +box.getAttribute('x') - 120;
  const r = box.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, g.dataset.wstep]; })()`);
await sleep(200);
await tap(other[0], other[1]);
check('phone: tapping a step shows its details', await selected() === other[2] && (await text('#wfdetail')).startsWith(`Step ${other[2]}`), `${await selected()} ≠ ${other[2]}`);
check('phone: no sideways scrolling of the page', await run('document.documentElement.scrollWidth <= innerWidth + 1'));
check('no script errors', !errors.length, errors.join(' | '));
ws.close(); chrome.kill();
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
