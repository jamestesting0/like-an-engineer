// The reworked pages with real mouse, keyboard and reloads (Chrome DevTools protocol): the sidebar; History (work and
// decisions in one place, with the old addresses still working); client notes inside Features; a flow as a numbered
// list (whole steps, inline code, the lane gutter, a loop, selecting a step, the phone layout); and the gate review's page
// findings (a study waiting on the owner's priority, "Choose this if", Decline, toasts, tab bars, contrast, Needs you's order, a
// study's step after a reload, a log entry's workflow). Built for the sample project with test_web.more_to_do,
// more_studies and pages_extras. Usage: node app_pages.mjs <login-url>
import { launchChrome } from './chrome.mjs';

const [login] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));
let fail = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' :: ' + detail}`); if (!ok) fail++; };
try {
  const target = await launchChrome(9100 + Math.floor(Math.random() * 190), ['--window-size=1440,1000']);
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
  const q = sel => JSON.stringify(sel);
  const loaded = async () => { for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) return; } };
  const wide = () => send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  const phone = () => send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  const theme = value => send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value }] });
  await send('Runtime.enable'); await send('Page.enable');
  await wide(); await theme('light');
  // A transient failure on the first read must not leave the main region blank or require a page reload.
  const interrupted = await send('Page.addScriptToEvaluateOnNewDocument', {source: `{
    const original = window.fetch;
    window.fetch = (...args) => String(args[0]).endsWith('/api/state') && !window.allowFirstRead
      ? Promise.reject(new TypeError('First project read interrupted')) : original(...args);
  }`});
  await send('Page.navigate', { url: login });
  for (let i=0; i<100 && !await run("!!document.querySelector('[data-read-retry]')"); i++) await sleep(50);
  check('a first-read failure shows a recovery action instead of a blank page', await run("!!document.querySelector('[data-read-retry]') && !!document.querySelector('#main h1')"));
  await run("window.allowFirstRead = true; document.querySelector('[data-read-retry]')?.click()");
  await loaded();
  await send('Page.removeScriptToEvaluateOnNewDocument', {identifier:interrupted.result.identifier});
  check('Try again opens the actual project without a page reload', await run("D?.project != null || !!D?.features?.length"));

  const go = async hash => { await run(`location.hash = ${q(hash)}`); await sleep(350); };
  const reload = async () => { await send('Page.reload'); await loaded(); await sleep(300); };
  const text = sel => run(`document.querySelector(${q(sel)})?.textContent ?? null`);
  // A toast replaces the one before it a moment after the click lands; a slow machine shows the old one for a while.
  const toastSays = async want => { for (let i = 0; i < 50 && await text('#toast') !== want; i++) await sleep(100); return text('#toast'); };
  const rect = sel => run(`(() => { const r = document.querySelector(${q(sel)})?.getBoundingClientRect(); return r ? [r.left, r.top, r.width, r.height] : null; })()`);
  const mouse = (type, x, y) => send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mousePressed' ? 1 : 0, clickCount: 1 });
  async function press(sel) {
    for (let i = 0; i < 50 && !await run(`!!document.querySelector(${q(sel)})`); i++) await sleep(100);
    await run(`document.querySelector(${q(sel)}).scrollIntoView({block:'center'})`); await sleep(150);
    const [x, y, w, h] = await rect(sel);
    await mouse('mousePressed', x + w / 2, y + h / 2); await mouse('mouseReleased', x + w / 2, y + h / 2); await sleep(250);
  }
  const key = async (k, code, vk) => { for (const type of ['rawKeyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: k, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk }); await sleep(250); };
  const settle = async () => { await sleep(300); for (let i = 0; i < 100; i++) { if (!await run(`document.getElementById('main').hasAttribute('aria-busy')`)) break; await sleep(100); } await sleep(300); };
  // A section that throws counts as one failure; the next section still runs.
  const section = async (name, fn) => { try { await fn(); } catch (e) { fail++; console.log(`FAIL ${name} :: ${e.stack || e}`); } finally { await wide(); } };
  const navCurrent = () => text('#nav [aria-current="page"] span');
  const tabCurrent = () => run(`document.querySelector('#main .tabs [aria-current="page"]')?.firstChild.textContent ?? null`);   // without its count

  // --- the sidebar ---
  await section('the sidebar', async () => {
    check('the sidebar: Home, Project guide, Needs you · Features, Plans, Studies · History, How it works, Workflows · Settings',
      (await run(`[...document.querySelectorAll('#nav > li')].map(li => li.classList.contains('sep') ? '·' : li.querySelector('span').textContent).join(', ')`))
        === 'Home, Project guide, Needs you, ·, Features, Plans, Studies, ·, History, How it works, Workflows, ·, Settings',
      await run(`[...document.querySelectorAll('#nav > li')].map(li => li.textContent).join(', ')`));
  });
  // Decisions are dated by instant, with a retained Calendar date when no time was recorded.
  await section('Decision dates and filtering', async () => {
    const order = await run(`(() => {
      const row = (id, when) => ({id, title:id, when});
      const a = row('A','2026-12-17T00:15:00+02:00'), b = row('B','2026-12-16T22:15:00Z');
      const earlier = row('Early','2026-12-16T22:10:00Z'), literal = row('Cal','2026-12-01'), missing = row('No time',null);
      return [decisionDay(a) === decisionDay(b), decisionDay(literal), decisionDay(missing), [earlier,a,missing].sort((a,b)=>compareDecisions(a,b,-1)).map(x=>x.id)];
    })()`);
    check('dates group by viewer time zone, date-only stays literal, chronology precise and undated sorts last', JSON.stringify(order) === JSON.stringify([true,'2026-12-01','',['A','Early','No time']]), JSON.stringify(order));
    await go('#/history/decisions');
    const before = await run(`[...document.querySelectorAll('.decision-archive .decision-row')].map(a=>a.href)`);
    await press('[data-coll-sheet="decisions"]');
    check('short decision lists still expose the filter affordance and date groups', before.length && await run(`!!document.querySelector('.dec-day h2') && document.querySelector('.collfilters').classList.contains('open')`));
    const input = (v) => run(`(() => { const q = document.getElementById('q-decisions'); q.value=${JSON.stringify(v)};q.dispatchEvent(new Event('input',{bubbles:true})); })()`);
    await input('ZYZ no match z09'); await sleep(350);
    check('zero matches still offers Clear filters', (await text('.noresults'))?.includes('No decisions match') && await run(`!!document.querySelector('[data-coll-clear="decisions"]')`));
    await press('[data-coll-clear="decisions"]');
    check('clear restores the original decision links', await run(`[...document.querySelectorAll('.decision-archive .decision-row')].map(a=>a.href).join()`) === before.join());
    await press('[data-coll-sheet="decisions"]');
  });
  // --- History: work and decisions in one place ---
  await section('History: work and decisions in one place', async () => {
    await go('#/history');
    const all = await run(`({ tab: document.querySelector('#main .tabs [aria-current="page"]')?.textContent, work: document.querySelectorAll('#main .entry').length,
      decisions: [...document.querySelectorAll('#main [data-kind="decision"]')].map(r => ({ icon: r.querySelector('.kind')?.textContent.startsWith('Decision'), why: r.querySelector('.why')?.textContent || r.querySelector('.proof .chip')?.textContent || '' })) })`);
    // A missing reason is its chip, said once; never the chip and then a sentence saying the same (audit #34).
    check('History opens on All: a timeline of work with decisions at their date, each marked “Decision” with its reason line, or its chip when the reason is missing',
      all.tab === 'All' && all.work > 0 && all.decisions.length > 0 && all.decisions.every(d => d.icon && d.why.length > 3) && !all.decisions.some(d => /Original reason unknown.*Original reason unknown/.test(d.why)), JSON.stringify(all));
    // An older decision's reason read "Adopted from the study STU-261121-R3SN" (final review, item 18).
    check('…a reason that names a study shows its question, linked, never its ID', await run(`!/STU-\\d/.test(document.getElementById('main').innerText)
      && [...document.querySelectorAll('#main [data-kind="decision"] .why a')].some(a => a.getAttribute('href') === '#/studies/which-service-should-send-the-order-emails'
        && a.textContent === 'Which service should send the order emails?')`), await run(`[...document.querySelectorAll('#main [data-kind="decision"] .why')].map(w => w.innerHTML).join(' | ')`));
    await go('#/activity');
    check('#/activity opens History at Work', await run('location.hash') === '#/history/work' && await tabCurrent() === 'Work'
      && await run(`document.querySelectorAll('#main .entry').length > 0 && !document.querySelector('#main [data-kind="decision"]')`) && await navCurrent() === 'History', await run('location.hash'));
    await go('#/decisions');
    check('#/decisions opens History at Decisions, the list of decisions', await run('location.hash') === '#/history/decisions' && await tabCurrent() === 'Decisions'
      && await run(`!!document.querySelector('#main .ld .list a')`) && await navCurrent() === 'History', await run('location.hash'));
    const coded = await run(`D.decisions.find(d => d.title === 'Keep the orders in one file').id`);
    await go(`#/decisions/${coded}`);
    // A decision opens as its own page, as every record does, with a crumb back to the list (consistency audit #58).
    check('a decision keeps its address and opens as its own page under History, with a crumb back to Decisions', await navCurrent() === 'History' && await run(`!document.querySelector('#main .ld') && document.querySelector('#main .crumb')?.getAttribute('href')`) === '#/history/decisions');
    check('…and its record text shows inline code as code, its title without backticks', await text('.detail code') === 'orders.db'
      && !(await text('#dt')).includes('`'), await text('.detail'));
    const entry = await run(`D.log.find(l => l.workflow)?.id`);
    await go(`#/activity/${entry}`);
    check('a piece of work keeps its address; its crumb says History', (await text('#main .crumb'))?.trim() === 'History' && await navCurrent() === 'History');
    check('…and it links to the workflow version it used', await run(`[...document.querySelectorAll('#main a')].some(a => a.getAttribute('href') === '#/workflows/add-a-cake/versions/1' && a.textContent.includes('Add a cake to the order page'))`),
      await text('#main article'));
    const marks = await run(`(() => {
      const passing = {exit:0, tests:1, runner:'pytest'}, failure = {exit:1, tests:1, runner:'pytest'};
      return [[passing], [passing, failure], [failure], [{exit:1, unrun:true}], [{exit:0, tests:0}]].map(runs => {
        const node = document.createElement('span'); node.innerHTML = proofMark(runs);
        return node.firstChild.className;
      });
    })()`);
    check('only passing tests get a green mark, not a mixed run, a missing tool or a bare command',
      marks.join() === 't-ok,t-bad,t-bad,t-warn,t-muted', JSON.stringify(marks));
    const observed = await run(`D.log.find(l => l.delivers.includes('ORD-1')).id`);
    await go(`#/activity/${observed}`);
    const exact = '#main .record-links [href="#/features/order-a-cake/req/ORD-1"]';
    check('the work links once to the exact requirement even if delivered and checked',
      await run(`document.querySelectorAll(${q(exact)}).length`) === 1);
    await press(exact);
    check('the requirement opens in the right feature', await run('location.hash') === '#/features/order-a-cake/req/ORD-1');
    await go('#/home');
    check('Home\'s latest work leads to History', await run(`document.querySelector('[aria-labelledby="h-latest"] .panel-h a')?.getAttribute('href')`) === '#/history');
    await go('#/search/order');
    const groups = await run(`[...document.querySelectorAll('#main section[aria-label]')].map(s => s.getAttribute('aria-label'))`);
    // Notes are named as their own labels say: the sample has one from the client and one nobody said ("Notes").
    check('search names its groups as the pages do: Notes, Work, Decisions', groups.includes('Notes') && groups.includes('Work') && groups.includes('Decisions') && !groups.includes('Client notes') && !groups.includes('Activity'), groups.join(', '));
  });
  // --- client notes inside Features ---
  await section('client notes inside Features', async () => {
    const note = await run(`D.sources.find(s => s.title === 'Lena’s email about birthday cakes').id`), kickoff = await run(`D.sources.find(s => s.title === 'Kick-off call with Lena').id`);
    await go('#/notes');
    check('#/notes opens Features', await run('location.hash') === '#/features' && await navCurrent() === 'Features');
    // The note says nobody in particular said it, so it's a new note, not "from the client" (sources[].label).
    check('Features shows a note nothing came from yet under "New notes", and not one that became requirements',
      await run(`(() => { const s = document.querySelector('[aria-labelledby="h-fromclient"]'); return !!s && s.querySelector('h2').firstChild.textContent.trim() === 'New notes'
        && !!s.querySelector('a[href="#/notes/${note}"]') && !s.querySelector('a[href="#/notes/${kickoff}"]'); })()`));
    // What the client said sits under the requirements now (a feature has four tabs at most); the old address lands there.
    await go('#/features/order-a-cake/client');
    check('a feature\'s requirements quote each note and say what each quote became', await tabCurrent() === 'Requirements'
      && (await text('#main .quote')).includes('People should pick a cake') && await run(`!!document.querySelector('#main a[href="#/features/order-a-cake/req/ORD-1"]') && !!document.querySelector('#main a[href="#/notes/${kickoff}"]')`));
    await press('.feature-purpose summary');
    const purposeInsets = await run(`(() => {
      const card = document.querySelector('.feature-purpose details');
      const item = card.querySelector('li');
      const panel = card.getBoundingClientRect(), last = item.getBoundingClientRect();
      return {open:card.open, right:panel.right - last.right, bottom:panel.bottom - last.bottom};
    })()`);
    check('the expanded purpose keeps its list inside the card with room at the right and bottom',
      purposeInsets.open && purposeInsets.right >= 12 && purposeInsets.bottom >= 12, JSON.stringify(purposeInsets));
    await go('#/features/all');
    check('status labels stay clear of the source column in All requirements', await run(`
      [...document.querySelectorAll('.allreqs tr')].filter(row => row.querySelector('.st')).every(row => {
        const label = row.querySelector('.st').getBoundingClientRect();
        return row.lastElementChild.getBoundingClientRect().left - label.right >= 4;
      })`));
    await go(`#/notes/${kickoff}`);
    check('a note keeps its address; its crumb says Features', (await text('#main .crumb'))?.trim() === 'Features' && await navCurrent() === 'Features'
      && await text('#main h1') === 'Kick-off call with Lena');
  });
  // --- a flow as a numbered list ---
  await section('a flow as a numbered list', async () => {
    const flow = await run(`D.flows.find(f => f.title === 'Lena changes a cake’s price').id`), fhash = `#/map/flows/${flow}`;
    await go(fhash);
    const list = await run(`(() => { const l = document.querySelector('#main .flowlist'); if (!l) return null;
      return { steps: l.querySelectorAll('.fl-step').length, cut: [...l.querySelectorAll('.fl-text')].filter(t => t.scrollHeight > t.clientHeight + 1).length,
        code: l.querySelector('[data-fstep="1"] .fl-text code')?.textContent, tech: l.querySelector('[data-fstep="2"] details')?.textContent || '',
        hands: l.querySelectorAll('.fl-hand').length, loop: l.querySelector('.fl-loophead')?.textContent || '',
        ret: !!l.querySelector('.fl-loophead svg') && l.querySelectorAll('li.inloop').length > 0, branch: [...l.querySelectorAll('.fl-branch:not(.loop) .fl-if')].map(b => b.textContent),
        toggle: !!document.querySelector('#main [data-flowview]'), svg: !!document.querySelector('#main .flowwrap'),
        rail: !!l.querySelector('.fl-gut, .fl-dot'), header: !!document.querySelector('#main .fl-lanes'),
        chips: [...l.querySelectorAll('.fl-step .fl-part')].map(c => c.textContent) }; })()`);
    check('a flow is a numbered list of whole steps, with no Map or Steps switch and no swimlane', list && list.steps === 4 && !list.cut && !list.toggle && !list.svg, JSON.stringify(list));
    check('…its inline code shows as code, and a file path aside as the step\'s technical detail', list?.code === 'Price' && list.tech.includes('Technical detail') && list.tech.includes('shop/orders.py'), JSON.stringify(list));
    // A hand-off line named the next part a third time and pasted the map's label after it, sometimes untrue for the
    // flow ("→ Email sender · emails each order through"; final review, item 8): the next step's chip names the part.
    check('…no line between steps repeats the next part: the next step\'s chip names it', list?.hands === 0, JSON.stringify(list));
    // A branch back to an earlier step is a stretch that repeats (owner review, 6 Dec): bracketed from where it starts,
    // its condition said there, not a box at its end.
    check('…a branch says its condition, and a loop is bracketed from where it starts, with its condition', list?.branch.some(b => b.startsWith('If the price is less than half the old one'))
      && /^Steps 1–\d repeat while the price is empty/.test(list.loop) && list.ret, JSON.stringify(list));
    // Six names turned on their side at 11 px were hard to read (final review, item 9), and then a rail of unnamed
    // dots beside the steps couldn't be read either (owner-project review, item 6): each step names its part in a chip.
    check('…each step naming its part in a chip, with no rail of dots and no sideways header', !list?.rail && !list.header
      && JSON.stringify(list.chips) === JSON.stringify(['Order pages', 'Order server', 'Order server', 'Email sender']), JSON.stringify(list));
    const head = await run(`(() => { const title = 'Lena changes a cake’s price', seen = [], w = document.createTreeWalker(document.getElementById('main'), NodeFilter.SHOW_TEXT);
      while (w.nextNode()) if (w.currentNode.nodeValue.trim() === title && w.currentNode.parentElement.getBoundingClientRect().width > 2) seen.push(w.currentNode.parentElement.tagName);
      return { seen, h2: document.querySelector('#main .flowhead h2')?.textContent, rows: [...document.querySelectorAll('#main .verrow')].map(r => r.textContent).join(' | '), summary: document.querySelector('#main .fl-summary')?.textContent }; })()`);
    check('…its name shown once as the heading and its summary separate from the version', head.seen.length === 1 && head.h2 === 'Lena changes a cake’s price'
      && head.summary === 'How a new price reaches the order page and the bakery.' && !head.rows.includes('How a new price'), JSON.stringify(head));
    await press('#main .fl-step[data-fstep="3"] .fl-say');
    check('clicking a step marks it and puts it in the address, with Show on map leading to its part', (await run('location.hash')) === `${fhash}/3`
      && await run(`document.querySelector('.fl-step[aria-current="step"]')?.dataset.fstep`) === '3'
      && await run(`document.querySelector('.fl-step[aria-current="step"] a.fl-show')?.getAttribute('href')`) === '#/map/part/ordering-online/order-server');
    await run(`document.querySelector('.fl-step[data-fstep="2"]').focus()`); await key('Enter', 'Enter', 13);
    check('Enter on a step selects it', (await run('location.hash')) === `${fhash}/2` && await run(`document.querySelector('.fl-step[aria-current="step"]')?.dataset.fstep`) === '2'
      && await run(`document.activeElement.dataset.fstep`) === '2', await run('location.hash'));
    await reload();
    check('a reload keeps the selected step', await run(`document.querySelector('.fl-step[aria-current="step"]')?.dataset.fstep`) === '2');
    await press('#main .fl-step[data-fstep="2"] a.fl-part');
    check('a step\'s part opens on the map, inside its area', (await run('location.hash')) === '#/map/part/ordering-online/order-server', await run('location.hash'));
    await go('#/workflows/the-bakery-packs-the-morning-orders');
    check('a documented procedure reads as the same list', await run(`document.querySelectorAll('#main .flowlist .fl-step').length`) === 3);
    await press('#main .fl-step[data-fstep="2"] .fl-say');
    check('…and selecting its step keeps it under Workflows', await run('location.hash') === '#/workflows/the-bakery-packs-the-morning-orders/2', await run('location.hash'));
    await phone(); await go(fhash);
    const small = await run(`(() => { const s = document.querySelector('.fl-step[data-fstep="1"]'), chip = s.querySelector('.fl-part').getBoundingClientRect(), say = s.querySelector('.fl-say').getClientRects()[0];
      return { rail: !!document.querySelector('.fl-gut, .fl-dot'), above: chip.bottom <= say.top + 1, over: document.documentElement.scrollWidth - 390 }; })()`);
    check('phone: no lane columns, each step\'s part above its words, nothing wider than the screen', !small.rail && small.above && small.over <= 1, JSON.stringify(small));
    await wide();
  });
  // --- studies ---
  await section('studies', async () => {
    // A study waiting for evidence offers no option to adopt (app_actions.mjs); one waiting on the owner's priority does.
    const depends = await run(`D.studies.find(s => s.question === 'How should Lena hear about orders on her day off?').slug`);
    await go(`#/studies/${depends}`);
    check('a study that depends on a priority says which answer points to each option, and keeps each option\'s Adopt',
      await run(`[...document.querySelectorAll('table.cmp tbody th')].map(th => th.textContent).includes('Choose this if')`)
      && (await text('table.cmp tbody')).includes('Lena wants to hear about every order at once.') && await run(`document.querySelectorAll('[data-study-pick]').length`) > 0);
    const orders = 'how-should-the-bakery-get-new-orders';
    await go(`#/studies/${orders}`);
    await press(`[data-study-step="${orders}:1"]`);
    await reload();
    // The demonstration's frame left about 250 px blank and squared off the panel's lower corners (final review, item 17).
    // The re-check still found about 170 px blank: the frame now takes the height the demonstration says it needs.
    for (let i = 0; i < 30 && !(await run(`document.querySelector('#study-try iframe').style.height`)); i++) await sleep(100);
    const frame = await run(`(() => { const f = document.querySelector('#study-try iframe'), s = f.closest('section').getBoundingClientRect(), r = f.getBoundingClientRect();
      return { height: r.height, radius: parseFloat(getComputedStyle(f).borderBottomLeftRadius), inside: r.bottom <= s.bottom, fitted: f.style.height }; })()`);
    check('a study\'s demonstration sits in a frame fitted to it that keeps the panel\'s rounded corners', !!frame.fitted && frame.height <= 260 && frame.radius >= 10 && frame.inside, JSON.stringify(frame));
    check('a study\'s chosen step is still chosen after a reload', await run(`document.querySelector('[data-study-step="${orders}:1"]')?.getAttribute('aria-current')`) === 'step');
    await go('#/studies/where-should-lena-see-new-orders');
    await press('.rec-act [data-study-adopt]'); await settle();
    check('adopting says Adopted', await toastSays('Adopted') === 'Adopted', await text('#toast'));
  });
  // --- Needs you ---
  await section('Needs you', async () => {
    await go('#/needs');
    // A question no requirement hangs on read "Pickup reminders · affects" (final review, item 13).
    const heads = await run(`[...document.querySelectorAll('#main .qhead')].map(h => h.textContent.trim())`);
    check('a question says what it affects only when it affects something', heads.length > 1 && heads.every(h => !/affects$/.test(h)), JSON.stringify(heads));
    const firstAck = await run(`document.querySelector('[data-ackyes]')?.dataset.ackyes`);
    check('what the agent recorded lists an approval that installed something first', await run(`D.acks.find(a => a.id === ${q(firstAck)})?.kind`) === 'workflow-approve',
      await run(`D.acks.map(a => a.kind).join()`));
    await phone();
    const recs = await run(`[...document.querySelectorAll('#main .opt .rec')].map(r => { const b = [...r.parentElement.querySelector('b').getClientRects()].at(-1), s = r.getClientRects();
      return s.length === 1 && Math.abs(s[0].top - b.top) < 4; })`);
    check('phone: "· recommended" stays beside its answer', recs.length > 0 && recs.every(Boolean), JSON.stringify(recs));
    const place = await run(`(() => {
      const group = document.getElementById('h-r-box');
      group.open = true;
      const a = group.querySelector('.rowlink');
      a.scrollIntoView({block:'center'});
      a.focus({preventScroll:true});
      return { y:scrollY, href:a.getAttribute('href') };
    })()`);
    await press(`#h-r-box a[href="${place.href}"]`);
    await settle();
    check('the selected review opens', await run('location.hash') === place.href);
    await run('history.back()');
    await settle();
    check('phone: Back restores the review’s scroll position and focus',
      place.y > 0 && await run(`location.hash === '#/needs' && Math.abs(scrollY - ${place.y}) < 4 && document.activeElement.getAttribute('href') === ${q(place.href)}`));
    await wide();
  });
  // --- workflows ---
  await section('workflows', async () => {
    // The last step's box touched the right edge of the frame (final review, item 16).
    await go('#/workflows/add-a-cake/flow');
    await run(`UI.flowView = 'map'; render(true)`); await sleep(300);
    const edge = await run(`(() => { const w = document.querySelector('.flowwrap[data-wf]').getBoundingClientRect(), boxes = [...document.querySelectorAll('.flowwrap[data-wf] .wstep rect')].map(r => r.getBoundingClientRect().right);
      return Math.round(w.right - Math.max(...boxes)); })()`);
    check('a workflow\'s map keeps its last step clear of the frame', edge >= 28, String(edge));
    await go('#/workflows/put-it-live');
    await press('[data-wf-decline="put-it-live"]'); await settle();
    check('a declined workflow says when, and how to get it back', /Declined \d{1,2} \w{3}\. Ask your agent if you want it after all\./.test(await text('#main .verrow')), await text('#main .verrow'));
    await go('#/workflows/weekly-order-summary');
    await press('[data-wf-retire="weekly-order-summary"]');
    await run(`(() => { const t = document.getElementById('wf-retire'); t.value = 'Lena reads the orders on the tablet now'; t.dispatchEvent(new Event('input', {bubbles: true})); })()`);
    await press('[data-wf-form="retire:weekly-order-summary"] button[type=submit]'); await settle();
    check('retiring says Retired, and the page says the agent no longer uses it', await toastSays('Retired') === 'Retired'
      && await text('#main .head .lede') === 'Your agent no longer uses this, even when you ask for it by name.', `${await text('#toast')} | ${await text('#main .head .lede')}`);
  });
  // --- what an acceptance trial found on Home, a plan and the Project guide ---
  await section('Home, a plan and the guide', async () => {
    // Gate B (M2): Home's "What changed" said "Built and checked" for a run LAE counts as a report, and "Confirmed"
    // for an "it works" the owner hadn't checked. Every word there must agree with the records' own proof.
    const words = await run(`(() => { const keep = UI.since; UI.since = '2000-01-01T00:00:00Z'; const items = sinceItems(); UI.since = keep;
      const bad = [];
      for (const x of items) {
        const l = D.log.find(e => x.href === '#/activity/' + e.id), r = allReqs().find(q => x.href.endsWith('/req/' + q.id));
        if (l && /and checked/.test(x.state) && !l.evidence.some(e => e.runner && e.tests > 0 && e.exit === 0)) bad.push(l.id + ': ' + x.state);
        if (l && l.status === 'no-code-change' && /^built/.test(x.state)) bad.push(l.id + ': ' + x.state);
        if (r && x.state === 'confirmed' && r.status === 'reported') bad.push(r.id + ': ' + x.state);
      }
      return { n: items.length, bad }; })()`);
    check('Home names what changed only as the records prove it: checked by a counted test, confirmed by the owner', words.n > 0 && !words.bad.length, JSON.stringify(words));
    // One reply that settled several things was quoted in full under each of them: three times on a desktop, about
    // 30 lines on a phone (Home shows the same card as Needs you).
    await go('#/needs');
    await run(`document.getElementById('h-r-box')?.setAttribute('open', '')`);  // the reviews wait, folded
    if (await run(`!!document.querySelector('[data-ackmore]')`)) await press('[data-ackmore]');
    const said = 'Yes to both: half-hour slots, and orders close at 6 pm.';
    const card = await run(`document.querySelector('[data-card="ack:"]')?.innerText || ''`);
    check('a reply is quoted once, with the things it settled under it', card.split(said).length - 1 === 1
      && card.includes('Pickup slots are half an hour') && card.includes('Orders close at 6 pm the day before'), card);
    // …and the final check found each row of such a group opening with the same words ("You confirmed what LAE learned: …").
    const leads = await run(`[...document.querySelectorAll('[data-card="ack:"] .ackgroup .ackrow')].map(r => r.innerText.split(': ')[0])`);
    check('…its rows don\'t each repeat the same opening words', leads.length < 2 || new Set(leads).size === leads.length, JSON.stringify(leads));
    // A plan's cost written as a list read as one line with its dashes.
    await go('#/plans/BU');
    const cost = await run(`(() => { const h = [...document.querySelectorAll('#main h3')].find(x => x.textContent === 'Cost'); const s = h?.parentElement;
      return s ? { items: [...s.querySelectorAll('li')].map(li => li.textContent), text: s.innerText } : null; })()`);
    check('a plan\'s cost written as a list shows as a list', JSON.stringify(cost?.items) === JSON.stringify(['Money: about €1 a month.', 'Time: an hour of agent work.'])
      && !cost.text.includes('- Money'), JSON.stringify(cost));
    await go('#/guide');
    const guide = await run(`(() => { const sec = t => [...document.querySelectorAll('#main h2, #main h3')].find(h => h.textContent === t)?.closest('section');
      return { main: document.getElementById('main').innerText, play: sec('How your agent works here')?.innerHTML || '', got: [...(sec('How it got here')?.querySelectorAll('li') || [])].map(li => li.innerText.split('\\n')[0]) }; })()`);
    check('the guide lists a house rule once', guide.main.split('Prices are stored in cents').length - 1 === 1, guide.main.split('\n').filter(l => l.includes('cents')).join(' | '));
    check('…shows the playbook\'s inline code as code', !guide.play.includes('\`') && guide.play.includes('<code>'), guide.play.slice(0, 400));
    check('…and puts the project\'s own history before LAE joined', guide.got.indexOf('Built the first version of the order site') > -1
      && guide.got.indexOf('Built the first version of the order site') < guide.got.indexOf('LAE joined the project'), JSON.stringify(guide.got));
  });
  // --- tab bars and contrast ---
  await section('tab bars and contrast', async () => {
    for (const page of ['#/features/order-a-cake', '#/map/flows', '#/history', '#/workflows/add-a-cake']) {
      await go(page);
      // The links' borders stand 1 px below the bar, which made it scroll up and down with a scrollbar beside the tabs.
    const scrolls = await run(`[...document.querySelectorAll('#main .tabs')].filter(t => t.scrollHeight > t.clientHeight && getComputedStyle(t).overflowY !== 'hidden').length`);
      check(`${page}: its tab bar doesn't scroll up and down`, scrolls === 0, String(scrolls));
    }
    await go('#/history/decisions');
    const contrast = await run(`(() => { const rgb = c => c.match(/[\\d.]+/g).slice(0, 3).map(Number), lum = c => { const [r, g, b] = rgb(c).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
      const row = document.querySelector('.ld .list a'), bg = getComputedStyle(row.closest('.panel')).backgroundColor;
      return [...row.querySelectorAll('.meta span')].map(s => { const a = lum(getComputedStyle(s).color), b = lum(bg); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }); })()`);
    check('light theme: a row\'s quieter text keeps a contrast of at least 4.5:1', contrast.length > 0 && contrast.every(c => c >= 4.5), JSON.stringify(contrast));
  });
  // A built feature's Activity once said "Nothing built yet"; a tab with nothing in it is left out instead, and a
  // feature left with What it does alone has no tab bar.
  await section('a feature shows only the tabs that have something in them', async () => {
    const slugs = await run('D.features.map(f => f.slug)');
    for (const slug of slugs) {
      await go(`#/features/${slug}`);
      const tabs = await run(`[...document.querySelectorAll('#main nav.tabs a')].map(a => a.getAttribute('href').split('/').pop())`);
      const empty = [];
      for (const t of tabs.slice(1)) { await go(`#/features/${slug}/${t}`); if (await run(`!!document.querySelector('#main :is(.panel.empty, p.empty, li.empty)')`)) empty.push(t); }
      check(`${slug}: no tab that only says there's nothing`, !empty.length && (!tabs.length || tabs[0] === 'reqs'), JSON.stringify({tabs, empty}));
    }
    await go('#/features/pickup-reminders/plan');
    // (A feature with Requirements alone has no tab bar: its questions sit in place there.)
    check('a link to a tab a feature doesn’t have opens Requirements', (await run(`document.querySelector('#main nav.tabs [aria-current=page]')?.getAttribute('href') ?? '#/features/pickup-reminders/reqs'`)) === '#/features/pickup-reminders/reqs'
      && !await run(`!!document.querySelector('#main nav.tabs a[href$="/plan"]')`) && await run(`!!document.querySelector('#main .qcard, #main .req, #main .panel.empty')`), await run('location.hash'));
  });

  // An agent's whole "Not checked" note printed in every list row (up to five lines); a row says it in one line now.
  await section('a list row says what wasn’t checked in one line; the whole note is on the entry', async () => {
    for (const page of ['#/history', '#/history/work']) {
      await go(page);
      const nc = await run(`[...document.querySelectorAll('#main .entry .nc')].map(x => [x.textContent, x.getClientRects().length, x.getBoundingClientRect().height])`);
      const long = nc.find(([t]) => t.startsWith('Not checked: the order page'));
      check(`${page}: the long note is its first clause, on one line`, !!long && long[0] === 'Not checked: the order page was not opened on a phone and nobody placed a real order…' && long[2] < 24, JSON.stringify(nc));
    }
    const id = await run(`D.log.find(l => (l.notChecked || '').includes('the order page was not opened')).id`);
    await go(`#/activity/${id}`);
    check('the entry’s page says the whole note', (await text('#main')).includes('Lena has not seen the new layout yet'));
  });

  await section('the guide lays out What it needs to run as labelled rows', async () => {
    await go('#/guide');
    const rows = await run(`[...document.querySelectorAll('#g-needs .lrow')].map(r => [r.querySelector('dt').textContent, r.querySelector('dd').textContent.slice(0, 30), !!r.querySelector('dd ul code')])`);
    check('a row per label, with the label beside what follows it', rows.map(r => r[0]).join() === 'Runtime,Settings,Outside services,Test settings,Where it runs'
      && rows[1][1].startsWith('In a .env file') && rows[1][2], JSON.stringify(rows));
    const [dt, dd] = await run(`[...[...document.querySelectorAll('#g-needs .lrow')][1].children].map(x => Math.round(x.getBoundingClientRect().left))`);
    check('the label sits in a column of its own', dd - dt >= 100, `${dt} ${dd}`);
  });
  // A designer's review of the owner's project (round 3): the guide a wall of detail, code names in owner sentences, a
  // search box that kept old words, table rows only clickable on their title, "Owner (owner)".
  await section('the guide leads each labelled row with one plain sentence; the rest is behind Details', async () => {
    await go('#/guide');
    const rows = await run(`[...document.querySelectorAll('#g-needs .lrow dd')].map(dd => [dd.querySelector(':scope > p')?.textContent, dd.querySelectorAll(':scope > p').length, dd.querySelector(':scope > details > summary')?.textContent || '', dd.querySelector(':scope > details')?.textContent || ''])`);
    check('Runtime says its sentence without the brackets; Details starts with them, not the sentence again', rows[0]?.[0] === 'Python 3.12, with the libraries in requirements.txt.' && rows[0][1] === 1 && rows[0][2] === 'Details' && rows[0][3].startsWith('DetailsFlask and SQLAlchemy.'), JSON.stringify(rows));
    check('Settings names its settings in its one line', rows[1]?.[0] === 'In a .env file on this computer and on the server, never in git: RESEND_API_KEY, SHOP_SECRET_KEY.', JSON.stringify(rows[1]));
  });

  await section('a flow step says its sentence without the code’s names; they are in Technical detail', async () => {
    const fhash = '#/map/flows/' + await run(`D.flows.find(f => /price/i.test(f.title)).id`);
    await go(fhash);
    const step = await run(`(() => { const s = document.querySelector('[data-fstep="2"]'); return [s.querySelector('.fl-say').innerHTML.replace(/&nbsp;/g, ' '), s.querySelector('details')?.textContent || '']; })()`);
    check('“Checks the price with parse_price” reads “Checks the price.”, parse_price under Technical detail', step[0] === 'Checks the price.' && step[1].includes('parse_price') && step[1].includes('shop/orders.py'), JSON.stringify(step));
  });

  await section('the sidebar search box shows the words only on the results', async () => {
    await go('#/home');
    await run(`(() => { const q = document.getElementById('gq'); q.value = 'order'; document.getElementById('gsearch').requestSubmit(); })()`);
    await sleep(300);
    const onResults = await run(`[location.hash, document.getElementById('gq').value]`);
    await go('#/plans');
    check('searched, then left: the box is empty again', onResults[0] === '#/search/order' && onResults[1] === 'order' && await run(`document.getElementById('gq').value`) === '', JSON.stringify(onResults));
  });

  await section('a requirement’s row in the table opens it wherever it is clicked', async () => {
    await go('#/features/all');
    const want = await run(`document.querySelector('table.reqs tbody tr').dataset.href`);
    await run(`document.querySelector('table.reqs tbody tr td:nth-child(4)').click()`); await sleep(300);
    check('a click on the status cell opens the requirement', !!want && await run('location.hash') === want, want);
  });

  await section('Settings and History say things once and plainly', async () => {
    await go('#/settings');
    const people = await text('#settings');
    check('Settings never says “(owner)” after a name', !people.includes('(owner)') && people.includes('Ask for a plan'), people.slice(0, 200));
    const id = await run(`D.log.find(l => (l.notChecked || '').includes('the order page was not opened')).id`);
    await go(`#/activity/${id}`);
    check('a piece of work’s page says “Not checked:” in bold, as “Reported:” is', await run(`[...document.querySelectorAll('#main .proofline strong')].some(s => s.textContent === 'Not checked:')`));
    await go('#/history/work');
    const icons = await run(`[...document.querySelectorAll('#main .entry .kind')].map(k => [k.textContent.trim(), k.querySelector('use')?.getAttribute('href') || ''])`);
    check('no kind of work has an icon (an icon for some kinds only meant nothing)', icons.length && icons.every(([, i]) => !i), JSON.stringify(icons.slice(0, 6)));
  });
  // The re-review (round 4): counts in some tabs and not others, "Add reasons (4)", three file totals, a kind's icon on
  // some rows only, two words for one state, an agent's tools in a work's own sentences, five filters stacked on a phone.
  await section('tabs carry no counts; a button says its number in words', async () => {
    const ns = [];
    for (const page of ['#/features', '#/features/order-a-cake', '#/map/flows', '#/history/decisions']) { await go(page); ns.push(...await run(`[...document.querySelectorAll('#main .tabs .n, #main .tabs .cnt')].map(n => location.hash + ' ' + n.textContent)`)); }
    const add = await run(`[...document.querySelectorAll('#main a[href="#/decisions/review"]')].map(a => a.textContent)`);
    check('no tab shows a count', !ns.length, JSON.stringify(ns));
    check('“Add reason”, not “Add reasons (1)”: two words, the count in its accessible name', add.some(t => /^Add reasons?$/.test(t)) && !add.some(t => /\(|\d/.test(t)), JSON.stringify(add));
  });

  await section('the guide and the Files tab count files by one rule', async () => {
    await go('#/guide');
    const said = await run('D.coverage.files'), files = await run(`Object.values(D.comps).reduce((n, c) => n + c.fileCount, 0) + D.coverage.unmappedN`);
    check('the guide’s file count is the Files tab’s files plus those on no part', said === files, `${said} vs ${files}`);
  });

  await section('History: kinds as words, before LAE part of the kind; a feature in its requirements’ words', async () => {
    await go('#/history');
    const kinds = await run(`[...document.querySelectorAll('#main .entry .kind')].map(k => [k.textContent.trim(), !!k.querySelector('svg')])`);
    check('no kind has an icon, and work from before LAE says so in its kind', kinds.length && kinds.every(([, svg]) => !svg) && kinds.some(([t]) => /· before LAE/.test(t)), JSON.stringify(kinds.slice(0, 5)));
    // The bar and its line are the Requirements tab's (the header keeps one meta line).
    await go('#/features/order-a-cake');
    const line = await run(`document.querySelector('#main .seg')?.nextElementSibling?.textContent || null`);
    check('the feature’s line counts its requirements by their own status words', !!line && !/working/.test(line) && /\d+ (?:confirmed|checked|reported working|built, not checked|being built|planned|not started)/.test(line), line);
  });

  await section('a piece of work says its sentences without the tools and code names; they are in an aside', async () => {
    const id = await run(`D.log.find(l => (l.summary || '').includes('save_order')).id`);
    await go(`#/activity/${id}`);
    const sum = await run(`[document.querySelector('#main article .sum').childNodes[0].textContent, document.querySelector('#main article .sum .incode')?.textContent || '']`);
    check('“LAE reports nothing, and the code keeps each order”, the names in “In the code”', /LAE reports nothing, and the code keeps each order\./.test(sum[0]) && sum[1].includes('lae check') && sum[1].includes('save_order'), JSON.stringify(sum));
    const [titleX] = await rect('#main h1');
    const [dateX] = await rect('#main article time');
    const [summaryX] = await rect('#main article .sum');
    check('the work title, date and summary follow one left edge', Math.abs(titleX - dateX) <= 1 && Math.abs(titleX - summaryX) <= 1);
  });

  await section('on a phone the filters sit behind one Filter button', async () => {
    await phone();
    await go('#/history');
    const shut = await run(`[getComputedStyle(document.querySelector('#main .collbtn')).display, getComputedStyle(document.querySelector('#main .collfilters')).display]`);
    await run(`document.querySelector('#main .collbtn').click()`); await sleep(200);
    const open = await run(`[getComputedStyle(document.querySelector('#main .collfilters')).display, document.querySelector('#main .collbtn').getAttribute('aria-expanded')]`);
    check('closed: the button shows and the filters don’t; open: they do', shut[0] !== 'none' && shut[1] === 'none' && open[0] !== 'none' && open[1] === 'true', JSON.stringify([shut, open]));
  });
  // Review 3 (round 5): commands with a "$" on every line, copied with them; 14 statuses offered for two; a site where
  // there's a bot; "Optional · Not now" beside "Not now"; Take back off its column.
  await wide();
  await section('exact commands copy as they run', async () => {
    await go('#/guide');
    const block = await run(`(() => { const pre = [...document.querySelectorAll('#g-run pre.cmds')].find(p => p.textContent.includes('docker run')); if (!pre) return null;
      return { shown: pre.checkVisibility({contentVisibilityAuto:true}) && !pre.closest('details'), cmd: pre.querySelectorAll('.cmd').length, cont: pre.querySelectorAll('.cont').length, text: pre.innerText, copy: !!pre.parentElement.querySelector('[data-copy-cmds]') }; })()`);
    check('commands start visible with a Copy button and the original command and continuation lines', block && block.shown && block.cmd === 2 && block.cont === 2 && !block.text.includes('$') && block.text.startsWith('docker run --detach') && block.copy, JSON.stringify(block));
  });

  await section('filters offer what the records have', async () => {
    await go('#/features/all');
    const opts = await run(`(COLL.reqs.filters.find(f => f[0] === 'status') || [, , ['all']])[2].map(o => o[0])`);
    const seen = await run(`[...new Set(allReqs().map(delivery))].length`);
    check('the status filter lists only the statuses that occur (none when only one does)', seen > 1 ? opts.length === seen + 1 : opts.length === 1, JSON.stringify([opts, seen]));
    check('no filter is called “Any agreement”', !await run(`document.getElementById('main').innerText.includes('Any agreement')`));
  });

  await section('plain, neutral words', async () => {
    await go('#/problem');
    const problem = await text('#problem-form');
    await go('#/needs');
    const needs = await text('#main');
    check('no “site” for what may be a bot', !/live site|the site/.test(problem), problem);
    check('“Not now” stands alone, never “Optional · Not now”', !needs.includes('Optional'), needs.slice(0, 200));
    await go('#/guide');
    const conv = await run(`[...document.querySelectorAll('#main .proofline')].map(p => p.textContent.trim()).find(t => t.startsWith('Conversations'))`);
    check('“Conversations” is said once in its row', !!conv && !/·.*conversation/i.test(conv), conv);
  });

  await section('incident controls align on narrow screens', async () => {
    await phone();
    await go('#/history/incidents');
    const [, titleY, , titleHeight] = await rect('#main h1');
    const [, reportY, , reportHeight] = await rect('#main a[href="#/problem/incidents"]');
    check('History and Report problem share a row on a phone', Math.abs(titleY + titleHeight / 2 - reportY - reportHeight / 2) <= 1);

    await send('Emulation.setDeviceMetricsOverride', { width: 844, height: 390, deviceScaleFactor: 1, mobile: false });
    await go('#/problem/incidents');
    const [labelX, labelY, , labelHeight] = await rect('#pr-where');
    const [choicesX, choicesY] = await rect('#problem-form [role="radiogroup"]');
    const [inputX] = await rect('#pr-text');
    check('the location label and controls share the description field’s left edge in landscape',
      Math.abs(labelX - inputX) <= 1 && Math.abs(choicesX - inputX) <= 1 && labelY + labelHeight <= choicesY);
  });

  await section('Take back lines up with the text above it', async () => {
    const id = await run(`allReqs().find(r => showsConfirmation(r, delivery(r)))?.id`);
    await go(`#/features/${await run(`featOfId('${id}').slug`)}/req/${id}`);
    const x = await run(`(() => { const b = document.querySelector('[data-takeback]'), dd = b.closest('dd'), r = document.createRange(); r.selectNodeContents(b); const t = [...r.getClientRects()].find(q => q.width > 20);
      return [Math.round(t.left), Math.round(dd.getBoundingClientRect().left)]; })()`);
    check('its words start on the text column', Math.abs(x[0] - x[1]) <= 1, JSON.stringify(x));
  });
  // Review 4 (round 6): Details repeating the line above, cards of two widths, a bare /command, Places "None yet"
  // beside a guide that says where it runs, a Not now missing on one item, a faint selected item in light.
  await wide();
  await section('the guide: one reading column beside its section list, running it first', async () => {
    await go('#/guide');
    // One column of one width (about 720 px), and a section list that names every section in the column's order.
    const g = await run(`(() => { const w = [...document.querySelectorAll('#main .gread > .gsect')].map(c => Math.round(c.getBoundingClientRect().width)),
      nav = [...document.querySelectorAll('#main .gnav [data-guide-sec]')].map(b => b.dataset.guideSec), secs = [...document.querySelectorAll('#main .gread > .gsect')].map(s => s.id.slice(3));
      return { w, same: JSON.stringify(nav) === JSON.stringify(secs), first: secs[0], sticky: getComputedStyle(document.querySelector('#main .gnav')).position }; })()`);
    check('every section of the guide has one width, about 720 px', g.w.length > 4 && new Set(g.w).size === 1 && g.w[0] <= 720, JSON.stringify(g));
    check('…its section list names them in order, stays in view, and running it comes first', g.same && g.sticky === 'sticky' && g.first === 'g-run', JSON.stringify(g));
    check('a /command in plain words shows as code', await run(`[...document.querySelectorAll('#main .words code')].some(c => c.textContent === '/order')`));
    // An owner's review: scrolling the guide didn't show which section was being read.
    const spy = await run(`(async () => { const cur = () => document.querySelector('#main .gnav [aria-current=true]')?.dataset.guideSec, wait = () => new Promise(r => setTimeout(r, 150));
      const secs = [...document.querySelectorAll('#main .gread > .gsect')], out = { top: cur() };
      secs[2].scrollIntoView({ block: 'start' }); await wait(); out.third = cur(); out.thirdId = secs[2].id.slice(3);
      scrollTo(0, document.documentElement.scrollHeight); await wait(); out.end = cur(); out.lastId = secs.at(-1).id.slice(3);
      document.querySelector('#main .gnav [data-guide-sec="' + secs.at(-2).id.slice(3) + '"]').click(); await wait(); out.picked = cur(); out.pickedId = secs.at(-2).id.slice(3);
      scrollTo(0, 0); await wait(); return out; })()`);
    check('…and marks the section being read as the page scrolls, the last at the end, a picked one at once', spy.top === 'g-run' && spy.third === spy.thirdId && spy.end === spy.lastId && spy.picked === spy.pickedId, JSON.stringify(spy));
  });

  await section('Needs you, Settings and the sidebar', async () => {
    await go('#/needs');
    const rows = await run(`[...document.querySelectorAll('#main [data-need]')].filter(r => ['flow','flows','proc','procs','read','playbook','learned','reasons','try','trygroup'].includes(r.dataset.need)).map(r => [r.dataset.need, !!r.querySelector('[data-defer]')])`);
    check('every item that can wait offers Not now', rows.length && rows.every(([, d]) => d), JSON.stringify(rows));
    await go('#/settings');
    const places = await run(`D.settings.places?.length ? 'has places' : D.guide.live ? !!document.querySelector('#settings a[href="#/guide/g-live"]') : 'no guide'`);
    check('with no place recorded, Places points to the guide’s Going live', places !== false, String(places));
    await theme('light');
    const nav = await run(`(() => { const rgb = c => c.match(/[\\d.]+/g).slice(0, 3).map(Number), lum = c => { const [r, g, b] = rgb(c).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
      const on = getComputedStyle(document.querySelector('.nav[aria-current=page]')).backgroundColor, side = getComputedStyle(document.getElementById('side')).backgroundColor, a = lum(on), b = lum(side);
      return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2); })()`);
    await theme('dark');
    check('light theme: the selected sidebar item stands out from the sidebar (1.15:1 or more)', nav >= 1.15, String(nav));
    await theme('light');
  });

  // Review 4's records: a decision's technical detail apart, its reason's source said once, the guide's counts
  // saying what they count, and a requirement linked to the part that implements it.
  // The usability review (4 Dec): answers the server takes, every answer reversible, keys only in the review,
  // "Add reason" on a decision opening that decision, and no claim that anything was sent. Saving is stubbed: the
  // page's request is read, nothing is written.
  await section('answers: the server’s words, undo, keys in the review, the right decision, honest waiting', async () => {
    await run(`(() => { window.__sent = []; const f = window.fetch; window.__fetch = f; window.fetch = (u, o) => {
      if (u === '/api/act') { window.__sent.push(JSON.parse(o.body)); return Promise.resolve(new Response(JSON.stringify({message:'Saved · waiting for agent'}), {status:200})); }
      if (u === '/api/state' && window.__failRefresh) { window.__failRefresh = false; return Promise.reject(new Error('Refresh connection lost')); }
      return f(u, o);
    };
      window.__learn = (a, b) => { D.adoption = D.adoption || { learned: [] }; D.adoption.learned = D.adoption.learned.filter(l => !l.id.startsWith('LRN-T')); D.adoption.learned.push({ id: 'LRN-T1', state: a, kind: 'Other', origin: 'Read in the code', text: 'Orders close at 6 pm', detail: 'shop/orders.py' }, { id: 'LRN-T2', state: b, kind: 'Other', origin: 'Read in the code', text: 'Cakes are kept for a day', detail: 'x' }); render(true); }; })()`);
    await go('#/guide/learned'); await run(`__learn('open', 'right')`);
    await press('[data-learn-wrong="LRN-T1"]');
    const form = await run(`!!document.querySelector('form[data-learn-note="LRN-T1"] input')`);
    await run(`window.__failRefresh = true; document.querySelector('form[data-learn-note="LRN-T1"] input').value = 'It closes at 5'; document.querySelector('form[data-learn-note="LRN-T1"] [type=submit]').click()`);
    await settle();
    const sent = await run(`window.__sent.at(-1)`);
    check('“Not quite” asks what’s wrong and sends the server’s word, corrected, with the note', form && sent?.to === 'corrected' && sent.note === 'It closes at 5', JSON.stringify(sent));
    check('a saved correction is still reported as saved if the refresh fails', (await text('#toast')).startsWith('Saved. The page couldn’t refresh.'));
    await press('#toast .toast-undo');
    await settle();
    const undo = await run('window.__sent.at(-1)');
    check('pressing Undo reopens the same answer', undo?.action === 'learn' && undo?.id === 'LRN-T1' && undo?.to === 'open', JSON.stringify(undo));
    await run(`__learn('corrected', 'right')`);
    check('…a corrected one reads “Not quite · waiting for agent”', await run(`[...document.querySelectorAll('#main .chip')].some(c => c.textContent === 'Not quite · waiting for agent')`));
    await press('[data-learn="LRN-T2"][data-to="open"]'); await sleep(300);
    check('a checked answer can be changed: Change sends it back to the review', (await run(`window.__sent.at(-1)`))?.to === 'open');
    await run(`__learn('corrected', 'open'); document.activeElement?.blur(); window.__sent.length = 0`);
    for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: 'r', code: 'KeyR', text: type === 'keyDown' ? 'r' : undefined });
    await sleep(200);
    check('a single key answers only while the review has the focus', await run(`window.__sent.length`) === 0);
    await run(`D.adoption.learned = D.adoption.learned.filter(l => !l.id.startsWith('LRN-T')); window.fetch = window.__fetch`);
    const dec = await run(`D.decisions.filter(d => d.reason === 'unknown').at(-1)?.id || null`);
    if (dec) { await go(`#/decisions/${dec}`);
      const href = await run(`[...document.querySelectorAll('#main a')].find(a => a.textContent.trim() === 'Add reason')?.getAttribute('href')`);
      await go(href || '#/decisions/review');
      check('“Add reason” on a decision opens the review at that decision', href === `#/decisions/review/${dec}` && await run(`document.querySelector('#main [data-review] a[href="#/decisions/${dec}"]') !== null`), href); }
    check('what waits for the agent says it isn’t sent yet', await run(`(() => { const b = document.getElementById('bridge'); return b.hidden || /Not sent yet/.test(b.textContent) && !/Sent with/.test(b.textContent); })()`));
  });

  await section('decisions, the guide’s counts and a requirement’s parts', async () => {
    const id = await run(`D.decisions.find(d => d.title === 'Keep the orders in a hosted database').id`);
    await go(`#/decisions/${id}`);
    const dec = await run(`(() => { const a = document.querySelector('#main article'), t = a.textContent, why = [...a.querySelectorAll('section')].find(s => s.querySelector('h3')?.textContent === 'Why');
      const tech = [...a.querySelectorAll('details')].find(d => d.querySelector('summary')?.textContent === 'Technical detail');
      return { from: t.split('From your docs (docs/history.md)').length - 1, reason: why?.querySelector('p')?.textContent, options: [...a.querySelectorAll('h3')].some(h => h.textContent === 'Other options considered'),
        tech: tech ? [tech.textContent, !!tech.querySelector('li code')] : null }; })()`);
    check('a decision says where its reason came from once, not inside the reason', dec.from === 1 && dec.reason === 'The shop outgrew a file on one computer.', JSON.stringify(dec));
    check('…keeps its libraries behind Technical detail', dec.tech && dec.tech[0].includes('Cakebase 4') && dec.tech[1], JSON.stringify(dec.tech));
    check('…and has no “Other options considered” when none were', !dec.options);
    await go('#/history');
    const row = await run(`document.querySelector('#main #${id} .why')?.textContent || ''`);
    check('History’s reason line names the source once, beside the reason', row.split(/from your docs \(docs\/history\.md\)/i).length === 2 && row.includes('The shop outgrew'), row);
    // Decisions found in the code at adoption with no reason are one entry, whatever their times: the record says
    // how each was made (by: found), so a sample built across a minute (or ten) groups the same. Here every
    // decision is made to share one minute, and three found ones lose their reason.
    const grouped = await run(`(() => { const keep = JSON.parse(JSON.stringify(D.decisions)), found = D.decisions.filter(d => d.by === 'found' && d.status !== 'proposed' && d.id !== '${id}').slice(0, 3);
      D.decisions.forEach(d => { if (d.at) d.when = D.decisions.find(x => x.at).at; }); found.forEach(d => { d.reason = 'unknown'; });
      render(true); const g = document.querySelector('#main [data-kind=decisions]'), own = document.getElementById('${id}');
      const summary = g?.querySelector('summary'), firstLine = el => {
        const range = document.createRange(); range.selectNodeContents(el); return range.getClientRects()[0];
      };
      const aligned = (title, time, otherTime) => {
        const t = firstLine(title), tm = firstLine(time), other = firstLine(otherTime);
        return Math.abs(tm.right - other.right) <= 2 && Math.abs(tm.top + tm.height / 2 - t.top - t.height / 2) <= 2;
      };
      const title = summary?.querySelector('.t') || summary, time = g?.querySelector('time'), otherTime = own?.querySelector('time');
      const arrow = summary && getComputedStyle(summary, '::after');
      const out = { found: found.length, inGroup: g ? [...g.querySelectorAll('.dgroup li')].map(li => li.id) : [], own: !!own?.querySelector('.why'), open: summary?.parentElement.open,
        aligned: !!(title && time && otherTime && aligned(title, time, otherTime) && arrow.position === 'absolute' && arrow.right === getComputedStyle(own, '::after').right) };
      location.hash = '#/history/' + found[1]?.id; return new Promise(r => setTimeout(() => { const li = document.getElementById(found[1]?.id), d = li?.closest('details');
        out.opened = !!d?.open && li.getBoundingClientRect().top >= 0 && li.getBoundingClientRect().bottom <= innerHeight; D.decisions.splice(0, D.decisions.length, ...keep); render(true); r(out); }, 400)); })()`);
    check('…decisions found at adoption without a reason are one entry, whatever their times; one with a reason keeps its row', grouped.found === 3 && grouped.inGroup.length === 3 && grouped.own && !grouped.open, JSON.stringify(grouped));
    check('…the group’s timestamp and trailing chevron align with the decision rows', grouped.aligned, JSON.stringify(grouped));
    check('…and #/history/<id> opens the entry at that decision', grouped.opened, JSON.stringify(grouped));
    // Pages count entries, a group of decisions as one: Show more always adds entries, and "n of m" counts entries.
    const pages = await run(`(() => { const keep = JSON.parse(JSON.stringify(D.decisions)), lim = UI.histLimit;
      D.decisions.filter(d => d.by === 'found' && d.status !== 'proposed' && d.id !== '${id}').slice(0, 3).forEach(d => { d.reason = 'unknown'; d.when = D.decisions.find(x => x.at).at; });
      location.hash = '#/history'; UI.histLimit = 2; render(true);
      const n = () => document.querySelectorAll('#main .entry').length, said = () => document.querySelector('#main [data-more="hist"]')?.nextElementSibling?.textContent || '';
      const out = { before: n(), said: said(), group: !!document.querySelector('#main [data-kind=decisions]') };
      document.querySelector('#main [data-more="hist"]').click(); out.after = n(); UI.histLimit = 999; render(true); out.all = n(); out.group = !!document.querySelector('#main [data-kind=decisions]');
      D.decisions.splice(0, D.decisions.length, ...keep); UI.histLimit = lim; render(true); return out; })()`);
    check('History’s Show more adds entries, and its count counts entries (a group of decisions is one)', pages.group && pages.before === 2 && pages.after > 2 && pages.said === `2 of ${pages.all}`, JSON.stringify(pages));
    await phone(); await go('#/guide');
    const gsel = await run(`(() => { const b = document.querySelector('#main .gsel-btn'), pop = document.getElementById('gsecpop'), r = b?.getBoundingClientRect();
      return { cur: b?.querySelector('.gsel-cur')?.textContent, items: pop ? pop.querySelectorAll('[data-guide-sec]').length : 0, sections: D.guide ? null : null, inView: !!r && r.left >= 0 && r.right <= innerWidth,
        strip: !!document.querySelector('#main .gnav') }; })()`);
    const secCount = await run(`document.querySelectorAll('#main .gread > .gsect').length`);
    check('phone: the guide names its section on one Sections button, whose list holds every section', gsel.cur === 'How to run it' && gsel.items > 3 && gsel.inView && !gsel.strip && secCount === 1, JSON.stringify(gsel));
    await press('#main .gsel-btn'); await press('#gsecpop [data-guide-sec="g-health"]');
    // Windows CI once needed longer than a fixed 300 ms to re-render: wait for the page, up to 3 s.
    for (let i = 0; i < 30 && await run(`document.querySelector('#main .gsel-cur')?.textContent`) !== 'Risks'; i++) await sleep(100);
    check('…choosing one shows it, names it on the button and puts it in the address', await run(`document.querySelector('#main .gsel-cur')?.textContent`) === 'Risks' && await run(`!!document.querySelector('#main #gs-g-health')`) && await run('location.hash') === '#/guide/g-health');
    await wide();
    await go('#/guide');
    const cov = await run(`(() => { const r = l => [...document.querySelectorAll('#main li')].find(li => li.querySelector('strong')?.textContent === l)?.textContent.replace(/\\s+/g, ' ').trim();
      return [r('Unsaved work'), r('Code'), D.coverage.unsavedRecords, D.coverage.filesOffMap]; })()`);
    check('Unsaved work counts the code, and LAE’s unsaved records apart', cov[0]?.includes('in the code') && (!cov[2] || cov[0].includes(`${cov[2]} LAE record`)), JSON.stringify(cov));
    check('Code says how many files belong to no part by design', cov[3] > 0 && cov[1]?.includes(`${cov[3]} more files`), JSON.stringify(cov));
    const req = await run(`(() => { const r = D.features.flatMap(f => f.reqs.map(r => ({...r, slug: f.slug}))).find(r => r.inParts.length); return r && [r.id, r.slug, partHref(r.inParts[0])]; })()`);
    await go(`#/features/${req[1]}`);
    const linked = await run(`[...document.querySelectorAll('#rb-${req[0]} .trail a')].filter(a => a.textContent.startsWith('Part:')).map(a => a.getAttribute('href'))`);
    check('a requirement’s Linked row leads with the part that implements it', linked[0] === req[2], JSON.stringify([req, linked]));
  });
  // Phase 2 of the owner's review: a feature in four tabs at most, the guide compact, History with what you did,
  // reasons and house rules one at a time, Needs you's question groups as cards, Search as one list.
  await wide();
  await section('a feature: four tabs at most, one meta line, its questions in place', async () => {
    await go('#/features/order-a-cake');
    const f = await run(`(() => { const tabs = [...document.querySelectorAll('#main nav.tabs a')].map(a => a.textContent.trim()), main = document.getElementById('main');
      const q = main.querySelector('.qcard'), list = main.querySelector('.req');
      return { tabs, headBar: !!main.querySelector('.head .seg, .head + div > .seg'), qFirst: !!q && !!list && !!(q.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING),
        qNamesFeature: q?.querySelector('.qhead')?.textContent.includes('Order a cake') }; })()`);
    check('at most four tabs: Requirements, Plan, History, Research', f.tabs.length <= 4 && f.tabs.every(t => ['Requirements', 'Plan', 'History', 'Research'].includes(t)), JSON.stringify(f.tabs));
    check('…the header keeps one meta line (the bar is the Requirements tab’s)', !f.headBar);
    check('…the question waiting for an answer comes first, without naming the feature again', f.qFirst && !f.qNamesFeature, JSON.stringify(f));
    await go('#/features/order-a-cake/activity');
    const h = await run(`[document.querySelector('#main nav.tabs [aria-current=page]')?.textContent.trim(), [...document.querySelectorAll('#main .entry .kind')].map(k => k.textContent), document.querySelectorAll('#main .entry [href*="/versions/"]').length]`);
    check('…the old Activity address opens History: work, decisions and versions in one dated list, none naming the feature', h[0] === 'History' && h[1].length > 2 && !h[1].some(k => k.includes('Order a cake')) && h[2] > 0, JSON.stringify(h));
  });
  await section('the guide: compact cards, What LAE learned one at a time', async () => {
    await go('#/guide');
    const g = await run(`(() => { const m = document.getElementById('main'), learned = m.querySelector('#learned');
      return { buttons: m.querySelectorAll('[data-learn]').length, check: learned?.querySelector('a[href="#/guide/learned"]')?.textContent.trim() || null,
        techs: [...m.querySelectorAll('#g-health summary')].filter(s => s.textContent.trim() === 'Technical detail').length,
        none: !D.adoption?.learned?.length, export: m.querySelector('[data-export-guide]')?.getAttribute('aria-label') === 'Export guide', origin: [...m.querySelectorAll('.steps .small.soft')].some(x => /From project history/.test(x.textContent)) }; })()`);
    check('What LAE learned is a short card with Check them, never a column of Right / Not quite', g.buttons === 0 && (g.none || /Check them|See all/.test(g.check || '')), JSON.stringify(g));
    check('…Risks open row by row, no "Technical detail" disclosures; Export is its icon, named; How it got here says no origin on every row', g.techs === 0 && g.export && !g.origin, JSON.stringify(g));
    await go('#/guide/learned');
    check('#/guide/learned asks one thing at a time', await run(`!!document.querySelector('#main [data-review="learned"] .review-n') || !!document.querySelector('#main .panel.empty')`));
  });
  await section('History: what you did, who decided; reasons and house rules one at a time', async () => {
    await go('#/history');
    const h = await run(`[document.querySelectorAll('#main [data-kind="event"]').length, [...document.querySelectorAll('#main [data-kind="decision"] .kind')].map(k => k.textContent)]`);
    check('History lists your agreements and approvals beside the work', h[0] > 0, JSON.stringify(h));
    check('…and says who made each decision', h[1].length > 0 && h[1].every(k => /decided|recommends|Found in the code/i.test(k)), JSON.stringify(h[1]));
    const unknown = await run(`D.decisions.find(d => d.reason === 'unknown')?.id`);
    await go(`#/decisions/${unknown}`);
    check('a decision without its reason says so once, in its chip', (await text('#main article')).split('Original reason unknown').length === 2, await text('#main article'));
    await go('#/decisions/review');
    check('Add reasons asks about one decision at a time', await run(`document.querySelectorAll('#main [data-reason]').length === 1 && !!document.querySelector('#main [data-review="reasons"]')`));
  });
  await section('Needs you, Search, Update for', async () => {
    await go('#/needs');
    check('every group of questions is a card with its heading inside', await run(`[...document.querySelectorAll('#main h2')].filter(h => /^Questions for|^Answered/.test(h.textContent)).every(h => h.closest('.panel'))`));
    await go('#/search/order');
    check('Search is one list, its groups labelled in it', await run(`document.querySelectorAll('#main .panel').length === 1 && document.querySelectorAll('#main .panel section[aria-label]').length > 3`));
    await go('#/report');
    check('Update for … starts its first section at the card’s padding', await run(`(() => { const p = document.querySelector('#main .report'), h = p?.querySelector('h3'); return !!h && h.getBoundingClientRect().top - p.getBoundingClientRect().top <= 26; })()`));
  });
  // An owner selected text on a study and took the grey selection, the same as the design's soft fills, for boxes drawn
  // behind every line: selected text has the focus tone, never a fill the page uses for anything else.
  await section('selected text looks selected', async () => {
    await go('#/studies/how-should-the-bakery-get-new-orders');
    for (const t of ['dark', 'light']) {
      await theme(t);
      const c = await run(`(() => { const p = document.querySelector('#main p'), probe = document.createElement('span'); probe.style.cssText = 'background:var(--accent-soft)'; document.body.append(probe);
        const r = [getComputedStyle(p, '::selection').backgroundColor, getComputedStyle(probe).backgroundColor, getComputedStyle(document.querySelector('#main .panel')).backgroundColor]; probe.remove(); return r; })()`);
      check(`${t}: the selection's tint is its own, not the soft fill or the card`, !!c[0] && c[0] !== c[1] && c[0] !== c[2] && c[0] !== 'rgba(0, 0, 0, 0)', JSON.stringify(c));
    }
    await theme('light');
  });
  // The focused review the long lists of one question will use (What LAE learned, Add reasons, house rules): one item
  // at a time with how far along, the arrows to move, an answer's key to answer the item shown.
  await section('a focused review: one item at a time, its keys and the arrows', async () => {
    await go('#/home');
    const show = `document.getElementById('main').innerHTML = focusReview({ key: 'test', label: 'Check these', items: window.__items,
      body: x => '<p class="rv-t">' + x.t + '</p>', answers: [{ key: 'r', label: 'Right', attrs: x => 'data-test-answer="' + x.id + '"' }] })`;
    const first = await run(`(() => { window.__items = [{id: 'a', t: 'First'}, {id: 'b', t: 'Second'}, {id: 'c', t: 'Third'}]; window.__answered = []; UI.review.test = 0;
      document.addEventListener('click', e => { const b = e.target.closest('[data-test-answer]'); if (b) window.__answered.push(b.dataset.testAnswer); });
      ${show}; document.querySelector('[data-review] button').focus(); return [document.querySelector('.review-n').textContent, document.querySelector('.rv-t').textContent]; })()`);
    check('it shows the first item and how far along', JSON.stringify(first) === '["1 of 3","First"]', JSON.stringify(first));
    await key('ArrowRight', 'ArrowRight', 39);
    const moved = await run(`(() => { const n = UI.review.test; ${show}; return [n, document.querySelector('.rv-t').textContent, document.querySelector('[data-review-go="-1"]').disabled]; })()`);
    check('→ moves to the next item', JSON.stringify(moved) === '[1,"Second",false]', JSON.stringify(moved));
    await run(`document.querySelector('[data-review] button').focus()`);
    await key('r', 'KeyR', 82);
    check('an answer’s key answers the item shown', JSON.stringify(await run('window.__answered')) === '["b"]', JSON.stringify(await run('window.__answered')));
    const none = await run(`focusReview({ key: 'none', label: 'x', items: [], body: () => '', answers: [] })`);
    check('with nothing left, it says so as an empty state', none.includes('class="panel empty"') && none.includes('Nothing left to check.'), none);
    await go('#/home');
  });
  await section('settings fit their own panel at both sides of each sidebar breakpoint', async () => {
    await go('#/settings');
    for (const width of [320,599,760,761,768,800,900,1024,1280]) {
      await send('Emulation.setDeviceMetricsOverride',{width,height:945,deviceScaleFactor:1,mobile:false});
      const cropped = await run(`[...document.querySelectorAll('#settings .segc label')].filter(e => {
        const rect=e.getBoundingClientRect(), group=e.parentElement.getBoundingClientRect();
        const words=document.createTreeWalker(e,NodeFilter.SHOW_TEXT), range=document.createRange();
        if (rect.left<group.left-1 || rect.right>group.right+1) return true;
        let n; while ((n=words.nextNode())) { if (!n.textContent.trim()) continue; range.selectNodeContents(n);
          if ([...range.getClientRects()].some(t=>t.left<rect.left-1 || t.right>rect.right+1)) return true;
        }
        return false;
      }).map(e=>e.textContent)`);
      check('all choices and their actual words fit on '+width+'px',cropped.length===0,JSON.stringify(cropped));
    }
  });
  await section('phone search stays editable and follows Back', async () => {
    await phone(); await go('#/search/bread');
    check('search results include a visible query field', (await rect('#results-q'))?.[2] > 44);
    await run("const qField=document.querySelector('#results-q');qField.focus();qField.select()");
    await send('Input.insertText',{text:'order'});
    check('the input contains the replacement words', await run("document.querySelector('#results-q').value === 'order'"), await run("document.querySelector('#results-q').value"));
    await press('#search-refine [type=submit]');
    check('refining the query opens the matching results', await run("location.hash === '#/search/order' && document.querySelector('#results-q').value === 'order'"));
    await run('history.back()'); await sleep(350);
    check('Back restores the previous URL and search terms, not an unsaved draft', await run("location.hash === '#/search/bread' && document.querySelector('#results-q').value === 'bread'"));
    await wide();
  });
  check('no script errors', !errors.length, errors.join(' | '));
  ws.close();
} catch (e) {
  fail++; console.log(`FAIL ${e.stack || e}`);
}
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
