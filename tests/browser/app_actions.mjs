// Uses the real web app like the owner would - clicks and forms - then checks the records through /api/state.
// Built for the sample project in tests/sample_project.py.  Usage: node app_actions.mjs <login-url>
import { spawn } from 'node:child_process';
import { mkdtempSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [login] = process.argv.slice(2);
const CHROME = process.env.CHROME || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome',
  '/usr/bin/chromium', 'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
if (!CHROME) { console.log('SKIP no Chrome'); process.exit(0); }
const port = 9800 + Math.floor(Math.random() * 150);
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), 'lae-chrome-'))}`,
  '--no-first-run', ...(process.platform === 'linux' ? ['--no-sandbox'] : []), '--window-size=1280,1000', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let target;
for (let i = 0; i < 300 && !target; i++) {  // CI machines can take many seconds to start Chrome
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
const run = async expr => {
  const res = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (res.result?.exceptionDetails) throw new Error(res.result.exceptionDetails.exception?.description || 'evaluate failed');
  return res.result?.result?.value;
};
await send('Runtime.enable'); await send('Page.enable');
await send('Page.navigate', { url: login });
for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) break; }

const state = () => run(`fetch('/api/state').then(r => r.json())`);
const go = async hash => { await run(`location.hash = ${JSON.stringify(hash)}`); await sleep(200); };
// An action is done when the page stops saving (`aria-busy`) and has re-rendered; a slow machine just takes longer.
const settle = async () => { await sleep(300); for (let i = 0; i < 100; i++) { if (!await run(`document.getElementById('main').hasAttribute('aria-busy')`)) break; await sleep(100); } await sleep(300); };
let fail = 0;
async function step(name, action, check) {
  errors.length = 0;
  try {
    await action(); await settle();
    const s = await state();
    const ok = await check(s);
    const toast = await run(`document.getElementById('toast').textContent`);
    if (!ok || errors.length) { fail++; console.log(`FAIL ${name} :: toast="${toast}" ${errors.join('; ')}`); }
    else console.log(`PASS ${name} (${toast})`);
  } catch (e) { fail++; console.log(`FAIL ${name} :: ${e.message}`); }
}
const q = sel => JSON.stringify(sel);
// Each step waits for its element (up to 5 s) rather than sleeping a fixed time: CI machines render slower.
const waitFor = async sel => { for (let i = 0; i < 50; i++) { if (await run(`!!document.querySelector(${q(sel)})`)) return; await sleep(100); } throw new Error('missing ' + sel); };
const click = async sel => { await waitFor(sel); await run(`document.querySelector(${q(sel)}).click()`); };
const fill = async (sel, value) => { await waitFor(sel); await run(`(() => { const el = document.querySelector(${q(sel)}); el.value = ${q(value)}; el.dispatchEvent(new Event('input', {bubbles:true})); el.dispatchEvent(new Event('change', {bubbles:true})); })()`); };
const submit = async sel => { await waitFor(sel); await run(`document.querySelector(${q(sel)}).requestSubmit()`); };
const feature = s => s.features.find(f => f.slug === 'order-a-cake');

await step('answer a client question (by email)', async () => {
  await go('#/needs');
  await click('form[data-q="ORD-Q1"] input[value="2 days"]');
  await fill('form[data-q="ORD-Q1"] select[name=via]', 'email');
  await submit('form[data-q="ORD-Q1"]');
}, s => { const qq = feature(s).questions.find(x => x.id === 'ORD-Q1'); return qq.status === 'answered' && qq.answer === '2 days' && qq.via === 'email'; });

let waitingBefore = 0;
await step('acknowledge what the agent recorded', async () => {
  waitingBefore = (await state()).acks.length;
  await go('#/needs');
  await click('[data-ackyes]');
}, s => s.acks.length === waitingBefore - 1);

await step('say a recorded agreement is not right, which withdraws it', async () => {
  const agreement = (await state()).acks.find(a => a.kind === 'freeze' && a.text.startsWith('agreed '));
  if (!agreement) throw new Error('no recorded agreement to dispute');
  await go('#/needs');
  await click(`[data-ackno="${agreement.id}"]`);
}, s => !s.acks.some(a => a.kind === 'freeze' && a.text.startsWith('agreed ')) && s.pending.some(p => p.request === 'wrong-statement'));

await step('approve a flow', async () => {
  await go('#/map/flows/someone-orders-a-cake');
  await click('[data-approve-flow="someone-orders-a-cake"]');
}, s => s.flows[0].versions.length === 1 && !s.flows[0].draft);

await step('report a problem on a requirement', async () => {
  await go('#/features/order-a-cake/req/ORD-3');
  await click('[data-wrong="ORD-3"]');
  await fill('[data-problem="ORD-3"] textarea', 'It let me order for Monday');
  await submit('[data-problem="ORD-3"]');
}, s => feature(s).reqs.find(r => r.id === 'ORD-3').status === 'problem' && s.pending.some(p => p.request === 'problem'));

await step('report a project problem with a screenshot', async () => {
  await go('#/problem');
  await fill('#pr-text', 'The order page is blank on my phone');
  // A real PNG chosen in the file picker (the 1x1 image the page would read from disk).
  await run(`(() => { const b = atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');
    const dt = new DataTransfer(); dt.items.add(new File([Uint8Array.from(b, c => c.charCodeAt(0))], 'shot.png', {type:'image/png'}));
    document.getElementById('pr-img').files = dt.files; })()`);
  await submit('#problem-form');
}, s => s.log.some(l => l.type === 'Incident' && l.summary === 'The order page is blank on my phone' && l.image));

await step('copy the client update, which names every known problem, and keep it as sent', async () => {
  await go('#/report');
  await run(`navigator.clipboard.writeText = t => { window.copied = t; return Promise.resolve(); }`);
  await click('[data-copy-report]');
  await submit('#sent-form');
}, async s => { const problem = feature(s).reqs.find(r => r.id === 'ORD-3').text, copied = await run('window.copied');
  return copied && copied.split('Known problems, being fixed:')[1]?.includes(problem) && s.reports.length === 1; });

await step('add an idea', async () => {
  await go('#/features/new');
  await fill('#idea-form textarea', 'Gift cards customers can buy online');
  await submit('#idea-form');
}, s => s.features.some(f => f.status === 'idea' && f.title.startsWith('Gift cards')));

await step('adopt a study', async () => {
  await go('#/studies/how-should-the-bakery-get-new-orders');
  await click('[data-study-adopt]');
}, s => s.studies.find(x => x.slug === 'how-should-the-bakery-get-new-orders').status === 'adopted' && s.decisions.some(d => d.study));

await step('approve a playbook change', async () => {
  await go('#/guide/playbook');
  await click('[data-pb][data-to="approved"]');
}, s => s.playbook.proposals.some(p => p.state === 'approved'));

await step('give a missing reason', async () => {
  await go('#/decisions/review');
  await fill('[data-review]', 'It was the cheapest host that runs Python.');
  await submit('#review-form');
}, s => !s.decisions.some(d => d.reason === 'unknown'));

await step('change a setting', async () => {
  await go('#/settings');
  await click('#settings input[name=recording][value="on-request"]');
}, s => s.settings.recording === 'on-request');

await step('take back a confirmation', async () => {
  await go('#/features/order-a-cake/req/ORD-1');
  await click('[data-takeback="ORD-1"]');
}, s => !feature(s).reqs.find(r => r.id === 'ORD-1').confirmed);

console.log(`DONE ${fail ? fail + ' fail' : 'all pass'}`);
ws.close(); chrome.kill();
process.exit(fail ? 1 : 0);
