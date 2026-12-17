// Uses the real web app like the owner would - clicks, forms and typing - then checks the records through /api/state.
// Built for the sample project in tests/sample_project.py, with test_web.more_to_do's additions.
// Usage: node app_actions.mjs <login-url> <project-folder>
import { launchChrome } from './chrome.mjs';
import { mkdtempSync, existsSync, readdirSync, readFileSync, rmSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const [login, root] = process.argv.slice(2);
// A record's text with \n line endings: LAE writes \r\n on Windows, and the steps below edit records by their text.
const readRecord = path => readFileSync(path, 'utf8').replace(/\r\n/g, '\n');
const target = await launchChrome(9800 + Math.floor(Math.random() * 150), ['--window-size=1280,1000']);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let seq = 0; const pending = new Map(); const errors = [], reportDownloads = new Map();
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.method === 'Browser.downloadWillBegin' && m.params.suggestedFilename === 'progress-report.html')
    reportDownloads.set(m.params.guid, 'started');
  if (m.method === 'Browser.downloadProgress' && reportDownloads.has(m.params.guid))
    reportDownloads.set(m.params.guid, m.params.state);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
});
const send = (method, params = {}) => new Promise(r => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async expr => {
  const res = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (res.result?.exceptionDetails) throw new Error(res.result.exceptionDetails.exception?.description || 'evaluate failed');
  return res.result?.result?.value;
};
// Chromium can create a partial download but cancel the final rename if DevTools receives a path containing "..".
const downloads = mkdtempSync(join(resolve(tmpdir()), 'lae-downloads-'));
process.on('exit', () => rmSync(downloads, { recursive: true, force: true }));
await send('Runtime.enable'); await send('Page.enable');
const behavior = await send('Browser.setDownloadBehavior', { behavior: 'allowAndName', downloadPath: downloads, eventsEnabled: true });
if (behavior.error) throw new Error('Cannot enable browser download verification: ' + JSON.stringify(behavior.error));
await send('Page.navigate', { url: login });
for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) break; }

const state = () => run(`fetch('/api/state').then(r => r.json())`);
const go = async hash => { await run(`location.hash = ${JSON.stringify(hash)}`); await sleep(200); };
// An action is done when the page stops saving (`aria-busy`) and has re-rendered; a slow machine just takes longer.
const settle = async () => { await sleep(300); for (let i = 0; i < 100; i++) { if (!await run(`document.getElementById('main').hasAttribute('aria-busy')`)) break; await sleep(100); } await sleep(300); };
// The agent writes a record, as it would in its own session: the page notices at its next check (every 4 s).
const agentWrites = async () => { const t = new Date(); utimesSync(join(root, '.lae', 'project.md'), t, t); await sleep(5000); };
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
// Real typing into whatever has focus, one character at a time.
const type = async text => { for (const ch of text) { await send('Input.insertText', { text: ch }); await sleep(20); } };
const text = sel => run(`document.querySelector(${q(sel)})?.textContent ?? null`);
// A button's accessible name: its words say the verb, its name what it acts on ("Approve" · "Approve version 2").
const named = sel => run(`document.querySelector(${q(sel)})?.getAttribute('aria-label') ?? null`);
const feature = s => s.features.find(f => f.slug === 'order-a-cake');
const plan = (s, key) => s.plans.find(p => p.key === key);
const cards = () => run(`[...document.querySelectorAll('#main [data-need]')].map(x => x.dataset.card || x.dataset.need)`);

await step('Home shows the Needs page’s first four cards, in the same order: the first as its next step', async () => {}, async () => {
  await go('#/home'); await waitFor('#h-needs');
  const home = await cards();
  await go('#/needs'); await waitFor('[data-need]');
  const page = (await cards()).slice(0, 4);
  // The owner's own question holds nothing up and Lena's does; both pages still lead with the owner's.
  return home.length === 4 && home.join() === page.join() && home[0] === 'question:REM-Q1' && home[1] === 'client:' || console.log(home, page);
});

// A choice list nobody touched once counted as unsaved input (the browser shows its first option without marking it
// chosen), so a page with one never updated itself again and only ever showed the refresh bar.
await step('a page with a choice list nobody touched still updates itself when the agent records something', async () => {
  await go('#/needs'); await waitFor('form[data-q="ORD-Q1"] select[name=via]');
  await run(`document.querySelector('#main .page').dataset.before = '1'`);
  await agentWrites();
}, async () => !await run(`!!document.querySelector('#main .page[data-before]')`) && !await run(`!!document.querySelector('.refreshbar')`));

await step('…nor do the client update and a requirement’s “It works” form hold it back, until a choice is changed', async () => {}, async () => {
  const held = [];
  for (const page of ['#/report', '#/features/order-a-cake/req/ORD-3']) { await go(page); await waitFor('#main form'); if (await run('editing()')) held.push(page); }
  await click('[data-works-form="ORD-3"] input[name=on][value=live]');
  const changed = await run('editing()');
  await click('[data-works-form="ORD-3"] input[name=on][value=local]');
  return !held.length && changed || console.log('held back:', held, 'a changed choice counts:', changed);
});

await step('answer a client question (by email)', async () => {
  await go('#/needs');
  await click('form[data-q="ORD-Q1"] input[value="2 days"]');
  await fill('form[data-q="ORD-Q1"] select[name=via]', 'email');
  await submit('form[data-q="ORD-Q1"]');
}, s => { const qq = feature(s).questions.find(x => x.id === 'ORD-Q1'); return qq.status === 'answered' && qq.answer === '2 days' && qq.via === 'email'; });

// Gate B: every answered question stayed under "Answered · waiting for agent" for ever, long after the agent had
// handled it; the spec keeps the card only until the page is left.
await step('an answered card says “Waiting for agent” until the page is left, then only the answer stays', async () => {}, async () => {
  await waitFor('#h-a');
  const here = await run(`document.querySelector('#ORD-Q1')?.textContent.includes('Waiting for agent')`);
  await go('#/home'); await waitFor('#h-needs');
  await go('#/needs'); await waitFor('[data-need]');
  const gone = !await run(`!!document.querySelector('#h-a')`);
  await go('#/features/order-a-cake/questions'); await waitFor('#ORD-Q1');
  const kept = await text('#ORD-Q1');
  return here && gone && kept.includes('2 days') && !kept.includes('Waiting for agent') || console.log({here, gone, kept});
});

let waitingBefore = 0;
await step('acknowledge what the agent recorded', async () => {
  waitingBefore = (await state()).acks.length;
  await go('#/needs');
  await click('[data-ackyes]');
}, s => s.acks.length === waitingBefore - 1);

let agreement;
await step('“That’s not right” on a recorded agreement asks first, and withdrawing changes nothing until confirmed', async () => {
  agreement = (await state()).acks.find(a => a.kind === 'freeze' && a.text.startsWith('agreed '));
  if (!agreement) throw new Error('no recorded agreement to dispute');
  await go('#/needs');
  await click(`[data-ackno="${agreement.id}"]`);
}, async s => s.acks.some(a => a.id === agreement.id) && (await text(`[data-ackno-sure="${agreement.id}"]`)) === 'Withdraw'
  && (await run('document.activeElement.dataset.acknoSure')) === agreement.id);

await step('…and confirming withdraws it', async () => {
  await click(`[data-ackno-sure="${agreement.id}"]`);
}, s => !s.acks.some(a => a.kind === 'freeze' && a.text.startsWith('agreed ')) && s.pending.some(p => p.request === 'wrong-statement'));

await step('agreeing again names the version freeze writes (a withdrawn one counts), and can be withdrawn', async () => {
  await go('#/features/order-a-cake/versions');
  await waitFor('form[data-agree="order-a-cake"]');
  if (await named('form[data-agree="order-a-cake"] button') !== 'Agree version 2') throw new Error('says ' + await named('form[data-agree="order-a-cake"] button'));
  await fill('form[data-agree="order-a-cake"] select', 'you');
  await submit('form[data-agree="order-a-cake"]');
  await settle();
  if (feature(await state()).versions[0]?.v !== 2) throw new Error('version 2 was not agreed');
  await click('[data-withdraw-agree="order-a-cake"]');
}, async s => !feature(s).versions.length && await named('form[data-agree="order-a-cake"] button') === 'Agree version 3');

await step('approve a flow', async () => {
  await go('#/map/flows/someone-orders-a-cake');
  await click('[data-approve-flow="someone-orders-a-cake"]');
}, s => s.flows[0].versions.length === 1 && !s.flows[0].draft);

await step('withdraw the flow’s approval while the agent hasn’t used it; the next one is version 2', async () => {
  await click('[data-withdraw-flow="someone-orders-a-cake"]');
  await settle();
  if (await named('[data-approve-flow="someone-orders-a-cake"]') !== 'Approve version 2') throw new Error('says ' + await named('[data-approve-flow="someone-orders-a-cake"]'));
  await click('[data-approve-flow="someone-orders-a-cake"]');
}, s => s.flows[0].versions[0]?.v === 2 && !s.flows[0].draft);

await step('ask for changes to a plan: the field closes and the plan shows the request', async () => {
  await go('#/plans/BU');
  if (!(await text('.verrow')).includes('Cost: About €1 a month plus 0.5 % of storage.')) throw new Error('cost line: ' + await text('.verrow'));
  await click('[data-changes="BU"]');
  await fill('[data-changes-form="BU"] textarea', 'Keep a copy for 30 days, not 7');
  await submit('[data-changes-form="BU"]');
}, async s => plan(s, 'BU').asked.includes('Keep a copy for 30 days, not 7') && await run(`document.querySelector('[data-changes-form="BU"]').hidden`)
  && (await text('.verrow')).includes('You asked for changes: “Keep a copy for 30 days, not 7”'));

await step('typing after your own save: no “agent updated” bar, and nothing typed is lost', async () => {
  await click('[data-changes="BU"]');
  await fill('[data-changes-form="BU"] textarea', 'Say what a night costs');
  await submit('[data-changes-form="BU"]');
  await settle();
  await click('[data-changes="BU"]');
  await type('Also keep one copy');
  await sleep(5000);  // the page's next check, which sees the records the save just changed
}, async () => !(await run(`!!document.querySelector('.refreshbar')`)) && await run(`document.activeElement.id`) === 'c-BU'
  && await run(`document.getElementById('c-BU').value`) === 'Also keep one copy');

await step('typing while the agent updates the project: only the bar shows, and typing carries on', async () => {
  await type(' off the computer');
  await agentWrites();
  await type(', please');
}, async () => await run(`!!document.querySelector('.refreshbar')`) && await run(`document.activeElement.id`) === 'c-BU'
  && await run(`document.getElementById('c-BU').value`) === 'Also keep one copy off the computer, please');

await step('a redraw that does happen puts the focus and the caret back', async () => {
  await run(`document.getElementById('c-BU').setSelectionRange(5, 5)`);
  await run('reload()');  // as after a save made elsewhere on the page
}, async () => await run(`document.activeElement.id`) === 'c-BU' && await run(`document.getElementById('c-BU').selectionStart`) === 5
  && await run(`document.getElementById('c-BU').value`) === 'Also keep one copy off the computer, please');

await step('approve a plan: the button says “Saving…” at once, then Withdraw approval shows', async () => {
  const now = await run(`(() => { const b = document.querySelector('[data-approve="BU"]'); b.click(); return [b.disabled, b.textContent]; })()`);
  if (!now[0] || now[1] !== 'Saving…') throw new Error('while saving: ' + now);
}, async s => plan(s, 'BU').status === 'approved' && plan(s, 'BU').version === 1 && await run(`!!document.querySelector('[data-withdraw-plan="BU"]')`));

await step('withdraw the plan’s approval; approving again writes the version the button names', async () => {
  await click('[data-withdraw-plan="BU"]');
  await settle();
  if (await named('[data-approve="BU"]') !== 'Approve version 2') throw new Error('says ' + await named('[data-approve="BU"]'));
  await click('[data-approve="BU"]');
}, s => plan(s, 'BU').status === 'approved' && plan(s, 'BU').version === 2);

await step('a plan changed after its approval and ready again still offers to withdraw the approved version', async () => {
  const path = join(root, '.lae', 'plans', 'back-up-the-orders-every-night', 'plan.md');
  writeFileSync(path, readFileSync(path, 'utf8').replace('saved somewhere else each night', 'saved on another computer each night'));
  await run('reload()');
  await go('#/plans/BU');
  const label = await named('[data-withdraw-plan="BU"]');
  if (label !== 'Withdraw approval of version 2') throw new Error('withdraw button: ' + label + ' · row: ' + await text('.verrow'));
  await click('[data-withdraw-plan="BU"]');
}, s => plan(s, 'BU').status === 'waiting' && plan(s, 'BU').version === 0 && plan(s, 'BU').next === 3);

await step('a feature’s plan says once that it’s approved: no extra chip, pill or header line', async () => {
  await go('#/features/order-a-cake/plan');
  await waitFor('.verrow');
}, async () => { const words = await text('#main');
  return (words.match(/approved/gi) || []).length === 1 && !words.includes('Feature plan') && (await text('.verrow')).startsWith('Version 1 · approved'); });

await step('a plan approved before and changed since, still unfinished, keeps showing its approved version', async () => {
  const path = join(root, '.lae', 'features', 'order-a-cake', 'plan.md');
  writeFileSync(path, readRecord(path).replace('## Cost\nNone.\n', '## Cost\n'));
  await run('reload()');
  await go('#/plans/ORD');
}, async s => { const row = await text('.verrow'), ok = plan(s, 'ORD').status === 'drafting' && row.startsWith('Version 1 · approved')
  && row.includes('changed since; before you can approve the change, your agent still has to add what it costs');
  const path = join(root, '.lae', 'features', 'order-a-cake', 'plan.md');
  writeFileSync(path, readRecord(path).replace('## Cost\n', '## Cost\nNone.\n'));
  return ok || console.log(row); });

let filed;
await step('the Plans list files a plan being changed where its approved version is, and says so', async () => {
  const path = join(root, '.lae', 'features', 'order-a-cake', 'plan.md'), was = readRecord(path);
  // The agent rewrites the steps: until it's done the plan has none, while the approved version is still being built.
  writeFileSync(path, was.replace(/## Steps\n[\s\S]*?(?=\n## )/, '## Steps\n'));
  await run('reload()');
  await go('#/plans');
  filed = await run(`[...document.querySelectorAll('#main section.panel, #main details.panel')].map(g => [g.querySelector('h2')?.firstChild?.textContent.trim(), g.querySelector('a[href="#/plans/ORD"]')?.textContent]).find(([, row]) => row)`);
  writeFileSync(path, was);
  await run('reload()');
}, () => (filed?.[0] === 'In progress' && filed[1].includes('of 2 steps done · being changed')) || console.log(filed));

await step('“It works” sits beside the check steps and starts from your computer while nothing is live', async () => {
  await go('#/features/order-a-cake/req/ORD-3');
  if (!await run(`document.querySelectorAll('#main .req').length === 1 && document.querySelector('#main .req.open').id === 'req-ORD-3'`)) {
    throw new Error('The linked requirement did not open on its own');
  }
  const section = await run(`document.querySelector('[data-works="ORD-3"]').closest('dd')?.previousElementSibling.textContent`);
  if (section !== 'How to check') throw new Error('Result action is outside the check steps');
  await click('[data-works="ORD-3"]');
}, async s => !s.live && await run(`document.querySelector('[data-works-form="ORD-3"] [name=on]:checked').value`) === 'local');

await step('report a problem on a requirement', async () => {
  await go('#/features/order-a-cake/req/ORD-3');
  await click('[data-wrong="ORD-3"]');
  await fill('[data-problem="ORD-3"] textarea', 'It let me order for Monday');
  await submit('[data-problem="ORD-3"]');
}, s => feature(s).reqs.find(r => r.id === 'ORD-3').status === 'problem' && s.pending.some(p => p.request === 'problem'));

// Every return to Home used to count as a new visit, so following one of the panel's links and pressing Back emptied it.
let afterBack;
await step('Home shows what changed since the last visit, keeps it after you follow one of its links and come back, and while you look', async () => {
  await send('Page.reload');  // a new visit
  for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) break; }
  await go('#/home');
  await waitFor('.since a[href$="/req/ORD-3"]');
  await click('.since a[href$="/req/ORD-3"]');
  await waitFor('#req-ORD-3');
  await run('history.back()'); await sleep(400);
  afterBack = await text('.since');
  await agentWrites();
}, async () => { const said = t => /ORD-3 .*problem reported/i.test(t || ''); return said(afterBack) && said(await text('.since')) || console.log(afterBack); });

// A 1x1 PNG, as a screenshot pasted, dropped or chosen would arrive.
const PNG = `(() => { const b = atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');
  const dt = new DataTransfer(); dt.items.add(new File([Uint8Array.from(b, c => c.charCodeAt(0))], 'shot.png', {type:'image/png'})); return dt; })()`;
const key = async (k, code = k) => { for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: k, code, windowsVirtualKeyCode: {ArrowRight:39, ArrowLeft:37}[k] || 0 }); await sleep(50); };

// The browser's "Please fill out this field" bubble once said what was missing; the page says it, under the field.
let said;
await step('an empty problem report says what is missing under the box, in the page’s words', async () => {
  await go('#/problem'); await waitFor('#problem-form');
  await submit('#problem-form');
  said = await run(`[document.getElementById('problem-form').noValidate, document.activeElement.id, document.getElementById('pr-text').getAttribute('aria-invalid'), document.getElementById(document.getElementById('pr-text').getAttribute('aria-describedby'))?.textContent]`);
}, s => !s.log.some(l => l.type === 'Incident') && said[0] && said[1] === 'pr-text' && said[2] === 'true' && said[3] === 'Say what happened.' || console.log(said));

await step('report a project problem with a screenshot pasted into the box, saying where with the keyboard', async () => {
  await fill('#pr-text', 'The order page is blank on my phone');
  if (await run(`!!document.querySelector('#problem-form .ferr')`)) throw new Error('the message stayed after typing');
  await run(`document.getElementById('pr-text').dispatchEvent(new ClipboardEvent('paste', {clipboardData: ${PNG}, bubbles: true, cancelable: true}))`);
  await waitFor('#problem-form .shotprev img');
  // Where?: a segmented control; the arrow keys move the choice, as in any radio group.
  await run(`document.querySelector('#problem-form [name=where]:checked').focus()`);
  await key('ArrowRight'); await key('ArrowRight');
  if (await run(`document.querySelector('#problem-form [name=where]:checked').value`) !== 'local') throw new Error('the arrow keys did not move the choice');
  await submit('#problem-form');
}, async s => {
  const l = s.log.find(l => l.type === 'Incident' && l.summary === 'The order page is blank on my phone');
  return l?.image && l.incident.on === 'local' && await run('location.hash') === `#/activity/${l.id}`
    && (await text('.incident-quote')) === l.summary;
});

await step('the incident journal searches the owner’s report and restores the selected row on Back', async () => {
  await go('#/history/incidents');
  await fill('#q-incidents', 'blank on my phone');
  await waitFor('#main .entry .t a');
  await run(`document.querySelector('#main .entry .t a').focus(); document.activeElement.click()`);
  await waitFor('.incident-record');
  await run('history.back()');
  await waitFor('#q-incidents');
}, async () => await run(`document.querySelector('#q-incidents').value === 'blank on my phone' && document.activeElement.matches('.entry .t a')`));

// Real browser/server round trip, with the network interruption before the write or after its response.
for (const phase of ['before write', 'after write']) {
  const title = 'Incident interrupted ' + phase;
  let received, editorLocked;
  await step('an incident retried ' + phase + ' resolves to one report and keeps its draft', async () => {
    await go('#/problem/incidents'); await waitFor('#pr-text');
    await fill('#pr-text', title);
    await run(`(() => {
      const original = window.fetch;
      window.fetch = async (input, options) => {
        if (input !== '/api/act' || JSON.parse(options?.body || '{}').action !== 'incident') return original(input, options);
        window.fetch = original;
        window.incidentFirstReceipt = null;
        if (${JSON.stringify(phase)} === 'after write') {
          const res = await original(input, options);
          window.incidentFirstReceipt = (await res.json()).record;
        }
        throw new TypeError('Test interrupted the incident response');
      };
    })()`);
    await submit('#problem-form'); await waitFor('#problem-form .incident-save-note');
    await run('poll()');
    if (await run("!!document.querySelector('.refreshbar')")) throw new Error('an unconfirmed owner save was attributed to the agent');
    received = await run('window.incidentFirstReceipt');
    editorLocked = await run(`document.getElementById('pr-text').matches(':disabled') && document.querySelector('#pr-text').value === ${JSON.stringify(title)}`);
    if (!editorLocked) throw new Error('an uncertain retry did not retain and lock the draft');
    await submit('#problem-form');
  }, async s => {
    const reports = s.log.filter(l => l.type === 'Incident' && l.summary === title);
    return reports.length === 1 && (!received || received === reports[0].id) && await run('location.hash') === '#/activity/' + reports[0].id;
  });
}

for (const phase of ['before write','after write']) {
  const title = 'Idea interrupted ' + phase;
  await step('an uncertain idea ' + phase + ' resolves as one save', async () => {
    await go('#/features/new'); await waitFor('#idea'); await fill('#idea',title);
    await run(`(() => { const original = window.fetch; window.fetch = async (input,opts) => {
      if (input !== '/api/act' || JSON.parse(opts?.body || '{}').action !== 'idea') return original(input,opts);
      window.fetch = original;
      if (${JSON.stringify(phase)} === 'after write') await (await original(input,opts)).json();
      throw new TypeError('Test interrupted the idea response');
    }; })()`);
    await submit('#idea-form'); await waitFor('#idea-form [role=status]');
    await run('poll()');
    if (await run("!!document.querySelector('.refreshbar')")) throw new Error('checking for other work misattributed the submitted idea');
    if (!await run(`document.querySelector('#idea').readOnly && document.querySelector('#idea').value === ${JSON.stringify(title)}`)) throw new Error('the retry lost or unlocked its draft');
    await submit('#idea-form');
  }, async s => s.features.filter(f => f.title === title).length === 1 && await run('location.hash') === '#/features');
}

let shots;
await step('a picture is dropped onto the problem box, removed, then added with “Add a picture”', async () => {
  await go('#/problem'); await waitFor('#problem-form');
  await fill('#pr-text', 'The email had no pickup day');
  const zone = '#problem-form .dropzone';
  await run(`(() => { const z = document.querySelector(${q(zone)}), dt = ${PNG}; z.dispatchEvent(new DragEvent('dragover', {dataTransfer: dt, bubbles: true, cancelable: true}));
    window.over = z.classList.contains('over'); z.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true})); })()`);
  await waitFor(zone + ' .shotprev img');
  shots = [await run('window.over'), await run(`document.getElementById('pr-text').value`)];
  await click('[data-shot-remove="id:problem-form"]'); await sleep(100);
  shots.push(await run(`!!document.querySelector(${q(zone + ' .shotprev')})`));
  // "Add a picture" opens the hidden file input; here the file is set on it as the picker would.
  await run(`(() => { const i = document.querySelector('[data-shot-file="id:problem-form"]'); i.files = ${PNG}.files; i.dispatchEvent(new Event('change', {bubbles: true})); })()`);
  await waitFor(zone + ' .shotprev img');
  shots.push(await run(`[...document.querySelectorAll('#main input[type=file]')].every(i => i.hidden)`));
  // Left unsent: the picture removed and the box emptied, so nothing holds the page back.
  await click('[data-shot-remove="id:problem-form"]'); await fill('#pr-text', '');
}, async () => shots[0] && shots[1] === 'The email had no pickup day' && !shots[2] && shots[3] && !await run('editing()') || console.log(shots));

// The element is scrolled into view only when it's off screen, then pressed where it is, as a person would.
const press = async sel => {
  await waitFor(sel);
  await run(`(() => { const el = document.querySelector(${q(sel)}), r = el.getBoundingClientRect(); if (r.top < 0 || r.bottom > innerHeight) el.scrollIntoView({block:'center'}); })()`);
  await sleep(100);
  const [x, y] = await run(`(() => { const r = document.querySelector(${q(sel)}).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
  for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mousePressed' ? 1 : 0, clickCount: 1 });
  await sleep(200);
};
let clientReport, downloadedReport;
await step('copy and save the client update, which name every known problem', async () => {
  await go('#/report');
  await run(`navigator.clipboard.writeText = t => { window.copied = t; return Promise.resolve(); }`);
  await press('[data-copy-report]');
  await waitFor('[data-save-report]');
  // Snapshot at the actual clicked control; a separately fetched report can change independently.
  await run(`document.addEventListener('click', e => {
    if (e.target.closest('[data-save-report]')) window.reportAtClick = D.report.html;
  }, true)`);
  await press('[data-save-report]');
  clientReport = await run('window.reportAtClick');
  for (let i = 0; i < 100; i++) {
    const done = [...reportDownloads.entries()].find(([id, status]) => status === 'completed' && existsSync(join(downloads,id)));
    if (done) { downloadedReport = join(downloads, done[0]); break; }
    await sleep(100);
  }
  if (!downloadedReport) throw new Error('Browser did not confirm the report download: ' + JSON.stringify([...reportDownloads]) +
    ' · files: ' + readdirSync(downloads).join(', '));
}, async s => {
  const problem = feature(s).reqs.find(r => r.id === 'ORD-3').text, copied = await run('window.copied');
  const saved = readFileSync(downloadedReport, 'utf8');
  if (saved !== clientReport) throw new Error('Downloaded HTML differs from the displayed report.');
  if (!copied?.split('Known problems, being fixed:')[1]?.includes(problem))
    throw new Error('Copied text did not name the reported problem.');
  return true;
});

await step('add an idea', async () => {
  await go('#/features/new');
  await fill('#idea-form textarea', 'Gift cards customers can buy online');
  await submit('#idea-form');
}, s => s.features.some(f => f.status === 'idea' && f.title.startsWith('Gift cards')));

// ----- studies, with the real mouse -----

// test_web.more_studies adds LENA (another ready choice) and TABLET (one that waits and recommends nothing yet).
const ORDERS = 'how-should-the-bakery-get-new-orders', LENA = 'where-should-lena-see-new-orders', TABLET = 'which-tablet-should-the-shop-buy';
const study = (s, slug) => s.studies.find(x => x.slug === slug);
const studyDecision = (s, slug) => s.decisions.find(d => d.id === study(s, slug).decision);
const topPanel = () => text('#main section.rec');

// `picture: image figures/order-email.png` passed `lae study ready` and the step showed no picture at all.
const stepPicture = () => run(`(() => { const body = document.querySelector('#study-walkthrough .stepbody'), img = body?.querySelector('img.stepfig'),
  h = body?.querySelector('h3').getBoundingClientRect(), p = body?.querySelector(':scope > p').getBoundingClientRect(), r = img?.getBoundingClientRect();
  return img && { alt: img.alt, loaded: img.complete && img.naturalWidth === 560, src: img.getAttribute('src'), between: r.top >= h.bottom && r.bottom <= p.top,
    fits: r.right <= body.getBoundingClientRect().right + 1, flows: document.querySelectorAll('#study-walkthrough .flowlist, #study-walkthrough .flowline').length }; })()`);
let pictured, phonePicture;
await step('a step’s picture from the study’s figures shows in that step, described by its title, on a phone too', async () => {
  await go(`#/studies/${ORDERS}`);
  await press(`[data-study-step="${ORDERS}:2"]`);
  for (let i = 0; i < 50 && !(await stepPicture())?.loaded; i++) await sleep(100);
  pictured = await stepPicture();
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await run('render(true)');
  // The redraw makes a new image; a slow machine takes a moment to show it again.
  for (let i = 0; i < 50 && !(await stepPicture())?.loaded; i++) await sleep(100);
  phonePicture = await stepPicture();
  await send('Emulation.clearDeviceMetricsOverride'); await run('render(true)'); await sleep(300);
}, () => pictured?.alt === 'Lena gets an email' && pictured.loaded && pictured.src === `/api/figure/${ORDERS}/order-email.png` && pictured.between
  && pictured.flows === 0 && phonePicture?.loaded && phonePicture.between && phonePicture.fits || console.log(JSON.stringify({ pictured, phonePicture })));

// Cancel once focused the recommendation's Adopt at the top of the page, so the page jumped away from the options.
let strip, cancelled;
await step('“Adopt this instead” says what you accept with that option; Cancel returns to the button that opened it', async () => {
  await go(`#/studies/${ORDERS}`);
  await press(`[data-study-pick="${ORDERS}:O3"]`);
  strip = await text('.pick p');
  const y = await run('scrollY');
  await press(`.pick [data-study-pick="${ORDERS}:"]`);
  cancelled = { focus: await run('document.activeElement.dataset.studyPick'), moved: Math.abs(await run('scrollY') - y), open: await run(`!!document.querySelector('.pick')`) };
}, s => study(s, ORDERS).status === 'ready' && strip.startsWith('Adopt An order screen in the shop? You accept: Nobody sees orders while the shop is closed.')
  && cancelled.focus === `${ORDERS}:O3` && cancelled.moved < 100 && !cancelled.open || console.log(strip, cancelled));

// After adopting another option, the top of the page still said "You give up" with the recommendation's trade-off;
// and the strip's button was gone, so the focus fell to the page and the confirmation at the top was out of sight.
await step('adopt another option: the decision is that option, and the top shows what you accept with it, not the recommendation’s', async () => {
  await press(`[data-study-pick="${ORDERS}:O3"]`);
  await press(`.pick [data-study-adopt="${ORDERS}"]`);
}, async s => { const top = await topPanel(), focus = await run(`(() => { const a = document.activeElement, r = a.getBoundingClientRect();
    return { id: a.id, text: a.textContent, seen: r.top >= 0 && r.bottom <= innerHeight }; })()`);
  return study(s, ORDERS).status === 'adopted' && study(s, ORDERS).adopted === 'O3' && studyDecision(s, ORDERS)?.title === 'An order screen in the shop'
    && top.includes('Nobody sees orders while the shop is closed.') && top.includes('Lena misses an order while the shop is closed.')
    && !top.includes('Orders arrive among Lena') && !top.includes('Lena misses an order that was in her inbox.')
    && focus.id === 'study-state' && focus.text.includes('Adopted as An order screen in the shop') && focus.seen || console.log(top, focus); });
// The walkthrough describes the recommendation; under "Adopted as An order screen" it was still called "How it works".
await step('after adopting another option, the walkthrough says it describes the recommendation', async () => {},
  async () => await text('#h-walk') === 'How the recommendation would have worked' || console.log(await text('#h-walk')));

// A study set aside with its decision kept lost its link to that decision.
await step('set aside an adopted study: it asks why, then whether its decision stays; kept, it still stands and the study links to it', async () => {
  await press(`.head [data-study-aside="${ORDERS}"]`);
  await press('#study-aside button[type=submit]');
  if (await run('document.activeElement.id') !== 'aside-why') throw new Error('an empty reason was not asked for');
  await type('We open a shop window first');
  await press('#study-aside label.opt:has(input[value=keep])');
  await press('#study-aside button[type=submit]');
}, async s => { const dec = studyDecision(s, ORDERS);
  return study(s, ORDERS).status === 'aside' && study(s, ORDERS).aside === 'We open a shop window first' && dec?.status === 'accepted'
    && await run(`!!document.querySelector('#main .head a[href="#/decisions/${dec.id}"]')`); });

await step('adopt the recommended option: Adopt names it and what you accept; the decision says it came from the study', async () => {
  await go(`#/studies/${LENA}`);
  const row = await text('.rec-act'), adopt = await named(`.rec-act [data-study-adopt="${LENA}"]`);
  if (adopt !== 'Adopt Email each order' || !row.includes('You accept: Orders arrive among Lena')) throw new Error(row + ' · ' + adopt);
  await press(`.rec-act [data-study-adopt="${LENA}"]`);
}, async s => { const dec = studyDecision(s, LENA), top = await topPanel();
  return study(s, LENA).status === 'adopted' && study(s, LENA).adopted === 'O1' && dec?.reason === 'study' && dec.reasonBy === 'you'
    && top.includes('You give up') && top.includes('Orders arrive among Lena') && await text('#h-walk') === 'How it works' || console.log(top, await text('#h-walk')); });

// Revisit if showed the record's list dash ("- Lena misses …") and only its first sign.
await step('…then set it aside and withdraw its decision: the decision says so, reads its signs without dashes and links back', async () => {
  await press(`.head [data-study-aside="${LENA}"]`);
  await type('Lena wants to try the tablet first');
  await press('#study-aside label.opt:has(input[value=withdraw])');
  await press('#study-aside button[type=submit]');
  await settle();
  await go(`#/decisions/${studyDecision(await state(), LENA).id}`);
}, async s => { const page = await text('#main .detail');
  return studyDecision(s, LENA)?.status === 'withdrawn' && page.includes('Withdrawn') && page.includes('Lena wants to try the tablet first')
    && page.includes('From the study, adopted by you') && page.includes('Revisit ifLena misses an order that was in her inbox.')
    && await run(`!!document.querySelector('#main .detail a[href="#/studies/${LENA}"]')`) || console.log(page); });

await step('mark an explain study as read', async () => {
  await go('#/studies/how-does-an-order-get-saved');
  await press('[data-study-read]');
}, async s => study(s, 'how-does-an-order-get-saved').status === 'read' && /Read \d/.test(await text('#main .head .meta'))
  && !await run(`!!document.querySelector('[data-study-read]')`));

// ----- decisions your agent recommends -----
// A proposed decision said "Waiting for your decision", but nothing in the app could decide it, and Needs you didn't list it.
const MAILBOX = "Send order emails from the shop's own mailbox", CLOSE = 'Close online orders at 6 pm the day before';
const decision = (s, title) => s.decisions.find(d => d.title === title);
let decided;
await step('Needs you lists what your agent recommends; Accept, beside “Waiting for your decision”, is your yes', async () => {
  await go('#/needs');
  const card = await text(`[data-card="decision:${decision(await state(), MAILBOX).id}"]`);
  if (!card?.includes(`Your agent recommends: ${MAILBOX}`)) throw new Error('card: ' + card);
  await press(`[data-card="decision:${decision(await state(), MAILBOX).id}"] a`);
  await waitFor('[data-dec-accept]');
  decided = { waiting: await run(`document.getElementById('main').innerText.split('Waiting for your decision').length - 1`), row: await text('#main .decide') };
  await press('[data-dec-accept]');
}, async s => { const d = decision(s, MAILBOX);
  return decided.waiting === 1 && decided.row.includes('Waiting for your decision') && d.status === 'accepted' && d.decided === 'You decided'
    && s.pending.some(p => p.request === 'decision-accepted' && p.ref === d.id) && !await run(`!!document.querySelector('#main .decide')`)
    && await run('document.activeElement.id') === 'dt' && !(await cards()).includes(`decision:${d.id}`) || console.log(decided, d); });

await step('“Not this” asks why, tells your agent, and leaves the decision recommended until your agent answers', async () => {
  await go(`#/decisions/${decision(await state(), CLOSE).id}`);
  await press('[data-dec-not]');
  if (await run('document.activeElement.id') !== 'dec-why') throw new Error('Not this did not ask why');
  await type('Regulars order late in the evening');
  await press('#dec-not button[type=submit]');
}, async s => { const d = decision(s, CLOSE), said = await text('#dec-said');
  return d.status === 'proposed' && s.pending.some(p => p.request === 'decision-not-this' && p.ref === d.id)
    && said === 'You said not this: “Regulars order late in the evening” · Waiting for agent' && !await run(`!!document.querySelector('[data-dec-accept]')`)
    && await run(`pendingText(D.pending.find(p => p.request === 'decision-not-this'))`) === `Not this: ${CLOSE}` || console.log(said); });

// A study whose decision was replaced went back to the recommendation, as if nothing had happened.
await step('a study whose decision was replaced says so at the top, with the decision that replaced it', async () => {
  const s = await state(), old = studyDecision(s, 'which-service-should-send-the-order-emails'), now = decision(s, MAILBOX);
  const file = join(root, '.lae', 'decisions', readdirSync(join(root, '.lae', 'decisions')).find(f => f.startsWith(old.id)));
  writeFileSync(file, readRecord(file).replace('status: accepted', 'status: replaced').replace('replaced_by: []', `replaced_by:\n- ${now.id}`));
  await run('reload()');
  await go('#/studies/which-service-should-send-the-order-emails');
}, async s => { const top = await topPanel(), now = decision(s, MAILBOX);
  return top.trim() === `Replaced by a later decision: ${MAILBOX}` && await run(`!!document.querySelector('#main section.rec a[href="#/decisions/${now.id}"]')`) || console.log(top); });

// What a study waits for was shown as the agent's bare phrase ("the price list from …"); and while it waited for
// evidence, every option offered "Adopt this", a decision the study never recommended (gate review, finding 3).
await step('a study that waits for evidence says what for in plain words, and offers no option to adopt until then', async () => {
  await go(`#/studies/${TABLET}`);
}, async () => (await text('.waits')).trim() === 'Waiting for: the price list from the tablet supplier, which arrives on Friday'
  && await run(`!document.querySelector('[data-study-pick], [data-study-adopt]')`));

const inView = sel => run(`(() => { const r = document.querySelector(${q(sel)}).getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })()`);
let hidden;
await step('evidence beside the claims: an option’s evidence names its kind and brings that item into view', async () => {
  await run('window.scrollTo(0, 0)');
  hidden = !await inView('#ev-E1');
  await press('#study-options [data-jump="ev-E1"]');
  await sleep(300);
}, async () => hidden && (await text('#study-options [data-jump="ev-E1"]')).startsWith('From the docs · opened ') && await inView('#ev-E1'));

await step('approve a playbook change', async () => {
  await go('#/guide/playbook');
  await click('[data-pb][data-to="approved"]');
}, s => s.playbook.proposals.some(p => p.state === 'approved'));

await step('give a missing reason', async () => {
  await go('#/decisions/review');
  await fill('[data-reason]', 'It was the cheapest host that runs Python.');
  await submit('#review-form');
}, s => !s.decisions.some(d => d.reason === 'unknown'));

await step('change a setting with the keyboard on its segmented control', async () => {
  await go('#/settings');
  await waitFor('#settings [role=radiogroup] input[name=recording]:checked');
  await run(`document.querySelector('#settings input[name=recording]:checked').focus()`);
  await key('ArrowRight');
}, s => s.settings.recording === 'on-request');

await step('Plan and Checkpoint choices fit without splitting words at narrow and intermediate widths in both themes', async () => {
  const priorTheme = await run("document.documentElement.dataset.theme || 'auto'");
  try {
    for (const width of [320, 360, 390, 761, 768, 820, 900, 1440]) for (const theme of ['light', 'dark']) {
      await send('Emulation.setDeviceMetricsOverride', { width, height: 1000, deviceScaleFactor: 1, mobile: width < 600 });
      await run(`setTheme(${q(theme)})`);
      const result = await run(`(() => {
        const inside = (a,b) => a.left >= b.left - 1 && a.right <= b.right + 1;
        const groups = ['planFor', 'checkpoints'].map(name => {
          const row = document.querySelector('.setting:has(input[name=' + name + '])');
          const control = row.querySelector('.segc');
          const labels = [...control.querySelectorAll('label')];
          const controlBox = control.getBoundingClientRect();
          const broken = labels.filter(label => {
            const box = label.getBoundingClientRect();
            const words = document.createRange();
            words.selectNodeContents(label);
            if (!inside(box, controlBox) || (${width} <= 390 && box.height < 44) ||
                ![...words.getClientRects()].every(r => inside(r, box))) return true;
            const nodes = document.createTreeWalker(label,NodeFilter.SHOW_TEXT);
            for (let text = nodes.nextNode(); text; text = nodes.nextNode()) for (const m of text.textContent.matchAll(/\\S+/g)) {
              words.setStart(text, m.index); words.setEnd(text, m.index + m[0].length);
              if (new Set([...words.getClientRects()].map(r => r.top)).size !== 1) return true;
            }
            return false;
          }).map(label => label.textContent.trim());
          return { name, count: labels.length, broken, fits: inside(controlBox, row.getBoundingClientRect()) };
        });
        return { theme: document.documentElement.dataset.theme, groups, fits: document.documentElement.scrollWidth <= ${width} + 1 };
      })()`);
      if (result.theme !== theme || result.groups[0].count !== 4 || result.groups[1].count !== 3 ||
          result.groups.some(group => group.broken.length || !group.fits) || !result.fits)
        throw new Error(`${width} px ${theme}: ${JSON.stringify(result)}`);
    }
  } finally {
    await send('Emulation.clearDeviceMetricsOverride');
    await run(`setTheme(${q(priorTheme)})`);
  }
}, () => true);

await step('turn on plan reviews explicitly', async () => {
  await click('#settings label:has(input[name=planFor][value=large])');
}, s => s.settings.planFor === 'large');

await step('turn off the plan requirement without removing plans', async () => {
  await click('#settings label:has(input[name=planFor][value=off])');
}, async s => s.settings.planFor === 'off' && s.plans.length > 0 &&
  (await text('#settings .setting:has(input[name=planFor]) .hint')).includes('Plans are available when you ask.'));

await step('retire a house rule, then adopt it again', async () => {
  await go('#/decisions/preferences');
  await click('[data-pref="RULE-1"][data-to="retired"]');
  await settle();
  if ((await state()).prefs.find(p => p.id === 'RULE-1').status !== 'retired') throw new Error('not retired');
  await click('[data-pref="RULE-1"][data-to="adopted"]');
}, s => s.prefs.find(p => p.id === 'RULE-1').status === 'adopted');

await step('take back a confirmation', async () => {
  await go('#/features/order-a-cake/req/ORD-1');
  await click('[data-takeback="ORD-1"]');
}, s => !feature(s).reqs.find(r => r.id === 'ORD-1').confirmed);

let noted;
await step('Mark as sent keeps the text that was copied and saved, though the update changed since', async () => {
  await click('[data-wrong="ORD-1"]');  // a new known problem: the update now reads differently
  await fill('[data-problem="ORD-1"] textarea', 'The cake list is empty');
  await submit('[data-problem="ORD-1"]');
  await settle();
  await go('#/report');
  noted = (await text('#main')).includes('The update changed after you saved it.');
  await run(`(() => { const real = window.fetch; window.fetch = (url, opts) => { if (url === '/api/act') window.posted = JSON.parse(opts.body); return real(url, opts); }; })()`);
  await submit('#sent-form');
}, async s => { const posted = await run('window.posted'), copied = await run('window.copied');
  return noted && posted?.action === 'report-sent' && posted.text === copied && s.report.text !== copied && s.reports.length === 1; });

console.log(`DONE ${fail ? fail + ' fail' : 'all pass'}`);
ws.close();
process.exit(fail ? 1 : 0);
