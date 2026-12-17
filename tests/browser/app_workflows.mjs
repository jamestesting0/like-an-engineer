// The Workflows section with real mouse, keyboard and typing, the way the owner uses it (Chrome DevTools protocol):
// the list, a procedure's old link, the workflow selector, selecting a step with the mouse and the keyboard, the
// diagram's scroll position and the selected step surviving a refresh and Back, a note to the agent surviving both,
// Not now and Bring back, Decline, an approval refused for a page that's out of date (and with LAE stopped) and then
// installed, a copy edited outside LAE, Retire with a reason, taking back an approval the agent recorded, and the
// phone layout, where the Map or Steps choice, the step and the diagram's position survive a refresh.
// Built for the sample project in tests/sample_project.py. Usage: node app_workflows.mjs <login-url> <project-folder> <python>
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { launchChrome } from './chrome.mjs';
import { join } from 'node:path';

const [login, root, python] = process.argv.slice(2);
const target = await launchChrome(9950 + Math.floor(Math.random() * 40), ['--window-size=1440,1000']);
const sleep = ms => new Promise(r => setTimeout(r, ms));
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
// Force the timing of native scroll restoration: the workflow listener is registered, but shell.js hasn't run.
await send('Page.addScriptToEvaluateOnNewDocument', {source: `document.addEventListener('load',e=>{
  if(e.target?.tagName==='SCRIPT' && e.target.src.endsWith('/app/workflows.js') && location.hash.startsWith('#/workflows/')){
    window.__workflowLoadScroll = true; window.dispatchEvent(new Event('scroll'));
  }
},true)`});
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
// The selected step's details lead with its number and who does it, as an icon named for screen readers.
const stepHead = () => run(`(() => { const h = document.querySelector('#wfdetail .wfstep-h'); return h ? h.querySelector('.stepn')?.textContent + ' · ' + h.querySelector('.actor')?.getAttribute('aria-label') : null; })()`);
const reload = async () => { await send('Page.reload'); await loaded(); await sleep(300); };
let fail = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' :: ' + detail}`); if (!ok) fail++; };
const lae = (...args) => execFileSync(python, ['-m', 'lae', ...args], { cwd: root, encoding: 'utf8' });

// --- the list, and procedures moved here from How it works ---
await go('#/workflows');
const groups = await run(`[...document.querySelectorAll('#main h2')].map(h => h.firstChild.textContent.trim())`);  // without each group's count badge
check('the list groups what waits for you, what is in use and the documented procedures', groups.join('|') === 'Waiting for you|In use|Documented procedures', groups.join('|'));
// A workflow in use with a new version waiting was listed twice, under Waiting for you and under In use.
const listed = await run(`Object.fromEntries([...document.querySelectorAll('#main section.panel')].filter(x => x.querySelector('h2'))
  .map(x => [x.querySelector('h2').firstChild.textContent.trim(), [...x.querySelectorAll('a.rowlink')].map(a => [a.querySelector('.t').textContent, a.querySelector('p').textContent])]))`);
check('each workflow is listed once: one in use with a new version waiting is under In use, and says so', listed['Waiting for you'].map(([t]) => t).join() === 'Put a new version live'
  && await run(`document.querySelectorAll('#main a[href="#/workflows/add-a-cake"]').length`) === 1
  && listed['In use'].some(([t, line]) => t === 'Add a cake to the order page' && line.startsWith('Version 2 waiting for you')), JSON.stringify(listed));
// An audit read "· You · Your agent · Render · No recorded uses yet" on every row.
check('…each row its state as a chip, then when your agent uses it, and nothing more', await run(`[...document.querySelectorAll('#main .wflist a.rowlink')].filter(a => a.getAttribute('href').startsWith('#/workflows/') && !a.closest('section, details')?.querySelector('.wfgroup-note')).every(a => {
    const p = a.querySelector('p'); return p.firstElementChild?.matches('.chip') && p.querySelectorAll('.chip').length === 1 && /^ (When |Only when you ask)/.test(p.textContent.slice(p.firstElementChild.textContent.length)) && !/recorded use|· You ·/.test(p.textContent); })`),
  JSON.stringify(listed));
await go('#/map/flows');
check('How it works no longer offers the procedure', !(await run(`document.querySelector('#main').innerText`)).includes('The bakery packs the morning orders'));
await go('#/map/flows/the-bakery-packs-the-morning-orders');
check('an old link to the procedure opens it under Workflows', await run('location.hash') === '#/workflows/the-bakery-packs-the-morning-orders'
  && await text('#main h1') === 'The bakery packs the morning orders' && await run(`document.querySelector('.nav[aria-current="page"]').textContent`) === 'Workflows');
await go('#/needs');
const cards = await run(`[...document.querySelectorAll('#main [data-card^="workflow:"]')].map(c => c.dataset.card)`);
check('Needs you has a card for each workflow waiting', cards.sort().join() === 'workflow:add-a-cake,workflow:put-it-live', cards.join());
// The diagrams card counted the documented procedure too, and led to How it works, which no longer lists it.
check('the diagrams card counts the system\'s flows only and leads to How it works', (await text('[data-card="flows:"] .t')) === 'Check 3 step-by-step diagrams'
  && !(await text('[data-card="flows:"]')).includes('morning orders') && (await run(`document.querySelector('[data-card="flows:"] a').getAttribute('href')`)).startsWith('#/map/flows/'), await text('[data-card="flows:"]'));
check('…and a documented procedure waiting has its own card, leading to Workflows', await run(`document.querySelector('[data-card="proc:the-bakery-packs-the-morning-orders"] a')?.getAttribute('href')`) === '#/workflows/the-bakery-packs-the-morning-orders');

// --- the version in use, and the selector ---
await go('#/workflows/add-a-cake');
const heads = await run(`[...document.querySelectorAll('.wfhead h3')].map(h => h.parentElement.innerText)`);
check('what leaves this computer describes the version in use, and the waiting one says what it would change',
  heads[0].startsWith('What version 1 does that leaves this computer') && heads[0].includes('Nothing') && !heads[0].includes('email')
  && heads.some(h => h.startsWith('What version 2 would change') && h.includes('email')), heads.join(' | '));
// Version 1 is used automatically, version 2 (waiting) only when asked: the line under the title gave version 2's
// setting, and the page showed version 1's instructions only, never the wording the owner was approving.
check('the line under the title says when the version in use applies, not the waiting one',
  await text('#main .lede') === 'Your agent uses this when you ask to add a new cake to the menu.', await text('#main .lede'));
const change = () => run(`document.querySelector('.wfhead .wide')?.innerText || ''`);
check('…and beside the approval, what version 2 would change when your agent uses it, said as its effect',
  (await change()).includes('From now on, your agent uses this only when you ask for it by name.'), await change());
check('…with the wording of its instructions closed until asked for', !await run(`document.querySelector('.wfhead .wide details').open`)
  && /^Your agent’s instructions: \d+ lines? added, \d+ lines? removed$/.test(await text('.wfhead .wide details summary')), await text('.wfhead .wide details summary'));
await press('.wfhead .wide details summary');
const wording = await run(`[...document.querySelectorAll('.wfdiff > *')].map(x => x.tagName + ' ' + x.textContent)`);
check('…and opening it shows exactly what is added and removed, with a little context', wording.includes('INS + disable-model-invocation: true')
  && wording.includes('INS + 5. Stop and ask the owner whether they said yes in step 4, then email the bakery a link to the new cake.')
  && wording.includes('DEL − 4. Stop and ask the owner to check the order page shows the cake.')
  && wording.some(x => x.startsWith('SPAN   ')) && await run(`document.querySelector('.wfdiff').closest('.verrow, .wfhead') !== null`), JSON.stringify(wording));
await press('.wfhead .wide details summary');
await go('#/workflows');
check('…and the list says when the version in use applies', (await run(`document.querySelector('#main a[href="#/workflows/add-a-cake"]').innerText`)).includes('When you ask to add a new cake to the menu'));
await go('#/workflows/add-a-cake');
// An audit counted the workflow's name three times at the top: the way back, a selector and the title.
check('the page names its workflow once, in its title, under the way back to the list', !await run(`!!document.querySelector('#main select')`)
  && await run(`document.querySelector('.wftop').innerText.trim()`) === 'Workflows' && await text('#main h1') === 'Add a cake to the order page');
await press('#main details.tech > summary');
check('"What your agent reads" is its instructions rendered, without the header block at their top', await run(`(() => { const d = document.querySelector('#main details.tech .wfreads');
  return !!d && !/^---|^name:|^description:/m.test(d.innerText) && !!d.querySelector('h4, p') && !d.querySelector('pre:not(.cmds)'); })()`),
  await run(`document.querySelector('#main details.tech')?.innerText.slice(0, 300)`));
await press('#main details.tech > summary');

// The selected step in the Steps list had the "Changed" chip's own tint, so the chip vanished into it.
await go('#/workflows/add-a-cake/flow/4');
await press('[data-flowview="steps"]');
const chip = await run(`(() => { const li = document.querySelector('.wfsteps li.sel'), c = li?.querySelector('.chip'); return c && [li.dataset.wsn, getComputedStyle(li).backgroundColor, getComputedStyle(c).backgroundColor]; })()`);
check('the "Changed" chip keeps its shape on the selected step', chip && chip[0] === '4' && chip[1] !== chip[2], JSON.stringify(chip));

// --- selecting a step ---
await go('#/workflows/put-it-live');
await press('[data-flowview="map"]');
await press('.wstep[data-wstep="5"][tabindex] rect');
check('clicking a step selects it and says who does it, what leaves this computer and its stop point',
  await selected() === '5' && await stepHead() === '5 · Your agent' && (await text('#wfdetail')).includes('Publishes the new version at cornerbakery.example')
  && (await text('#wfdetail')).includes('Only after you said yes in step 4'), await text('#wfdetail'));
check('…and the address names the step', (await run('location.hash')).endsWith('/put-it-live/flow/5'), await run('location.hash'));
await run(`document.querySelector('.wstep[data-wstep="3"][tabindex]').focus()`);
await key('Enter', 'Enter', 13);
check('Enter on a step selects it', await selected() === '3' && (await text('#wfdetail')).includes('If the build fails → Your agent stops and tells you what failed'), await text('#wfdetail'));
check('a loop is drawn back to the step it returns to', (await run(`[...document.querySelectorAll('.flowwrap text.el')].map(t => t.textContent)`)).includes('If it looks wrong · back to 3'));
// An audit found steps cut with "…" ("Say which version to put live, or the…"). Every box holds its words whole.
await run(`WFS().find(w => w.id === 'put-it-live').steps[0].text = 'Say which version to put live, or the latest one, and the day it may go out, and who should hear about it once it has gone out'; render(true)`); await sleep(300);
check('a step\'s words are never cut: each box holds them whole, inside it', await run(`[...document.querySelectorAll('.flowwrap .wstep')].every(g => { const s = WFS().find(w => w.id === 'put-it-live').steps.find(x => String(x.n) === g.dataset.wstep);
  const said = [...g.querySelectorAll(':scope > text:not(.n):not(.tag):not(.cond) tspan')].map(t => t.textContent).join(' '), r = g.querySelector('rect').getBBox(), t = g.querySelector(':scope > text:not(.n):not(.tag):not(.cond)').getBBox();
  return !said.includes('…') && (g.classList.contains('branch') || said === s.text.replaceAll('\u0060', '')) && t.y + t.height <= r.y + r.height; })`),
  await run(`[...document.querySelectorAll('.flowwrap .wstep')].map(g => [...g.querySelectorAll('tspan')].map(t => t.textContent).join(' ')).join(' | ')`));
await reload();

check('scroll restoration can fire before the workflow router is loaded', await run('window.__workflowLoadScroll === true'));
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
  && (await stepHead() || '').startsWith(`${visible[2]} · `), `${await selected()} ${await scrollLeft()} vs ${moved}`);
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
// A new version of a workflow in use, set aside: it stays on the page and in the list, and can be brought back.
await go('#/needs');
await press('[data-wf-notnow="add-a-cake"]'); await settle();
await go('#/workflows/add-a-cake');
check('a change set aside stays on the workflow\'s page', (await run(`[...document.querySelectorAll('.verrow')].map(r => r.innerText).join(' | ')`)).includes('Version 2 · set aside')
  && await run(`!!document.querySelector('[data-wf-back="add-a-cake"]')`), await run(`[...document.querySelectorAll('.verrow')].map(r => r.innerText).join(' | ')`));
await go('#/workflows');
check('…and in the list', (await run(`document.querySelector('#main a[href="#/workflows/add-a-cake"]').innerText`)).includes('Version 1 · version 2 set aside'));
await go('#/workflows/add-a-cake');
await press('[data-wf-back="add-a-cake"]'); await settle();
check('Bring back puts it in front of you again', (await wf('add-a-cake')).waiting?.version === 2 && await run(`!!document.querySelector('[data-wf-approve="add-a-cake"]')`));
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
await run(`document.getElementById('toast').textContent = ''`);
await press('[data-wf-approve="put-it-live"]'); await settle();
// Only other work moved the project on: the workflow itself is the same, so the owner isn't sent looking for a change.
check('Approve on a page that is out of date is refused, in plain words beside the button, once', !(await wf('put-it-live')).installed
  && (await text('.verrow .note-amber') || '').includes('Other work was saved in the project while this page was open')
  && !(await text('#main')).includes('This workflow changed') && !/Other work|changed since/.test(await text('#toast')), `${await text('.verrow')} | toast: ${await text('#toast')}`);
// With LAE stopped, Approve says so, not the refusal before it.
await run(`window.fetch = (u, o) => String(u).startsWith('/api/act') ? Promise.reject(new TypeError('Failed to fetch')) : window.realFetch(u, o)`);
await press('[data-wf-approve="put-it-live"]'); await settle();
check('A missing approval response reports uncertainty beside the button', (await text('.verrow .note-amber') || '').includes('Save not confirmed'), await text('.verrow .note-amber'));
// Noticing updates again, the page first catches up, so no update redraws it under the next click.
await run('window.fetch = window.realFetch; reload()');
await press('[data-wf-approve="put-it-live"]'); await settle();
w = await wf('put-it-live');
check('approval freezes the version but never installs it', w.latestApproved === 1 && !w.installed
  && !existsSync(join(root, '.claude/skills/put-it-live/SKILL.md')) && !existsSync(join(root, '.agents/skills/put-it-live/SKILL.md'))
  && (await text('#toast')).includes('approved'), await text('#toast'));
await press('[data-wf-install="1"]'); await settle();
w = await wf('put-it-live');
check('explicit install writes the approved version for the coding apps', w.installed?.version === 1 && existsSync(join(root, '.claude/skills/put-it-live/SKILL.md'))
  && existsSync(join(root, '.agents/skills/put-it-live/SKILL.md')) && (await text('#toast')).includes('Nothing ran'), await text('#toast'));

// --- a copy edited outside LAE ---
const copy = join(root, '.claude/skills/add-a-cake/SKILL.md'), was = readFileSync(copy, 'utf8');
writeFileSync(copy, was + '\nAlways ask for two photos.\n');
await run('reload()');
await go('#/workflows/add-a-cake');
await press('#main details.tech > summary');
check('a copy edited by hand shows as Changed outside LAE, with which file', (await text('#main details.tech summary')).includes('Changed outside LAE')
  && (await text('#main details.tech')).includes('.claude/skills/add-a-cake/SKILL.md · Changed outside LAE'));
writeFileSync(copy, was);

// --- Retire, with a reason: first refused over a copy edited by hand, then done ---
const liveCopy = join(root, '.agents/skills/put-it-live/SKILL.md'), liveWas = readFileSync(liveCopy, 'utf8');
writeFileSync(liveCopy, liveWas + '\nAlways ask twice.\n');
await run('reload()');
await go('#/workflows/put-it-live');
await press('[data-wf-retire="put-it-live"]');
await type('We release from the hosting dashboard now');
await run(`document.getElementById('toast').textContent = ''`);
await press('[data-wf-form="retire:put-it-live"] button[type=submit]'); await settle();
const refusal = await text('.verrow .note-amber') || '';
check('Retire over a copy edited by hand is refused beside Retire, once, in plain words with what to do', (await wf('put-it-live')).status === 'in-use'
  && refusal.includes('changed outside LAE') && refusal.includes('Ask your agent') && !refusal.includes('`') && !refusal.includes('SKILL.md')
  && !(await text('#toast')).includes('outside LAE'), `${refusal} | toast: ${await text('#toast')}`);
writeFileSync(liveCopy, liveWas);
await press('[data-wf-form="retire:put-it-live"] button[type=submit]'); await settle();
w = await wf('put-it-live');
check('Retire with a reason takes it out of every coding app and keeps the record', w.status === 'retired' && !existsSync(join(root, '.claude/skills/put-it-live'))
  && (await text('.verrow')).includes('We release from the hosting dashboard now'));
await go('#/workflows');
check('…and the list folds it under Retired and declined', await run(`(() => { const d = [...document.querySelectorAll('#main details.group')].find(x => x.querySelector('h2').firstChild.textContent.trim() === 'Retired and declined'); return !!d && !d.open && d.textContent.includes('Put a new version live'); })()`));

// --- taking back an approval the agent recorded from a chat ---
const ack = (await state()).acks.find(a => a.kind === 'workflow-approve');
await go('#/needs');
await run(`document.getElementById('h-r-box')?.setAttribute('open', '')`);  // the reviews wait, folded
if (!await run(`!!document.querySelector('[data-ackno="${ack.id}"]')`)) await press('[data-ackmore]');
await press(`[data-ackno="${ack.id}"]`);
check('“Not right” on a recorded approval asks first, and the button says what the question asks', (await text(`[data-card="ack:"]`)).includes('Take back your approval of Prepare the weekly order summary, version 1?')
  && await text(`[data-ackno-sure="${ack.id}"]`) === 'Take back', await text(`[data-ackno-sure="${ack.id}"]`));
await press(`[data-ackno-sure="${ack.id}"]`); await settle();
check('…and confirming takes the workflow out of the coding apps, and says so', !(await wf('weekly-order-summary')).installed && !existsSync(join(root, '.claude/skills/weekly-order-summary'))
  && (await text('#toast')).includes('Approval taken back'), await text('#toast'));
await go('#/workflows/weekly-order-summary');
check('the workflow\'s page says the approval was taken back, not that your agent is still writing it',
  (await text('.verrow')).includes('Version 1 · approval taken back') && !(await text('#main')).includes('still writing'), await text('.verrow'));
await go('#/workflows');
check('…and the list files it under Not in use yet', await run(`(() => { const s = [...document.querySelectorAll('#main section, #main details')].find(x => x.querySelector('h2')?.firstChild.textContent.trim() === 'Not in use yet');
  return !!s && s.innerText.includes('Prepare the weekly order summary') && s.innerText.includes('Approval taken back'); })()`));

// --- phone ---
await screen(390, 844, true);
await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
await go('#/workflows/add-a-cake/flow');
// An audit found the map on a phone: mostly empty lanes, its second step cut at the edge. The map chosen at desk width
// above isn't taken to a phone.
check('phone: Steps by default, though the map was chosen on a wider screen', await run(`document.querySelector('[data-flowview="steps"]').getAttribute('aria-current')`) === 'page' && await run(`!!document.querySelector('.wfsteps')`));
// Closed again, as a refresh leaves it, so the page is as long before the refresh below as after it.
if (await run(`document.querySelector('#main details.tech').open`)) await press('#main details.tech > summary');
const sw = await rect('[data-flowview="map"]'); await tap(sw[0] + sw[2] / 2, sw[1] + sw[3] / 2);
check('phone: tabs and the Map switch share one line', await run(`(() => { const t = document.querySelector('.wfbar .tabs').getBoundingClientRect(), s = document.querySelector('.wfbar .seg-switch').getBoundingClientRect(); return s.top < t.bottom && s.bottom > t.top; })()`));
// The second step, moved into view beside the row names the way a swipe would.
const other = await run(`(() => { const w = document.querySelector('.flowwrap[data-wf]'), g = document.querySelector('.wstep[tabindex]:not(.sel)'), box = g.querySelector('rect');
  w.scrollIntoView({block:'start'}); scrollBy(0, -80); w.scrollLeft = +box.getAttribute('x') - 120;
  const r = box.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, g.dataset.wstep]; })()`);
await sleep(200);
await tap(other[0], other[1]);
check('phone: tapping a step shows its details', await selected() === other[2] && (await stepHead() || '').startsWith(`${other[2]} · `), `${await selected()} ≠ ${other[2]}`);
check('phone: no tab is faded or cut when the tabs fit', await run(`(() => { const t = document.querySelector('.wfbar .tabs'); return getComputedStyle(t).maskImage === 'none' && t.scrollWidth <= t.clientWidth
  && [...t.querySelectorAll('a')].every(a => a.getBoundingClientRect().right <= innerWidth); })()`));
// A refresh used to turn the map back into the Steps list, with no step marked.
await sleep(300);
const camPhone = await scrollLeft(), yPhone = await run('scrollY');
await reload();
check('phone: after a refresh the map, the selected step and its position are as they were, down the page too', await run(`document.querySelector('[data-flowview="map"]').getAttribute('aria-current')`) === 'page'
  && await selected() === other[2] && Math.abs(await scrollLeft() - camPhone) < 2 && yPhone > 0 && Math.abs(await run('scrollY') - yPhone) < 2,
  `${await selected()} ${await scrollLeft()} vs ${camPhone}, ${await run('scrollY')} vs ${yPhone}`);
const st = await rect('[data-flowview="steps"]'); await tap(st[0] + st[2] / 2, st[1] + st[3] / 2);
// A usability review: the Steps list's rows took a pointer and a highlight and showed nothing more.
check('the Steps list\'s rows say all there is, so they aren\'t buttons: no pointer, no focus stop', await run(`[...document.querySelectorAll('.wfsteps li')].every(li => getComputedStyle(li).cursor !== 'pointer' && !li.hasAttribute('tabindex'))`));
check('phone: the Steps list marks the selected step', await run(`document.querySelector('.wfsteps li.sel')?.dataset.wsn`) === other[2]
  && await run(`document.querySelector('.wfsteps li.sel').getAttribute('aria-current')`) === 'step');
// A deep link must expose the actual chosen step above the dock, without requiring a scroll if already visible.
for (const h of [844, 430]) {
  await screen(390, h, true); await go('#/home'); await go('#/workflows/add-a-cake/flow/3');
  const p = await run(`(() => { const li = document.querySelector('.wfsteps li.sel, .wstep.sel'), r = li.getBoundingClientRect();
    const dock = document.querySelector('.top').getBoundingClientRect(), bar = document.querySelector('.wfbar').getBoundingClientRect();
    return {selected:li.dataset.wsn || li.dataset.wstep, top:r.top, bottom:r.bottom, dock:dock.top, toolbar:bar.height, y:scrollY}; })()`);
  check(`phone ${h}: a step link lands clear of the toolbar and dock`, p.selected === '3' && p.top >= p.toolbar - 1
    && p.bottom <= p.dock + 1 && (h >= 844 || p.y > 0), JSON.stringify(p));
}
await screen(320, 700, true); await run('render(true)'); await sleep(300);
check('phone at 320 px: every tab shows in full', await run(`(() => { const t = document.querySelector('.wfbar .tabs'); return t.scrollWidth <= t.clientWidth
  && [...t.querySelectorAll('a')].every(a => a.getBoundingClientRect().right <= innerWidth) && document.documentElement.scrollWidth <= innerWidth + 1; })()`));
await screen(390, 844, true);
check('phone: no sideways scrolling of the page', await run('document.documentElement.scrollWidth <= innerWidth + 1'));
// On a phone, "Not this" wrapped onto a line of its own, away from Accept.
await go(`#/decisions/${await run(`D.decisions.find(d => d.status === 'proposed').id`)}`);
const decide = await run(`['.decide-st', '[data-dec-accept]', '[data-dec-not]'].map(s => Math.round(document.querySelector(s).getBoundingClientRect().top))`);
check('phone: Accept and Not this sit together, below “Waiting for your decision”', decide[1] === decide[2] && decide[0] < decide[1], JSON.stringify(decide));
check('no script errors', !errors.length, errors.join(' | '));
ws.close();
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
