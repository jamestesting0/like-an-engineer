// How it works, levels and files, in real Chrome on the sample project (web-app.md, How it works): the whole system
// shows its areas and Fit shows every box at 85 % or more with no text under 11 px; no box text or label is cut;
// parts outside a level are chips; drilling root → area → part's files works by double-click, the Open button and
// Enter, with the breadcrumb and Back restoring the level, the selection and the camera; the Files tab filters; and at
// phone width the level is a list with Show diagram. With a second link, the same floors on a large map
// (tests/synthetic_map.py): its shared and support rows, focus mode and the chips. With a third, a fresh project's
// first map on a phone (tests/phone_map.py): the diagram's first view and Fit show whole boxes at its sides and top,
// and the chips of parts outside a level cover no box. Chrome and its profile are removed however the script ends.
// Usage: node app_map.mjs <login-url | -> [large-map-login-url [phone-map-login-url]] ("-": skip the sample, so CI runs
// the large map and the phone project as a job of their own)
import { launchChrome } from './chrome.mjs';

const [login, large, phone] = process.argv.slice(2);
process.on('uncaughtException', e => { console.log('FAIL the script stopped: ' + (e.stack || e)); process.exit(1); });
process.on('unhandledRejection', e => { console.log('FAIL the script stopped: ' + (e?.stack || e)); process.exit(1); });

const sleep = ms => new Promise(r => setTimeout(r, ms));
const target = await launchChrome(9100 + Math.floor(Math.random() * 150), ['--window-size=1440,900']);
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let seq = 0; const pending = new Map(); const errors = [], reads = [];
const stateRequests = new Set();
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.method === 'Network.requestWillBeSent' && /\/api\/state(?:\?|$)/.test(m.params.request.url))
    stateRequests.add(m.params.requestId);
  if (m.method === 'Network.responseReceived' && stateRequests.has(m.params.requestId))
    reads.push(`HTTP ${m.params.response.status}`);
  if (m.method === 'Network.loadingFailed' && stateRequests.has(m.params.requestId))
    reads.push(m.params.errorText);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
});
const send = (method, params = {}) => new Promise(r => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async expr => {
  const {error, result} = await send('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true});
  if (error) throw new Error(`Chrome could not evaluate ${expr.slice(0, 100)}: ${error.message}`);
  if (result?.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
  return result?.result?.value;
};
let fail = 0;
// The Detail standard (DESIGN.md) on the map: one control height per row, and text at 4.5:1 against what is behind it.
const heights = `[...document.querySelectorAll('.maptool, .zoomctl')].map(r => [...r.querySelectorAll('.btn, .search')].filter(e => e.offsetParent)
  .map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.height * 10) / 10, Math.round(b.top + b.height / 2)]; }))`;
// Every control `h` px tall; those on one line (a phone's toolbar wraps to two) with their centres level.
const oneHeight = (rows, h) => rows.length > 0 && rows.every(r => r.every(([x, c]) => Math.abs(x - h) <= 1 && r.every(([, d]) => Math.abs(d - c) <= 1 || Math.abs(d - c) >= h / 2)));
const contrastOf = sel => `(() => { const rgb = s => (s.match(/[\\d.]+/g) || []).map(Number);
  const lum = c => c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0);
  const mix = (a, b, t) => a.map((v, i) => v * t + b[i] * (1 - t));
  const bgOf = el => { for (let e = el; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length >= 3 && (c.length < 4 || c[3] > 0)) return [e, c.slice(0, 3)]; } return [document.documentElement, [255, 255, 255]]; };
  const out = [];
  document.querySelectorAll(${JSON.stringify(sel)}).forEach(el => {
    if (!el.offsetParent || getComputedStyle(el).visibility === 'hidden' || !el.textContent.trim()) return;
    const r0 = el.getBoundingClientRect(), cv = document.getElementById('canvas')?.getBoundingClientRect();
    if (el.closest('#canvas') && cv && (r0.bottom < cv.top || r0.top > cv.bottom || r0.right < cv.left || r0.left > cv.right)) return;
    const [holder, bg] = bgOf(el), [, under] = bgOf(holder.parentElement || holder);
    let a = 1; for (let e = el; e && e !== document.body; e = e.parentElement) a *= +getComputedStyle(e).opacity;
    const F = mix(rgb(getComputedStyle(el).color), under, a), B = mix(bg, under, a), l1 = lum(F), l2 = lum(B), r = (Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05);
    const size = parseFloat(getComputedStyle(el).fontSize), big = size >= 18 || (size >= 14 && +getComputedStyle(el).fontWeight >= 700);
    if (r < (big ? 3 : 4.5)) out.push(el.className + ' "' + el.textContent.trim().slice(0, 24) + '" ' + r.toFixed(2)); });
  return out; })()`;
const contrast = contrastOf('#canvas .mkt, #canvas .mt, #canvas .ms, #canvas .mtag, #canvas .mused, #canvas .mlabel, #canvas .mband-t, .mappanel .mchip, .mappanel .mchips-t, .maptool .chip, .zoomctl .zoom');
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' :: ' + detail}`); if (!ok) fail++; };
const size = async (width, height, mobile = false) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
const browserState = () => run(`({
  location: location.origin + location.pathname + location.hash,
  dom: document.readyState,
  heading: document.querySelector('#main h1')?.textContent,
  ready: typeof D !== 'undefined' && D !== null,
  fatal: typeof FATAL !== 'undefined' && FATAL ? FATAL.fatal : null,
  map: typeof children,
  router: typeof lastRoute !== 'undefined' ? lastRoute : null
})`);
async function waitForPage(label, ready) {
  // Time-based, with room for a slow Windows fixture to build its first state; healthy loads move on immediately.
  const end = Date.now() + 60_000;
  while (Date.now() < end) {
    try {
      if (await ready()) return;
    } catch (e) {
      // Navigation can briefly detach the old runtime context. Any other evaluation error is a test failure.
      if (!/Cannot find context|Execution context was destroyed|Inspected target navigated/.test(e.message)) throw e;
    }
    await sleep(100);
  }
  const state = await browserState();
  throw new Error(`Timed out waiting for ${label}: ${JSON.stringify(state)}; /api/state: ${reads.join(', ') || 'no response'}; page errors: ${errors.join('; ') || 'none'}`);
}
const load = async (url = login) => {
  const origin = new URL(url).origin;
  reads.length = 0;
  stateRequests.clear();
  const nav = await send('Page.navigate', {url});
  if (nav.error || nav.result?.errorText)
    throw new Error(`Chrome could not open LAE at ${origin}: ${nav.error?.message || nav.result.errorText}`);
  await waitForPage('the project records and route', () => run(`location.origin === ${JSON.stringify(origin)} &&
    location.pathname === '/' && typeof children === 'function' &&
    typeof D !== 'undefined' && D !== null && !FATAL && !!document.querySelector('#main h1')`));
};
// A level is ready once its boxes are placed (or, for a part's files, once the list is there).
const go = async hash => { await run(`location.hash = ${JSON.stringify(hash)}`); await settle(); };
const settle = async () => { for (let i = 0; i < 50; i++) { await sleep(60); if (await run(`!!document.querySelector('.mstage.placed, #mfiles, .fsecs, .mcards, .flow-catalog, .flow-system')`)) break; } await sleep(400); };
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
// The smallest text on the canvas as rendered, in px: its font size at the camera's zoom.
const smallest = `(() => { const k = UI.cam[document.getElementById('canvas').dataset.scope].k;
  const els = [...document.querySelectorAll('#canvas .mstage .mk, #canvas .mstage .mt, #canvas .mstage .ms, #canvas .mstage .mused, #canvas .mstage .mlabel, #canvas .mstage .mband-t, #canvas .mstage .mtag')].filter(el => el.offsetParent && getComputedStyle(el).visibility !== 'hidden');
  return Math.min(...els.map(el => parseFloat(getComputedStyle(el).fontSize) * k)); })()`;
const zoom = () => run(`UI.cam[document.getElementById('canvas').dataset.scope].k`);
// Drawn geometry, checked as rendered: no two boxes overlap and no label sits on a box.
const overlaps = `(() => { const R = el => el.getBoundingClientRect(), hit = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  const boxes = [...document.querySelectorAll('#canvas .mbox')], labels = [...document.querySelectorAll('#canvas .mlabel')].filter(l => getComputedStyle(l).visibility !== 'hidden'), out = [];
  boxes.forEach((a, i) => boxes.slice(i + 1).forEach(b => { if (hit(R(a), R(b))) out.push(a.dataset.part + ' on ' + b.dataset.part); }));
  labels.forEach(l => boxes.forEach(b => { if (hit(R(l), R(b))) out.push(l.textContent + ' on ' + b.dataset.part); }));
  return out; })()`;

const fits = `(() => { const p = document.querySelector('.mappanel').getBoundingClientRect(), t = document.querySelector('.maptool');
  return p.bottom <= innerHeight && t.getBoundingClientRect().height < 56; })()`;
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Network.enable');
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] });
  await size(1440, 900);
  if (login !== '-') {
  await load();

  // --- the whole system ---
  await go('#/map/root');
  await waitForPage('the root map layout', () => run(`lastHash === '#/map/root' &&
    !!document.querySelector('#canvas .mstage.placed')`));
  const areas = await run(`children('root')`);
  if (!Array.isArray(areas) || !areas.length) throw new Error('The sample project has no top-level parts to compare.');
  check('the whole system shows the top-level parts, each once', JSON.stringify((await run(`[...document.querySelectorAll('#canvas .mbox')].map(b => b.dataset.part)`)).sort()) === JSON.stringify(areas.slice().sort()), JSON.stringify(areas));
  check('…with every part inside one of them reachable by opening it', (await run(`Object.keys(D.comps).filter(id => !children('root').includes(id) && !lineage(id).length)`)).length === 0);
  check('the breadcrumb says where you are', await crumbs() === 'Whole system', await crumbs());
  // The lanes are marked by icons (owner's request, 7 Dec): each a button named by its lane, whose card says what the
  // lane holds; a click keeps it, Escape closes it, and it never covers the canvas's parts when the margin has room.
  const laneIcons = await run(`[...document.querySelectorAll('#canvas .mlane-i')].map(b => b.getAttribute('aria-label'))`);
  if (laneIcons.length) {
    check('each lane is an icon button named by its lane', laneIcons.every(Boolean) && laneIcons.includes('Ways in'), JSON.stringify(laneIcons));
    await click('#canvas .mlane-i');
    const tip = await run(`({open: document.getElementById('lanetip')?.matches(':popover-open'), text: document.getElementById('lanetip')?.innerText || '',
      expanded: document.querySelector('#canvas .mlane-i')?.getAttribute('aria-expanded')})`);
    check('…whose card opens on a click with the lane and what it holds', tip.open && tip.text.startsWith(laneIcons[0]) && tip.text.length > laneIcons[0].length + 20 && tip.expanded === 'true', JSON.stringify(tip));
    await key('Escape', 'Escape', 27);
    check('…and closes on Escape', !await run(`document.getElementById('lanetip')?.matches(':popover-open')`) && await run(`document.querySelector('#canvas .mlane-i').getAttribute('aria-expanded')`) === 'false');
  }
  check('connections are labelled with what one part does with the other', (await run(`[...document.querySelectorAll('#canvas .mlabel')].map(l => l.textContent)`)).includes('saves orders in'));
  await click('[data-fit]');
  check('Fit shows every box at 1440×900', (await run(allInView)).length === 0, JSON.stringify(await run(allInView)));
  check('…at 85 % or more, no text under 11 px', await zoom() >= 0.85 && await run(smallest) >= 11, `${await zoom()} · ${await run(smallest)} px`);
  check('no box text or label is cut', (await run(cut)).length === 0, JSON.stringify(await run(cut)));
  check('no boxes overlap and no label sits on a box', (await run(overlaps)).length === 0, JSON.stringify(await run(overlaps)));

  // --- one toolbar row; the key and what may be out of date behind buttons (an owner's review: the legend under the
  // map took as much room as a row of it, and said what the picture already shows) ---
  check('no legend under the map: one toolbar row holds where you are, a chip for the parts that may be out of date, Find, the list and the key',
    await run(`(() => { const t = document.querySelector('.maptool'), chip = t.querySelector('[popovertarget="stalepop"]');
      return !document.querySelector('.legend') && t.getBoundingClientRect().height < 56 && !!chip && chip.matches('.chip.warn') && /^\\d+ parts may be out of date$/.test(chip.textContent.trim()) && chip.getBoundingClientRect().height === t.querySelector('[data-mapview]').getBoundingClientRect().height
        && !!t.querySelector('[popovertarget="keypop"]') && !!t.querySelector('[data-mapview]'); })()`),
    await run(`document.querySelector('.maptool').innerText.replace(/\\s+/g, ' ')`));
  await click('[popovertarget="keypop"]');
  check('…the key opens over the map, under its button: what a line means and how to move the map', await run(`(() => { const p = document.getElementById('keypop'), r = p.getBoundingClientRect(), b = document.querySelector('[popovertarget="keypop"]').getBoundingClientRect();
    return p.matches(':popover-open') && /thicker/i.test(p.textContent) && /Drag to move/.test(p.innerText) && r.top >= b.bottom && r.top - b.bottom < 12 && r.right <= innerWidth && r.left >= 0; })()`),
    await run(`JSON.stringify([document.getElementById('keypop').matches(':popover-open'), document.getElementById('keypop').getBoundingClientRect()])`));
  await click('#main h1');
  check('…and a click elsewhere closes it', await run(`!document.getElementById('keypop').matches(':popover-open')`));
  await click('[popovertarget="stalepop"]');
  check('…the chip opens the parts that may be out of date, each a link to it', await run(`(() => { const p = document.getElementById('stalepop'), stale = children('root').filter(id => !D.comps[id].fresh);
    const links = [...p.querySelectorAll('a')].map(a => a.getAttribute('href'));
    return p.matches(':popover-open') && links.length === stale.length && stale.every(id => links.includes('#/map/root/' + id)); })()`),
    await run(`document.getElementById('stalepop').innerHTML.slice(0, 300)`));
  await click('#main h1');
  check('zoom and Fit are one control, with full screen, on the map\'s lower right corner, over no part after Fit', await run(`(() => { const z = document.querySelector('.mapctl .zoomctl'), m = document.querySelector('.mapctl').getBoundingClientRect(), c = document.getElementById('canvas').getBoundingClientRect();
    const hit = r => r.left < m.right && m.left < r.right && r.top < m.bottom && m.top < r.bottom;
    return !!z && !!z.querySelector('[data-zoom="-1"] + [data-fit] + [data-zoom="1"]') && !!document.querySelector('.mapctl [data-fullscreen]') && m.right <= c.right && m.bottom <= c.bottom && m.bottom > c.bottom - 24
      && !document.getElementById('morecue') && ![...document.querySelectorAll('#canvas .mbox')].some(b => hit(b.getBoundingClientRect())); })()`));
  // The judges (round 0): nothing is chosen for the owner. The level opens with no part selected, every line as it
  // is, and the details say what the level is and how to see a part's.
  check('the whole system opens with no part chosen: nothing marked or faded, the details the level\'s, saying how to choose', await run(`(() => { const d = document.getElementById('compdetail');
    return !document.querySelector('#canvas .mbox.sel, #canvas .mbox.dim, #canvas .medge.dim, #canvas .mbox.linked') && d.querySelector('h2').textContent === 'Whole system'
      && /Choose a part/.test(d.querySelector('.pchoose')?.textContent || '') && !d.querySelector('.conns'); })()`), await run(`document.getElementById('compdetail').innerText.slice(0, 200)`));
  check('…the details at rest are the project\'s summary', await run(`!!D.project.summary && document.querySelector('#compdetail .mdo').innerHTML === rich(D.project.summary)`));
  await click('[popovertarget="keypop"]');
  // A usability review: the Key left out half the map's signs.
  check('the Key explains every sign: lines, planned and quiet dashes, the part chosen, parts connected to it, planned parts', await run(`(() => { const t = document.getElementById('keypop').textContent;
    return [/thicker/i, /dashe/i, /The part chosen/, /Connected to the chosen part/, /A planned part/].every(w => w.test(t)) && !!document.querySelector('#keypop .keybox.sel, #keypop .keybox.linked, #keypop .keybox.planned'); })()`));
  const keyEdges = await run(`[...document.querySelectorAll('#keypop li')].map(row => { const text = document.createRange(); text.selectNodeContents(row.lastChild); return text.getBoundingClientRect().left; })`);
  check('the map key aligns every explanation to the same column', keyEdges.length > 1 && Math.max(...keyEdges) - Math.min(...keyEdges) <= 1, JSON.stringify(keyEdges));
  await click('#main h1');
  await click('#canvas .mbox[data-part="ordering-online"]');
  // Secondary information is discoverable by name. Files and commands remain available without opening a disclosure.
  check('a part’s name, action, files, connections and named detail are in the inspector', await run(`(() => {
    const d = document.getElementById('compdetail'), sections = [...d.children];
    const index = sel => sections.findIndex(e => e.matches(sel));
    const groups = [...d.querySelectorAll('.part-context details')], c = D.comps['ordering-online'];
    const authored = [c.details && 'Inside the code', c.watch && 'Watch out for', ...(c.more || []).map(x => x[0])].filter(Boolean);
    return index('h2') < index('.mdo') && index('.mdo') < index('.actions') && index('.pfiles') < index('.pconns')
      && index('.pconns') < index('.part-context') && !d.querySelector('.meta') && groups.length > 0
      && groups.every(g => !g.open && !!g.querySelector('summary').textContent.trim() && g.querySelector('summary').textContent.trim() !== 'More')
      && groups.every(g => g.parentElement.matches('.part-context')) && authored.every(title =>
        groups.some(g => g.querySelector('summary').textContent.trim() === title)); })()`),
    await run(`[...document.getElementById('compdetail').children].map(e => e.tagName + '.' + e.className).join(' ')`));
  check('a line\'s label is a pill on its line, the line running into it, never a gap in the line', await run(`[...document.querySelectorAll('#canvas .mlabel')].filter(l => getComputedStyle(l).visibility !== 'hidden').every(l => { const s = getComputedStyle(l);
    return parseFloat(s.borderTopWidth) >= 1 && s.borderTopStyle === 'solid' && s.borderTopColor !== 'rgba(0, 0, 0, 0)' && s.backgroundColor !== getComputedStyle(document.getElementById('canvas')).backgroundColor; })`));

  // --- the Detail standard (DESIGN.md) on the map ---
  check('the toolbar and the zoom controls: one height per row (36 px), centres lined up', oneHeight(await run(heights), 36), JSON.stringify(await run(heights)));
  await click('#canvas .mbox[data-part="saved-orders"]');
  for (const theme of ['light', 'dark']) {
    await run(`document.documentElement.dataset.theme = '${theme}'`); await sleep(150);
    check(`map text at 4.5:1 or more against what is behind it, a part chosen and the others faded (${theme})`, !(await run(contrast)).length, JSON.stringify(await run(contrast)));
  }
  await run(`document.documentElement.dataset.theme = 'light'`);
  check('a click leaves no focus ring on the part', await run(`getComputedStyle(document.querySelector('#canvas .mbox.sel')).outlineStyle`) === 'none');
  check('…nor any box round the map', await run(`(() => { const s = getComputedStyle(document.getElementById('canvas')); return s.boxShadow === 'none' && s.outlineStyle === 'none'; })()`),
    await run(`getComputedStyle(document.getElementById('canvas')).boxShadow`));

  // --- Full screen: enter, select, open a level, Back, leave ---
  const full = () => run(`document.body.classList.contains('fullmap')`);
  const fsCam = await transform(), yBefore = await run("scrollY");
  await click('[data-fullscreen]'); await settle();
  check('Full screen: the diagram fills the window, the selection kept, its details in a sheet beside it', await full()
    && await run(`document.getElementById('canvas').getBoundingClientRect().height > innerHeight * 0.7`) && await selected() === 'saved-orders'
    && await run(`(() => { const d = document.getElementById('compdetail').getBoundingClientRect(); return d.width >= 240 && d.left > innerWidth / 2 && d.bottom <= innerHeight + 1; })()`),
    JSON.stringify([await full(), await run(`document.getElementById('canvas').getBoundingClientRect().height`), await selected()]));
  await click('#canvas .mbox[data-part="pages"]');
  check('…selecting a part there shows its details in the sheet', await run(`document.getElementById('ct').textContent`) === 'Pages');
  await click('[data-fsdetail]'); await settle();
  check('…the sheet can be closed, giving the diagram the room', await full() && await run(`getComputedStyle(document.getElementById('compdetail')).display`) === 'none');
  await click('[data-fsdetail]'); await settle();
  await dblclick('#canvas .mbox[data-part="ordering-online"]');
  check('…opening a level stays in full screen', await hash() === '#/map/part/ordering-online' && await full(), `${await hash()} ${await full()}`);
  await run('history.back()'); await settle();
  check('…and Back returns to the level, still in full screen, the part opened selected', await full() && await hash() === '#/map/root/ordering-online' && await selected() === 'ordering-online',
    `${await hash()} ${await full()} ${await selected()}`);
  // A part with no parts inside has no diagram of its own to open in full screen: an owner's review found Enter there
  // left full screen for the part's page. It shows the part's details instead, the sheet opened if it was closed.
  await click('[data-fsdetail]'); await settle();
  await dblclick('#canvas .mbox[data-part="saved-orders"]'); await settle();
  check('…a part with nothing inside stays in full screen when opened, its details shown', await full() && !(await hash()).startsWith('#/map/part/')
    && await selected() === 'saved-orders' && await run(`getComputedStyle(document.getElementById('compdetail')).display`) !== 'none'
    && await run(`document.getElementById('ct').textContent`) === 'Saved orders', `${await hash()} ${await full()} ${await selected()}`);
  await key('Escape', 'Escape', 27);
  check('Esc leaves full screen and puts the page back as it was', !await full() && await transform() === fsCam && await run("scrollY") === yBefore,
    `${await full()} ${fsCam} → ${await transform()} · ${yBefore} → ${await run('scrollY')}`);
  await run(`document.getElementById('canvas').focus()`);
  await key('f', 'KeyF', 70);
  check('F enters full screen too, and the button leaves it', await full() && !!await run(`document.querySelector('[data-fullscreen][aria-pressed="true"]')`));
  // The arrow keys move the selection to the next part that way, as they move a flow's step; the part takes the focus.
  const fromBox = await selected(), fromAt = await run(`(() => { const r = document.querySelector('#canvas .mbox.sel').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
  const dir = await run(`(() => { const s = document.querySelector('#canvas .mbox.sel').getBoundingClientRect(), mid = r => [r.left + r.width / 2, r.top + r.height / 2], c = mid(s);
    const bs = [...document.querySelectorAll('#canvas .mbox:not(.sel)')].map(b => mid(b.getBoundingClientRect()));
    return bs.some(([x]) => x > c[0] + 20) ? ['ArrowRight', 39] : bs.some(([x]) => x < c[0] - 20) ? ['ArrowLeft', 37] : bs.some(([, y]) => y > c[1] + 20) ? ['ArrowDown', 40] : ['ArrowUp', 38]; })()`);
  await key(dir[0], dir[0], dir[1]);
  check('…where the arrow keys move the selection to the next part that way, and the focus with it', await selected() !== fromBox && await run(`document.activeElement?.closest('.mbox')?.dataset.part`) === await selected()
    && await run(`(() => { const r = document.querySelector('#canvas .mbox.sel').getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, f = ${JSON.stringify(fromAt)};
      return ${JSON.stringify(dir[0])} === 'ArrowRight' ? x > f[0] : ${JSON.stringify(dir[0])} === 'ArrowLeft' ? x < f[0] : ${JSON.stringify(dir[0])} === 'ArrowDown' ? y > f[1] : y < f[1]; })()`),
    `${dir[0]}: ${fromBox} → ${await selected()} · focus ${await run(`document.activeElement?.outerHTML.slice(0, 80)`)}`);
  await click('[data-fullscreen]'); await settle();
  check('…left', !await full());
  await go('#/map/flows');
  const firstFlow = '.flow-catalog a[href="#/map/flows/someone-orders-a-cake"]';
  check('Flows opens a catalog organized by map area', await run(`document.querySelector('${firstFlow}')?.closest('section').querySelector('h2').textContent.includes('Pages') && !document.querySelector('.flowcard')`));
  await click(firstFlow);
  check('a flow opens with its own visible name, version and actions, and a link back to the catalog', await run(`(() => { const h = document.querySelector('.flowhead'); if (!h) return false;
    const r = h.getBoundingClientRect(), t = h.querySelector('h2'), inside = el => { const b = el.getBoundingClientRect(); return b.top >= r.top - 1 && b.bottom <= r.bottom + 1; };
    return !!t && t.getBoundingClientRect().width > 1 && t.textContent === D.flows.find(f => f.id === 'someone-orders-a-cake').title && /version/i.test(h.textContent)
      && document.querySelector('.crumb[href="#/map/flows"]')?.textContent.trim() === 'All flows' && !/read from the code/i.test(document.querySelector('.flowcard').innerText)
      && inside(h.querySelector('[data-fullscreen]')) && [...h.querySelectorAll('[data-approve-flow]')].every(inside) && r.height <= 72; })()`),
    await run(`document.querySelector('.flowhead')?.outerHTML.slice(0, 300) || 'no .flowhead'`));
  check('…its steps numbered, each naming its part, no rail of dots', await run(`!document.querySelector('.fl-gut, .fl-dot') && [...document.querySelectorAll('.fl-step')].every(s => s.querySelector('.stepn') && s.querySelector('.fl-part'))`));
  // An audit found the same part's chip on step after step. Steps 2 and 3 are the order server's; without the branch
  // between them (that names another part) step 3 doesn't name it again.
  await run(`D.flows.find(f => f.id === 'someone-orders-a-cake').branches = []; render(true)`); await settle();
  check('…a part named once where its run of steps starts, not on each step of it', await run(`(() => { const parts = [...document.querySelectorAll('.fl-step')].map(s => s.querySelector('.fl-part')?.textContent || '');
    return JSON.stringify(parts) === JSON.stringify(['Order pages', 'Order server', '', 'Email sender']); })()`),
    await run(`JSON.stringify([...document.querySelectorAll('.fl-step')].map(s => s.querySelector('.fl-part')?.textContent || ''))`));
  await load(); await go('#/map/flows/someone-orders-a-cake');
  check('…and a branch is a quiet box, not a coloured side stripe', await run(`[...document.querySelectorAll('.fl-if')].every(b => parseFloat(getComputedStyle(b).borderLeftWidth) <= 1)`));
  // Arrow keys move the selected step, as on a workflow.
  await run(`document.querySelector('.fl-step[data-fstep="1"]').focus()`);
  await key('ArrowDown', 'ArrowDown', 40);
  check('the down arrow selects the next step, and focus follows', (await hash()).endsWith('/2') && await run(`document.activeElement?.dataset.fstep`) === '2', `${await hash()} ${await run(`document.activeElement?.dataset.fstep`)}`);
  await key('ArrowUp', 'ArrowUp', 38);
  check('…and the up arrow the one before', (await hash()).endsWith('/1') && await run(`document.activeElement?.dataset.fstep`) === '1', await hash());
  // Selecting a step keeps the page still ("Show on map" sits at the row's right, in room every step keeps), the
  // selection stays marked under the mouse, and a step's words use the card's width.
  await go('#/map/flows/someone-orders-a-cake');  // no step selected
  const lastTop = () => run(`Math.round([...document.querySelectorAll('.fl-step')].at(-1).getBoundingClientRect().top)`), stepsAt = await lastTop();
  await click('.fl-step[data-fstep="2"] .fl-say');
  check('selecting a step moves nothing below it; its "Show on map" sits at the row\'s right', (await hash()).endsWith('/2') && await lastTop() === stepsAt
    && await run(`(() => { const r = document.querySelector('.fl-step[data-fstep="2"]').getBoundingClientRect(), a = document.querySelector('.fl-step[data-fstep="2"] .fl-show')?.getBoundingClientRect();
      return !!a && a.top < r.top + 30 && a.right > r.right - 220 && document.querySelector('.fl-step[data-fstep="2"] .fl-show').matches('.btn.quiet'); })()`), `${stepsAt} → ${await lastTop()}`);
  check('…12 px inside the highlighted row, not on its edge', await run(`(() => { const r = document.querySelector('.fl-step[aria-current]').getBoundingClientRect(), a = document.querySelector('.fl-step[aria-current] .fl-show')?.getBoundingClientRect(); return a ? Math.round(r.right - a.right) : -1; })()`) >= 12, String(await run(`(() => { const r = document.querySelector('.fl-step[aria-current]').getBoundingClientRect(), a = document.querySelector('.fl-step[aria-current] .fl-show')?.getBoundingClientRect(); return a ? Math.round(r.right - a.right) : -1; })()`)));
  const selBg = () => run(`getComputedStyle(document.querySelector('.fl-step[data-fstep="2"]')).backgroundColor`), underMouse = await selBg();
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 5, y: 5 }); await sleep(150);
  check('…it stays marked while the mouse is on it', underMouse === await selBg(), `${underMouse} under the mouse, ${await selBg()} without`);
  check('…and a branch under it keeps its distance (6 px or more)', await run(`(() => { const s = document.querySelector('.fl-step[data-fstep="2"]'), b = s.closest('li').querySelector('.fl-if');
    return !!b && b.getBoundingClientRect().top - s.getBoundingClientRect().bottom >= 6; })()`));
  check('a step\'s words use the card\'s width, not two thirds of it', await run(`(() => { const ol = document.querySelector('.flowlist ol').getBoundingClientRect().width;
    return [...document.querySelectorAll('.fl-text')].every(t => { const m = getComputedStyle(t).maxWidth; return m === 'none' || parseFloat(m) >= ol * 0.8; }); })()`),
    await run(`[getComputedStyle(document.querySelector('.fl-text')).maxWidth, document.querySelector('.flowlist ol').getBoundingClientRect().width]`));
  const flowFont = await run(`parseFloat(getComputedStyle(document.querySelector('.fl-say')).fontSize)`);
  await click('[data-fullscreen]'); await settle();
  check('a flow fills the screen too, with its name at the top', await full() && await run(`(() => { const f = document.querySelector('.fullable').getBoundingClientRect(), t = document.querySelector('.flowhead h2').getBoundingClientRect();
    return f.width >= innerWidth - 2 && f.height >= innerHeight - 2 && t.width > 100 && t.height > 10; })()`));
  check('…and full screen enlarges it: bigger text, the steps across most of the width', await run(`(() => { const l = document.querySelector('.flowlist ol').getBoundingClientRect();
    return parseFloat(getComputedStyle(document.querySelector('.fl-say')).fontSize) >= ${flowFont} * 1.15 && l.width >= innerWidth * 0.6; })()`),
    await run(`[parseFloat(getComputedStyle(document.querySelector('.fl-say')).fontSize), document.querySelector('.flowlist ol').getBoundingClientRect().width, innerWidth]`));
  await key('ArrowDown', 'ArrowDown', 40);
  check('…where the arrow keys move the selected step at once, with no ring on Leave full screen', (await hash()).endsWith('/3') && await run(`!document.querySelector('[data-fullscreen]').matches(':focus-visible')`),
    `${await hash()} · focus on ${await run(`document.activeElement?.outerHTML.slice(0, 90)`)}`);
  check('…its "Show on map" 12 px inside the row there too, clear of its focus ring', await run(`(() => { const r = document.querySelector('.fl-step[aria-current]').getBoundingClientRect(), a = document.querySelector('.fl-step[aria-current] .fl-show')?.getBoundingClientRect(); return a ? Math.round(r.right - a.right) : -1; })()`) >= 12, String(await run(`(() => { const r = document.querySelector('.fl-step[aria-current]').getBoundingClientRect(), a = document.querySelector('.fl-step[aria-current] .fl-show')?.getBoundingClientRect(); return a ? Math.round(r.right - a.right) : -1; })()`)));
  await key('Escape', 'Escape', 27);
  check('…and Esc leaves it', !await full());
  // A flow's part chips: 12 px or more, 4.5:1 in both themes.
  for (const theme of ['dark', 'light']) {
    await run(`document.documentElement.dataset.theme = '${theme}'`); await sleep(150);
    check(`a flow's part chips are 12 px or more and 4.5:1 (${theme})`, await run(`[...document.querySelectorAll('.fl-part')].every(e => parseFloat(getComputedStyle(e).fontSize) >= 12)`)
      && !(await run(contrastOf('.fl-part'))).length, JSON.stringify(await run(contrastOf('.fl-part'))));
  }
  await run(`document.documentElement.dataset.theme = 'light'`);

  await size(390, 844, true);
  await go('#/map/flows');
  await run(`(() => {
    const seed = D.flows.find(f => f.id === 'someone-orders-a-cake');
    D.flows.push(...Array.from({length: 60}, (_, i) => ({
      ...seed, id:'collection-flow-' + i, title:'Packing scenario ' + String(i).padStart(2, '0'),
      group:'Packing & pickup', summary:'A distinct scenario in the large catalog.',
      recovery:i === 4 ? [{key:'printer-offline', title:'Printer offline after saving', step:1, signal:'The label printer is offline.', state:'The order is saved.', next:'Check the printer before repeating the order.'}] : [],
      branches:[{after:0, label:'the code on the label is unreadable', t:'Asks the bakery to reprint it.', c:'order-pages', back:null}]
    })));
    render(true);
  })()`);
  const flowLinks = '#main .flow-catalog .rowlink';
  const rowsShown = () => run(`document.querySelectorAll('${flowLinks}').length`);
  check('a large catalog renders one page of rows and fits a phone', await rowsShown() === 24 && await run('document.documentElement.scrollWidth <= innerWidth'));
  await click('[data-coll-sheet="flows"]');
  // A few short groups are a segmented choice (radio buttons named f-flows-group).
  await run(`document.querySelector('input[name="f-flows-group"][value="group:Packing & pickup"]').click()`);
  check('a named group can be selected and sorted in both directions', await run(`document.querySelector('${flowLinks}').textContent.includes('Packing scenario 00')`));
  await click('[data-coll-dir="flows"]');
  check('descending order puts the last title first', await run(`document.querySelector('${flowLinks}').textContent.includes('Packing scenario 59')`));
  await run(`document.querySelector('[data-more="flows"]').scrollIntoView({block:'center'})`);
  await click('[data-more="flows"]');
  check('Show more appends the next page of the group and focuses its first new row', await rowsShown() === 48
    && await run(`document.activeElement === document.querySelectorAll('${flowLinks}')[24]`));
  await run(`(() => { const q = document.getElementById('q-flows'); q.focus(); q.value = 'label is unreadable'; q.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  check('search matches branch text and keeps focus in the search box', await rowsShown() === 24 && await run(`document.activeElement.id === 'q-flows' && document.querySelector('.collend .count').textContent.trim().startsWith('60 of ')`));
  const scenario = '.flow-catalog a[href="#/map/flows/collection-flow-45"]';
  await run(`document.querySelector('${scenario}').scrollIntoView({block:'center'}); document.querySelector('${scenario}').focus({preventScroll:true})`);
  const beforeOpen = await run('scrollY');
  await key('Enter', 'Enter', 13);
  check('a keyboard-selected search result opens the exact flow', await hash() === '#/map/flows/collection-flow-45' && await run(`document.querySelector('.flowhead h2').textContent === 'Packing scenario 45'`));
  await run('history.back()'); await settle();
  check('Back restores the search, group, scroll position and selected row focus', await hash() === '#/map/flows' && await run(`
    document.activeElement.matches('${scenario}') && document.getElementById('q-flows').value === 'label is unreadable'
    && document.querySelector('input[name="f-flows-group"]:checked')?.value === 'group:Packing & pickup' && Math.abs(scrollY - ${beforeOpen}) <= 2`));
  await run(`(() => { const q = document.getElementById('q-flows'); q.value = 'printer offline'; q.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  await click(`${flowLinks}[href$="/recovery-printer-offline"]`);
  check('a recovery case beyond the first page opens at its disclosure', await hash() === '#/map/flows/collection-flow-4/recovery-printer-offline'
    && await run(`!!document.querySelector('#recovery-printer-offline[open]') && document.activeElement.matches('#recovery-printer-offline summary')`));
  await run('history.back()'); await settle();
  await run(`(() => { const q = document.getElementById('q-flows'); q.focus(); q.value = 'no-such-flow'; q.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  check('zero results offers Clear filters and leaves no previous detail', await rowsShown() === 0 && await run(`!!document.querySelector('.noresults') && !!document.querySelector('[data-coll-clear="flows"]') && !document.querySelector('.flowcard')`));
  await size(1440, 900);
  await load();

  // --- a leaf part's level leads with what it does and what people can do, as a table; the side panel stays short ---
  const can = ["- `/orders today` — lists the day's orders (staff)", "- `/orders close` — stops new orders for tomorrow (senior staff)",
    "- `/orders open` — takes orders again (senior staff)", "- `/cake add` — adds a cake to the shop (staff)", "- `/cake remove` — takes a cake off (staff)",
    "- `/pickup move` — moves a pickup day for an order (staff and the customer who ordered)", "- the order page — takes an order",
    "- every morning at six — prints the day's packing list (staff)", "- `python scripts/backup.py` — copies the orders"].join('\n');
  // Who starts each line (state.py canDoLines): the commands, a line that doesn't say (null), a job and a script.
  const groups = ['command', 'command', 'command', 'command', 'command', 'command', null, 'job', 'script'];
  await run(`D.comps['order-server'].canDo = ${JSON.stringify(can)}; D.comps['order-server'].canDoLines = ${JSON.stringify(can)}.split('\\n').map((l, i) => ({text: l.slice(2), group: ${JSON.stringify(groups)}[i]}));
    D.comps['order-server'].does = ${JSON.stringify('Takes each order from the page. It checks the pickup day, saves the order and asks for the email.')};
    D.comps['order-server'].details = 'It checks the day first, then saves.'`);
  await go('#/map/part/order-server');
  check('a leaf part\'s page names it at the top of its main column; the details beside it don\'t again', await run(`(() => { const h = document.querySelector('#mfiles .mhead h2');
    return h?.textContent === D.comps['order-server'].title && h.getBoundingClientRect().top < document.querySelector('#mfiles .mdoes').getBoundingClientRect().top
      && document.getElementById('ct').matches('.sr') && ![...document.querySelectorAll('#compdetail p.mdo')].length; })()`));
  check('a leaf part\'s level shows what it does and what people can do in the main column, above its files', await run(`(() => { const m = document.getElementById('mfiles');
    const d = m.querySelector('.mdoes'), t = m.querySelector('table.ctable'), f = m.querySelector('.fgroup');
    return !!d && d.textContent.includes('Takes each order') && !!t && !!f && (d.compareDocumentPosition(t) & 4) && (t.compareDocumentPosition(f) & 4); })()`));
  check('…as a table: command, what it does, who (a quiet tag, however long the "(…)" that ends the line)', await run(`(() => { const rows = [...document.querySelector('#mfiles table.ctable').querySelectorAll('tr')];
    return rows.length === 7 && rows[0].querySelector('td code')?.textContent === '/orders today' && rows[0].querySelector('.whotag')?.textContent === 'Staff'
      && rows[1].querySelector('.whotag')?.textContent === 'Senior staff' && !rows[0].textContent.includes('(staff)')
      && rows[5].querySelector('.whotag')?.textContent === 'Staff and the customer who ordered' && !rows[6].querySelector('.whotag'); })()`));
  check('…every row with the same columns, so what each does wraps at one width', await run(`(() => { const rows = [...document.querySelector('#mfiles table.ctable').querySelectorAll('tr')];
    const ws = new Set(rows.map(r => Math.round(r.children[1].getBoundingClientRect().width))); return rows.every(r => r.children.length === 3) && ws.size === 1; })()`),
    JSON.stringify(await run(`[...document.querySelector('#mfiles table.ctable').querySelectorAll('tr')].map(r => [r.children.length, Math.round(r.children[1].getBoundingClientRect().width)])`)));
  // An audit found scheduled jobs tagged "Players" and maintainers' scripts among the commands people use.
  check('…in three runs: what people use, then what runs by itself (nobody starts it, so no "who"), then maintainers\' commands folded away', await run(`(() => { const s = document.querySelector('#mfiles .mcando');
    const heads = [...s.querySelectorAll('h4.crun')].map(h => h.textContent), tables = [...s.querySelectorAll(':scope > table.ctable')], more = s.querySelector('details.crun');
    return JSON.stringify(heads) === '["People use","Runs by itself"]' && tables.length === 2 && tables[1].querySelectorAll('tr').length === 1 && !tables[1].querySelector('.whotag')
      && tables[1].textContent.includes('packing list') && !tables[1].textContent.includes('(staff)') && !!more && !more.open && /^Maintainers run by hand/.test(more.querySelector('summary').textContent)
      && more.querySelectorAll('tr').length === 1 && !more.querySelector('.whotag'); })()`), await run(`document.querySelector('#mfiles .mcando')?.innerText.slice(0, 400)`));
  check('…its file count said once, under Files, not again in the details beside it', await run(`(() => { const n = D.comps['order-server'].fileCount;
    const said = (document.querySelector('.mapgrid').innerText.match(new RegExp('\\\\b' + n + '[\\\\s\\\\u00a0]files?\\\\b', 'g')) || []).length;
    return said === 1 && ![...document.querySelectorAll('#compdetail h3')].some(h => h.textContent === 'Files') && !document.querySelector('#mfiles a[href="#/map/files/order-server"]'); })()`),
    await run(`document.querySelector('.mapgrid').innerText.match(/\\b\\d+ files?\\b.*$/gm)`));
  // The page's own "How it works" section is shown as "Inside the code", so it doesn't read as the page's name.
  check('…its "How it works" section is called "Inside the code", not the name of the page it is on', await run(`[...document.querySelectorAll('.mapgrid details.authored > summary')].map(s => s.textContent).join() === 'Inside the code'`),
    await run(`[...document.querySelectorAll('.mapgrid details.authored > summary')].map(s => s.textContent).join()`));
  check('…and the details beside it don\'t repeat the list', await run(`!document.querySelector('#compdetail table.ctable') && !document.querySelector('#compdetail .mcan, #compdetail .mdoes')`));
  await run(`UI.openGroups['map:more'] = true`);
  await go('#/map/part/ordering-online/order-server');
  check('on a drawn level the details say how many things people can do, the first five as a plain list, and link to the rest', await run(`(() => { const s = document.querySelector('#compdetail .mcan');
    const p = document.getElementById('compdetail').getBoundingClientRect(), items = [...s.querySelectorAll('ul.cando > li')];
    return !!s && items.length === 5 && !s.querySelector('.cchip') && items.every(li => getComputedStyle(li).display !== 'flex' && li.getBoundingClientRect().right <= p.right)
      && /7/.test(s.querySelector('h3').textContent) && /^See all/.test(s.querySelector('a[href="#/map/part/order-server"]')?.textContent || '')
      && s.querySelector('p').textContent === 'Also 1 thing runs by itself and 1 command for maintainers.'; })()`),
    await run(`document.querySelector('#compdetail .mcan')?.innerHTML`));
  // Each number once in the details (More open here): the heading's count isn't said again on its button, the file count once.
  check('…saying each number once: how many files once, beside the files icon; Open and Show all without a count', await run(`(() => { const d = document.getElementById('compdetail'), n = D.comps['order-server'].fileCount;
    const said = (d.innerText.match(new RegExp('\\\\b' + n + '[\\\\s\\\\u00a0]files?\\\\b', 'g')) || []).length;
    return said === 1 && !!d.querySelector('.mfilesline a.part-file-link[href^="#/map/files/"]') && ![...d.querySelectorAll('[data-open], .mcan a')].some(a => /\\d/.test(a.textContent)); })()`),
    await run(`document.getElementById('compdetail').innerText.replace(/\\s+/g, ' ').slice(0, 400)`));
  await size(390, 844, true);
  await go('#/map/part/order-server');
  // On a phone a step's words use the row's whole width: "Show on map" is a 44 px button on its part's line.
  await go('#/map/flows/someone-orders-a-cake/2');
  const ph = await run(`(() => { const row = document.querySelector('.fl-step[data-fstep="2"]'), r = row.getBoundingClientRect(), say = row.querySelector('.fl-say'), rr = document.createRange(); rr.selectNodeContents(say);
    const right = Math.max(...[...rr.getClientRects()].map(x => x.right)), chip = row.querySelector('.fl-part').getBoundingClientRect(), a = row.querySelector('.fl-show')?.getBoundingClientRect();
    const others = [...document.querySelectorAll('.fl-step:not([aria-current]) .fl-body')].map(b => Math.round(r.right - b.getBoundingClientRect().right));
    return {room: Math.round(r.right - right), others, icon: a ? [Math.round(a.width), Math.round(a.height), Math.round(a.top + a.height / 2 - (chip.top + chip.height / 2))] : null}; })()`);
  check('phone: a step\'s words use the row\'s width, "Show on map" a 44 px button on its part\'s line', !!ph.icon && ph.icon[0] >= 44 && ph.icon[1] >= 44 && Math.abs(ph.icon[2]) <= 4
    && ph.others.every(x => x <= 12), JSON.stringify(ph));
  await go('#/map/part/order-server');
  check('phone: the table stacks, each row one block', await run(`(() => { const r = document.querySelector('#mfiles table.ctable tr'); return getComputedStyle(r).display === 'block' && document.documentElement.scrollWidth <= innerWidth; })()`));
  await size(1440, 900);

  // --- a part's entry points, first under its details' More ---
  await run(`D.comps['order-server'].canDo = ${JSON.stringify("- `/orders today` — lists the day's orders\n- The order page — takes an order")}`);
  await run(`D.comps['order-server'].canDoLines = [{text: "\u0060/orders today\u0060 — lists the day's orders", group: 'command'}, {text: 'The order page — takes an order', group: null}]`);
  await run(`UI.openGroups['map:more'] = false`);
  await go('#/map/part/ordering-online/order-server');
  // A usability review: what people can do and the files answer "which file handles this?", but sat under More.
  check('what people can do with a part, and its files, are in view in its details, not under "More"', await run(`(() => { const s = document.querySelector('#compdetail .mcan'), f = document.querySelector('#compdetail .pfiles');
    return !!s && !s.closest('details') && !!f && !f.closest('details') && !!f.querySelector('.kfiles') && s.querySelectorAll('ul.cando > li').length === 2 && !!s.querySelector('li code') && !s.textContent.includes('\u0060'); })()`));
  await go('#/map/root/ordering-online');
  check('an area\'s details don\'t say again how many parts it has (its box does), and its Open carries no count', await run(`!/\\d/.test(document.querySelector('#compdetail [data-open]').textContent) && !/parts[\\s\\u00a0]inside/.test(document.getElementById('compdetail').innerText)
    && /2[\\s\\u00a0]parts[\\s\\u00a0]inside/.test(document.querySelector('#canvas .mbox[data-part="ordering-online"] .mkt').textContent)`),
    await run(`document.querySelector('#compdetail [data-open]').textContent`));
  // An outside service named after its maker ("Stripe", run by Stripe) doesn't say the name twice.
  await run(`D.comps['email-sender'].kind = 'Outside service · Email sender'`);
  await go('#/map/root');
  check('an outside service whose maker has its name says it once: "Outside service", not "Outside service · Email sender"', (await run(`document.querySelector('#canvas .mbox[data-part="email-sender"] .mkt').textContent`)).replace(/\u00a0/g, ' ') === 'Outside service',
    await run(`document.querySelector('#canvas .mbox[data-part="email-sender"] .mkt').textContent`));
  // An audit found two parts on a 640 px canvas, mostly empty.
  await go('#/map/part/pages');
  check('a level of two parts gets a canvas as tall as its drawing, the map\'s controls under it', await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect(), bs = [...document.querySelectorAll('#canvas .mbox')].map(b => b.getBoundingClientRect());
    const top = Math.min(...bs.map(r => r.top)), bottom = Math.max(...bs.map(r => r.bottom)), ctl = document.querySelector('.mapctl').getBoundingClientRect();
    return bs.length === 2 && c.height < 360 && top - c.top <= 48 && c.bottom - bottom <= ctl.height + 48 && ctl.top >= bottom - 1; })()`),
    await run(`JSON.stringify([document.getElementById('canvas').getBoundingClientRect().height, document.querySelectorAll('#canvas .mbox').length])`));
  await go('#/map/root');

  check('the map panel, its legend and hint included, ends inside a 1440 × 900 window, its toolbar one row', await run(fits));
  check('on arrival nothing is faded', await run(`document.querySelectorAll('#canvas .mbox.dim, #canvas .medge.dim').length`) === 0);

  // --- root → area by double-click ---
  await dblclick('#canvas .mbox[data-part="ordering-online"]');
  check('double-click opens a part', await hash() === '#/map/part/ordering-online', await hash());
  check('…and the breadcrumb follows', await crumbs() === 'Whole system / Ordering online', await crumbs());
  check('parts outside it that connect to it are chips, not boxes', JSON.stringify(await run(`[...document.querySelectorAll('.mappanel .mchip')].map(c => c.dataset.chip).sort()`)) === JSON.stringify(['email-sender', 'pages', 'saved-orders'])
    && await run(`document.querySelectorAll('#canvas .mbox').length`) === 2, await run(`document.querySelector('.mappanel .mchipband')?.innerText`));
  check('a planned part shows as planned', await run(`document.querySelector('#canvas .mbox[data-part="card-payments"]')?.classList.contains('planned')`) === true);
  await click('[data-fit]');
  check('Fit shows every box of the area at 85 % or more, no text under 11 px', (await run(allInView)).length === 0 && await zoom() >= 0.85 && await run(smallest) >= 11, `${await run(allInView)} at ${await zoom()} · ${await run(smallest)} px`);
  check('…with nothing cut or overlapping', !(await run(cut)).length && !(await run(overlaps)).length, JSON.stringify([await run(cut), await run(overlaps)]));

  // --- select, then open by the button ---
  const before = await transform();
  await click('#canvas .mbox[data-part="order-server"]');
  check('a click selects a part without moving the map', await selected() === 'order-server' && await transform() === before, `${await selected()} ${before} → ${await transform()}`);
  check('…and its details say its connections in words, inside each part\'s row', (await run(`document.querySelector('#compdetail .conns:not(.thru)').textContent.replace(/\\u00a0/g, ' ')`)).includes('saves orders in Saved orders'), await run(`document.querySelector('#compdetail .conns:not(.thru)')?.innerText`));
  check('…each connection row a hover card, its chevron at the right, that opens to its links and the way to the part', await run(`(() => { const row = document.querySelector('#compdetail .conns:not(.thru) > li details'), s = row.querySelector('summary');
    const a = getComputedStyle(s, '::after'); if (s.querySelector('a') || a.borderBottomStyle !== 'solid' || !row.matches('.card')) return false;
    const was = location.hash; s.click(); const go = row.querySelector('a.btn[href^="#/map/"]'); return row.open && location.hash === was && !!go && !!go.offsetParent && go.matches('.btn.cmap') && go.textContent === 'Show part' && /on the map$/.test(go.getAttribute('aria-label') || '')
      && !document.querySelector('#compdetail .conns > li > .btn.icon'); })()`),
    await run(`document.querySelector('#compdetail .conns:not(.thru) > li')?.innerHTML.slice(0, 200)`));
  check('…marking it and its neighbours, fading the rest', await run(`document.querySelector('#canvas .mbox[data-part="card-payments"]').classList.contains('dim')`) === false
    && await run(`[...document.querySelectorAll('#canvas .medge.on')].length`) === 1, String(await run(`[...document.querySelectorAll('#canvas .medge.on')].length`)));
  check('…and lighting the chips of the outside parts it connects to', JSON.stringify(await run(`[...document.querySelectorAll('.mappanel .mchip.on')].map(c => c.dataset.chip).sort()`)) === JSON.stringify(['email-sender', 'pages', 'saved-orders']));
  const cam = await transform();
  await click('#compdetail [data-open]');
  await settle();
  check('Open in the details goes to the part\'s files', await hash() === '#/map/part/order-server' && await crumbs() === 'Whole system / Ordering online / Order server', `${await hash()} ${await crumbs()}`);
  check('…each with what it is responsible for', (await run(`document.getElementById('mfiles').innerText`)).includes('refuses closed days and builds the order summary'));
  await run('history.back()'); await settle();
  check('Back returns to the level with the part selected', await hash() === '#/map/part/ordering-online/order-server' && await selected() === 'order-server', `${await hash()} ${await selected()}`);
  check('…and the map where it was', await transform() === cam, `${cam} → ${await transform()}`);

  // --- keyboard: Enter opens, Up returns ---
  await go('#/map/part/pages');
  await run(`document.querySelector('#canvas .mbox[data-part="order-pages"]').focus()`);
  await key('Enter', 'Enter', 13);
  check('Enter opens the focused part', await hash() === '#/map/part/order-pages', await hash());
  check('a folder of more than 15 files folds away, its description still shown', await run(`(() => { const g = [...document.querySelectorAll('#mfiles .fgroup')].find(g => g.querySelector('.fdir')?.innerText.startsWith('static/cakes/'));
    return !!g && g.innerText.includes('a picture of each cake') && !!g.querySelector('details.fmore:not([open])') && g.querySelector('details summary').textContent === '16 files'; })()`));
  // Only code files need a line (`lae map files`): the cake pictures say quietly that they don't; every code file here
  // has its line. A code file without one (added here to the page's data) says "Not described yet".
  const undescribed = await run(`[...document.querySelectorAll('#mfiles li')].filter(li => li.textContent.includes('Not described yet')).map(li => li.title)`);
  check('files that aren\'t code say quietly that they need no line, never "Not described yet"', !undescribed.length
    && await run(`[...document.querySelectorAll('#mfiles li')].filter(li => li.title.endsWith('.svg')).every(li => li.textContent.includes('Not code, no description needed'))`), JSON.stringify(undescribed));
  check('…and how many files, and how many described, said once', /^20 files · all described by your agent/.test(await run(`document.querySelector('#mfiles .fsum').textContent`)), await run(`document.querySelector('#mfiles .fsum').textContent`));
  check('a code file nobody described yet says so', await run(`(() => { const c = D.comps['order-pages'], f = 'shop/static/menu.js'; c.files.push(f); render(true);
    const said = [...document.querySelectorAll('#mfiles li')].find(li => li.title === f)?.textContent.includes('Not described yet'); c.files.pop(); render(true); return !!said; })()`));
  await run(`document.querySelector('.maptool a[aria-label="Up one level"]').focus()`);
  await key('Enter', 'Enter', 13);
  check('Up returns one level, to the part just left', await hash() === '#/map/part/pages/order-pages' && await selected() === 'order-pages', `${await hash()} ${await selected()}`);
  await click('.crumbs a[href="#/map/root"]');
  await settle();
  check('the breadcrumb goes back to the whole system', await hash() === '#/map/root', await hash());
  for (const addr of ['#/map/part/no-such-part', '#/map/root/no-such-part']) {
    await go(addr);
    check(`an address naming no part (${addr}) says so, with the way to the map`, await run(`/No part called “no-such-part”/.test(document.getElementById('main').innerText) && !document.getElementById('canvas') && !!document.querySelector('#main a[href="#/map/root"]')`));
  }
  await go('#/map/ordering-online');
  check('an old link to a part\'s level, #/map/<id>, still opens it', await crumbs() === 'Whole system / Ordering online', await crumbs());
  // A part called like a tab keeps its own address under #/map/part/; #/map/files stays the Files tab.
  await run(`D.comps.files = {...D.comps['order-list'], parent: null, title: 'Files part', features: []}; UI.mapView = 'canvas'`);
  await go('#/map/part/files');
  check('a part called "files" opens at #/map/part/files', await crumbs() === 'Whole system / Files part', await crumbs());
  await go('#/map/files');
  check('…and #/map/files is still the Files tab', !!await run(`document.querySelector('.fsecs')`));
  await load();
  check('a part outside the level goes to its place on the map', await (async () => { await go('#/map/pages'); await click('.mappanel .mchip[data-chip="ordering-online"]'); await settle(); return await hash() === '#/map/root/ordering-online'; })(), await hash());

  // --- phone: a list first, the diagram on request ---
  await size(390, 844, true);
  await load();
  await go('#/map/ordering-online');
  check('phone: the level is a list of the parts', (await run(`[...document.querySelectorAll('.mcards .mct')].map(a => a.textContent)`)).join() === 'Order server,Card payments',
    JSON.stringify(await run(`[...document.querySelectorAll('.mcards .mct')].map(a => a.textContent)`)));
  // A judge: each card's "Uses… Used by…" made the list a wall of text. A card is its name and one line; its
  // connections open on a tap.
  check('…each card its name and one line, the parts it uses and is used by behind a tap', await run(`[...document.querySelectorAll('.mcards .mcardc')].every(p => p.closest('details.mcconn') && !p.closest('details').open)`)
    && /Uses[^]*Card payments/.test(await run(`document.querySelector('.mcards').textContent`)));
  check('…a count there says what it counts ("2 links"), never a bare number', await run(`[...document.querySelectorAll('.mcards .mcardc')].every(p => !/[a-z] \\d+(,|$)/i.test(p.innerText.replace(/\\u00a0/g, ' ')))`),
    JSON.stringify(await run(`[...document.querySelectorAll('.mcards .mcardc')].map(p => p.innerText)`)));
  const row = '.mcards .mcard:first-child';
  const href = await run(`document.querySelector('${row} .mct').getAttribute('href')`);
  const at = await centre(`${row} .mct`);
  await mouse('mouseMoved', ...at, { buttons: 0 });
  check('part rows highlight without underlining the title', await run(`getComputedStyle(document.querySelector('${row} .mct')).textDecorationLine === 'none'`));
  const level = await hash();
  await click(`${row} .mcconn summary`);
  check('Connections opens in place without following the part link', await hash() === level && await run(`document.querySelector('${row} .mcconn').open`));
  await click(`${row} p.soft`);
  check('the part description follows the same link as the row title', await hash() === href, await hash());
  await go(level);
  await click('[data-mapview="canvas"]');
  await settle();
  check('phone: Show map draws the level inside its frame, the toggle named the same both ways ("Show list", "Show map")', await run(`!document.body.innerText.includes('Show diagram')`) && await run(`!!document.querySelector('#canvas .mstage.placed') && document.documentElement.scrollWidth <= innerWidth`));
  check('phone: nothing is cut', (await run(cut)).length === 0, JSON.stringify(await run(cut)));
  // The owner found "Back to the map" under a part's details did nothing: it looked for a layout the page no longer has.
  const yWas = await run('scrollY');
  // This control belongs to a selected part's inspector, not the unselected level overview.
  await go('#/map/part/ordering-online/order-server');
  await run(`document.querySelector('[data-tomap]').scrollIntoView({block: 'center'})`); await settle();
  const backStartedBelow = await run(`document.querySelector('.mappanel').getBoundingClientRect().top < 0`);
  const backPressed = await click('[data-tomap]'); await settle();
  check('phone: "Back to the map" under the details brings the map back into view, below the top bar', backStartedBelow && backPressed &&
    await run(`(() => { const r = document.querySelector('.mappanel').getBoundingClientRect(), bar = document.querySelector('.topbar, header')?.getBoundingClientRect().bottom || 0; return r.top >= bar - 1 && r.top < innerHeight / 2; })()`),
    JSON.stringify([backStartedBelow, backPressed, await run(`document.querySelector('.mappanel').getBoundingClientRect().top`)]));
  await go(level);
  await run(`scrollTo(0, ${yWas})`); await settle();
  check('phone: the toolbar and zoom controls are 44 px, one height per row', oneHeight(await run(heights), 44), JSON.stringify(await run(heights)));
  // Touch, as on a phone: one finger drags the map, a tap selects a part (not proven by mouse events alone).
  await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 1 });
  const touch = async (type, x, y) => send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] });
  const empty = await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect(), boxes = [...document.querySelectorAll('#canvas .mbox')].map(b => b.getBoundingClientRect());
    for (let y = c.top + 20; y < c.bottom - 20; y += 16) for (let x = c.left + 20; x < c.right - 20; x += 16)
      if (!boxes.some(r => x >= r.left - 8 && x <= r.right + 8 && y >= r.top - 8 && y <= r.bottom + 8) && document.elementFromPoint(x, y)?.closest('#canvas')) return [x, y];
    return null; })()`);
  const camBefore = await transform();
  if (empty) { await touch('touchStart', ...empty); for (let i = 1; i <= 6; i++) await touch('touchMove', empty[0] + i * 10, empty[1] + i * 4); await touch('touchEnd'); await settle(); }
  check('phone: one finger drags the map', !!empty && await transform() !== camBefore, `${JSON.stringify(empty)} ${camBefore} → ${await transform()}`);
  const target = await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect();
    const b = [...document.querySelectorAll('#canvas .mbox:not(.sel)')].find(b => { const r = b.getBoundingClientRect(); return r.left > c.left && r.right < c.right && r.top > c.top && r.bottom < c.bottom; });
    if (!b) return null; const r = b.getBoundingClientRect(); return { id: b.dataset.part, x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  if (target) { await touch('touchStart', target.x, target.y); await touch('touchEnd'); await settle(); }
  check('phone: a tap selects a part', !!target && await selected() === target.id, `${JSON.stringify(target)} → ${await selected()}`);
  // A tap must expose the summary and first action (not just a title at the foot of the screen).
  // Returning keeps the selected box and transform; short graphs that fit may share the screen.
  const selectedCamera = await transform();
  check('phone: selection shows actionable details above the dock', await run(`(() => {
    const bar = document.querySelector('.top').getBoundingClientRect().top, p = document.getElementById('compdetail'),
      t = p.querySelector('#ct').getBoundingClientRect(),
      m = p.querySelector('.mdo').getBoundingClientRect(),
      a = (p.querySelector('[data-open]') || p.querySelector('.part-file-link') || p.querySelector('[data-tomap]')).getBoundingClientRect();
    return t.top >= 0 && m.bottom <= bar && a.bottom <= bar && a.height >= 44;
  })()`), await run(`document.getElementById('compdetail').innerText.slice(0,100)`));
  await click('[data-tomap]');
  check('phone: Map returns to the selected box without moving its camera', await selected() === target?.id && await transform() === selectedCamera
    && await run(`document.activeElement === document.querySelector('#canvas .mbox.sel')`));
  await send('Emulation.setTouchEmulationEnabled', { enabled: false });
  for (const sel of ['card-payments', 'order-pages']) {
    await run(`UI.cam = {}`); await go(`#/map/part/ordering-online/${sel}`);
    check(`phone: a level opened at a part (${sel}) shows that part whole on the map`, await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect(), b = document.querySelector('#canvas .mbox.sel')?.getBoundingClientRect();
      return !!b && b.top >= c.top - 1 && b.bottom <= c.bottom + 1 && b.left >= c.left - 1 && b.right <= c.right + 1; })()`),
      await run(`JSON.stringify([document.getElementById('canvas').getBoundingClientRect(), document.querySelector('#canvas .mbox.sel')?.getBoundingClientRect()])`));
  }

  // (After the touch checks: Enter on a button made this headless Chrome stop answering later touch events.)
  await size(1440, 900);
  await load();
  // --- Files tab: the areas closed, one open at a time; the filter opens what matched; a part's address opens at it ---
  await go('#/map/files');
  const rows = () => run(`[...document.querySelectorAll('.fsecs li[data-find]')].filter(li => !li.hidden && li.offsetParent).map(li => li.innerText.split('\\n')[0])`);
  const openAreas = () => run(`[...document.querySelectorAll('.fsecs .fsec')].filter(s => !s.querySelector('.fbody').hidden).map(s => s.dataset.area)`);
  check('Files: the areas start closed, each with its name, one line and how many files', await run(`(() => { const secs = [...document.querySelectorAll('.fsecs .fsec')];
    return secs.length > 2 && [...document.querySelectorAll('.fsecs li[data-find]')].every(li => !li.offsetParent)
      && secs.every(s => /\\d+ files?/.test(s.querySelector('.panel-h').textContent) && !!s.querySelector('.panel-h .fsec-sum') && !!s.querySelector('.panel-h [aria-expanded="false"]')); })()`),
    JSON.stringify(await openAreas()));
  await click('.fsec[data-area="pages"] [data-farea]');
  check('…a click opens one, its heading staying in view while its parts scroll by', JSON.stringify(await openAreas()) === '["pages"]'
    && await run(`getComputedStyle(document.querySelector('.fsec[data-area="pages"] .panel-h')).position`) === 'sticky', JSON.stringify(await openAreas()));
  // An open area lists its parts closed, each with its name and how many files; one part opens at a time.
  const openParts = () => run(`[...document.querySelectorAll('.fsecs .fpart')].filter(p => p.offsetParent && p.querySelector('.fpart-b') && !p.querySelector('.fpart-b').hidden).map(p => p.id)`);
  check('…its parts listed closed, each with its name and how many files', JSON.stringify(await openParts()) === '[]'
    && await run(`(() => { const ps = [...document.querySelectorAll('.fsec[data-area="pages"] .fpart')]; return ps.length === 2 && ps.every(p => /\\d+ files?/.test(p.querySelector('.fcount')?.textContent || '') && p.querySelector('[data-fpart][aria-expanded="false"]')); })()`),
    JSON.stringify(await openParts()));
  await click('#files-order-pages [data-fpart]');
  check('…a part opens to its files', JSON.stringify(await openParts()) === '["files-order-pages"]' && (await rows()).length > 0, JSON.stringify(await openParts()));
  await run(`document.querySelector('#files-order-list [data-fpart]').scrollIntoView({block: 'center'})`);
  await click('#files-order-list [data-fpart]');
  check('…and opening another part closes it', JSON.stringify(await openParts()) === '["files-order-list"]', JSON.stringify(await openParts()));
  check('Files: every part\'s count in one format ("20 files", "20 files · 4 not described")', await run(`[...document.querySelectorAll('.fsecs .fcount')].every(c => /^\\d+ files?( · \\d+ not described)?$/.test(c.textContent))`),
    JSON.stringify(await run(`[...new Set([...document.querySelectorAll('.fsecs .fcount')].map(c => c.textContent.replace(/\\d+/g, 'n')))]`)));
  // One disclosure marker everywhere: the chevron the app's other disclosures use, on the areas and parts here too.
  const chevron = sel => run(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return 'missing'; const b = getComputedStyle(e, '::before');
    return b.borderBottomStyle === 'solid' && b.borderRightStyle === 'solid' && b.content === '""' ? 'chevron' : b.content; })()`);
  check('…areas and parts open with the app\'s one disclosure marker', await chevron('.fsec-t') === 'chevron' && await chevron('.fsecs [data-fpart]') === 'chevron',
    `${await chevron('.fsec-t')} · ${await chevron('.fsecs [data-fpart]')}`);
  await run(`document.querySelector('.fsec[data-area="ordering-online"] [data-farea]').focus()`);
  await key('Enter', 'Enter', 13);
  check('…and opening another, by keyboard, closes it', JSON.stringify(await openAreas()) === '["ordering-online"]'
    && await run(`document.querySelector('.fsec[data-area="ordering-online"] [data-farea]').getAttribute('aria-expanded')`) === 'true', JSON.stringify(await openAreas()));
  await click('#files-order-server [data-fpart]');
  check('…each part says how many files it has and how many are described', await run(`[...document.querySelectorAll('.fsecs .fpart[id]')].every(p => /\\d+ files?( · \\d+ described)?/.test(p.querySelector('.fcount')?.textContent || ''))`));
  check('…counting the described files: said only when some aren’t ("all described" everywhere was noise)', (await run(`document.querySelector('#files-order-pages .fcount').textContent`)) === '20 files', await run(`document.querySelector('#files-order-pages .fcount').textContent`));
  check('…a folder\'s words on its heading, its pictures quietly "not code"', await run(`(() => { const g = [...document.querySelectorAll('#files-order-pages .fgroup')].find(g => g.querySelector('.fdir').textContent.includes('cakes'));
    return g.querySelector('.fdir').textContent.includes('a picture of each cake') && [...g.querySelectorAll('li .fr')].every(f => f.textContent === 'Not code, no description needed'); })()`));
  // A folder inside the described one (given here in the page's data): its heading doesn't say the words again.
  check('…and not again on a folder inside it', await run(`(() => { const c = D.comps['order-pages'], fs = ['shop/static/cakes/seasonal/stollen.svg', 'shop/static/cakes/seasonal/tart.svg'];
    fs.forEach(f => { c.files.push(f); c.covered[f] = 'shop/static/cakes/'; }); render(true);
    const heads = [...document.querySelectorAll('#files-order-pages .fdir')].filter(h => h.textContent.includes('cakes')).map(h => h.textContent);
    fs.forEach(f => { c.files.pop(); delete c.covered[f]; }); render(true);
    return heads.length === 2 && heads.filter(h => h.includes('a picture of each cake')).length === 1; })()`));
  check('…rows breathe (12 px or more) and what each file does starts on one line down the page', await run(`(() => { const rows = [...document.querySelectorAll('.fsecs .frow')].filter(r => r.offsetParent);
    const lefts = new Set(rows.map(r => r.querySelector('.fr')).filter(Boolean).map(f => Math.round(f.getBoundingClientRect().left)));
    return rows.every(r => parseFloat(getComputedStyle(r).paddingTop) >= 12) && lefts.size === 1; })()`));
  check('…described files first in each folder', await run(`[...document.querySelectorAll('.fsecs .flist')].every(l => { const d = [...l.children].map(li => !li.querySelector('.fr.muted')); return d.every((x, i) => !i || !x || d[i - 1]); })`));
  check('the Files tab lists files by part with what each is for', (await run(`document.querySelector('.fsecs').textContent`)).includes('loads the day\'s orders for the list'));
  // An owner's review: folder headings each holding one file, and the same folder start said on every heading.
  check('…as a compact tree: the files\' common folder said once at the top, a folder of one file one row ("templates/orders.html")', await run(`(() => { const p = document.querySelector('#files-order-list .fpart-b');
    const heads = [...p.querySelectorAll('.fdir')].map(h => h.innerText.trim()), rows = [...p.querySelectorAll('li .fn')].map(n => n.textContent);
    return JSON.stringify(heads) === '["shop/"]' && JSON.stringify(rows) === '["admin.py","templates/orders.html"]'; })()`),
    await run(`document.querySelector('#files-order-list .fpart-b')?.innerText`));
  // A coordinator's review: under a part's common folder (a heading) came one of its own subfolders at the same level,
  // inside it but reading as beside it. With more than one folder the common start is a quiet line, not a heading, and
  // every heading, read after it, names its own folder in full; with one, the heading is the whole path.
  const tree = `[...document.querySelectorAll('.fsecs .fpart, #mfiles')].filter(l => l.querySelector('.fdir')).map(l => {
    const cap = l.querySelector(':scope .fpre'), heads = [...l.querySelectorAll('.fdir')], start = cap ? cap.querySelector('.mono').textContent : '';
    const pathOf = h => h.querySelector('.fpath') ? (h.querySelector('.fpath').title || h.querySelector('.fpath').textContent) : null;
    return {cap: start, ok: (!cap || heads.every(h => cap.compareDocumentPosition(h) & 4)) && !l.querySelector('.fdir .fpre')
      && heads.every(h => pathOf(h) === null || (start + pathOf(h) === h.dataset.dir + '/' || pathOf(h) === h.dataset.dir + '/'))
      && (heads.length < 2 || !!cap || heads.every(h => pathOf(h) === null || pathOf(h) === h.dataset.dir + '/')), heads: heads.map(h => h.firstElementChild.textContent)}; })`;
  const orderPages = await run(`${tree}.find(t => t.heads.includes('static/cakes/'))`);
  check('…its levels unambiguous: the common folder a quiet line above the headings ("in shop/"), each heading after it naming its own folder', !!orderPages && orderPages.ok && orderPages.cap === 'shop/'
    && JSON.stringify(orderPages.heads) === '["static/","static/cakes/","templates/"]' && (await run(tree)).every(t => t.ok), JSON.stringify(await run(tree)));
  // "5 parts inside" beside a bare "44" read as two kinds of count, one without its unit.
  check('…an area\'s counts: one sentence with each unit ("3 parts · 22 files"), or a badge alone, its unit in its tooltip', await run(`[...document.querySelectorAll('.fsecs .fsec-c, .fsecs .fgrp-h .fcount')].every(c => {
    const badges = [...c.querySelectorAll('.cnt')], rest = [...c.childNodes].filter(n => !(n.nodeType === 1 && n.matches('.cnt'))).map(n => n.textContent).join('');
    return badges.length ? badges.length === 1 && !/\\d/.test(rest) && /^\\d+ \\w/.test(badges[0].title) : /\\d/.test(rest) && (rest.match(/\\d+/g) || []).length === (rest.match(/\\d+ (parts?|files?)\\b/g) || []).length; })`),
    JSON.stringify(await run(`[...document.querySelectorAll('.fsecs .fsec-c, .fsecs .fgrp-h .fcount')].map(c => c.innerHTML)`)));
  // Every file of the sample has a part (its `lae check` is clean), so a file added since the map was drawn stands in.
  // One step, so the app's own refresh can't replace the state in between.
  const none = await run(`(() => { D.mapFiles = {unmapped: ['notes/scratch.py'], unmappedN: 1}; render(true);
    document.querySelector('.fsec[data-area="none"] [data-farea]').click(); return document.getElementById('files-none')?.innerText || ''; })()`);
  check('…and the files on no part, said plainly', none.includes('scratch.py') && none.includes('Not in any part'), none);
  await run(`document.getElementById('filefind').focus()`);
  await send('Input.insertText', { text: 'database' }); await sleep(200);
  // A judge: the filter opened the tree at every match. Its matches are rows of their own, each its path, where it
  // belongs and what it does.
  const hits = () => run(`[...document.querySelectorAll('#fresults li')].map(li => li.querySelector('.t').textContent)`);
  // Ranked: a file whose name has the words before one whose description or folder has them (a review found test
  // files first).
  await run(`(() => { const q = document.getElementById('filefind'); q.value = 'order'; q.dispatchEvent(new Event('input')); })()`);
  check('the filter ranks a file whose name has the words first, then what it does, then its folder', await run(`(() => { const r = [...document.querySelectorAll('#fresults li .t')].map(t => t.textContent),
    named = r.map(x => x.slice(x.lastIndexOf('/') + 1).includes('order')), k = named.indexOf(false); return r.length > 2 && named[0] && (k === -1 || named.slice(k).every(x => !x)); })()`),
    await run(`[...document.querySelectorAll('#fresults li .t')].map(t => t.textContent).join(' | ')`));
  await run(`(() => { const q = document.getElementById('filefind'); q.value = 'database'; q.dispatchEvent(new Event('input')); })()`);
  check('the filter finds a file by what it does, as a row of its own: its path, its area and part, what it does', JSON.stringify(await hits()) === JSON.stringify(['shop/db.py'])
    && await run(`(() => { const li = document.querySelector('#fresults li'); return !!li.querySelector('a.file-map[href$="/saved-orders"]') && /Saved orders/.test(li.querySelector('.soft').textContent); })()`),
    await run(`document.getElementById('fresults').innerHTML.slice(0, 400)`));
  // An audit found an area's whole count of files beside an area's one match.
  check('…the tree out of the way while it filters, and the count says how many match', await run(`document.querySelector('.fsecs').hidden && /^1 of \\d+ files$/.test(document.getElementById('filecount').textContent)`), await run(`document.getElementById('filecount').textContent`));
  check('…and every area\'s count, without a filter, one sentence with its units', await run(`[...document.querySelectorAll('.fsecs .fsec-c')].every(c => /^(\\d+ parts? · )?\\d+ files?$/.test(c.textContent.trim()))`),
    JSON.stringify(await run(`[...document.querySelectorAll('.fsecs .fsec-c')].map(c => c.textContent)`)));
  check('…marking what matched', await run(`!!document.querySelector('#fresults li mark')`));
  await run(`(() => { const q = document.getElementById('filefind'); q.value = ''; q.dispatchEvent(new Event('input')); })()`);
  await send('Input.insertText', { text: 'orders.html' }); await sleep(200);
  check('…and by its name', JSON.stringify(await hits()) === JSON.stringify(['shop/templates/orders.html']), JSON.stringify(await hits()));
  // A usability review: the search wasn't in the address, so Back lost it.
  check('…the search in the address', await hash() === '#/map/files/find/orders.html', await hash());
  await run(`Object.defineProperty(navigator.clipboard, 'writeText', {configurable:true, value: async path => { window.filePathCopied = path; }})`);
  const fileRowHeight = await run(`document.querySelector('#fresults li').getBoundingClientRect().height`);
  await click('#fresults button.frow');
  check('clicking the file copies its exact path without expanding the row or leaving Files', await run(`window.filePathCopied === 'shop/templates/orders.html'
    && document.querySelector('#fresults li').getBoundingClientRect().height === ${fileRowHeight}
    && location.hash === '#/map/files/find/orders.html'`));
  await run(`delete navigator.clipboard.writeText`);
  await click('#fresults a.file-map');
  await settle();
  check('a file opens its part on the map', await hash() === '#/map/part/pages/order-list' && await selected() === 'order-list', `${await hash()} ${await selected()}`);
  await run(`UI.fileQ = ''`);
  await run(`D.mapFiles.unmapped.push('archive/db.py')`);
  // Search everything (a usability review: "/challenge" found nothing; files and check steps weren't searched; it
  // waited for Enter while the other boxes were live). It searches as you type, ignoring a leading "/".
  const step = await run(`allReqs().find(r => r.check?.length).check[0].split(' ').slice(0, 3).join(' ')`);
  for (const [typed, group, want] of [['/db.py', 'Files', 'shop/db.py'], [step, 'Check steps', null]]) {
    await run(`(g => { g.focus(); g.value = ${JSON.stringify(typed)}; g.dispatchEvent(new Event('input', {bubbles: true})); })(document.getElementById('gq'))`);
    for (let i = 0; i < 40 && !(await hash()).startsWith('#/search/' + encodeURIComponent(typed)); i++) await sleep(100);
    await sleep(200);
    check(`Search everything, as you type "${typed}", finds it under ${group}, the box keeping its focus`, (await hash()).startsWith('#/search/') && await run(`document.activeElement.id`) === 'gq'
      && await run(`(() => { const s = [...document.querySelectorAll('.sgroup')].find(g => g.querySelector('h2').firstChild.textContent.trim() === ${JSON.stringify(group)}); return !!s && (${JSON.stringify(want)} === null || [...s.querySelectorAll('.t')].some(t => t.textContent === ${JSON.stringify(want)})); })()`),
      await run(`location.hash + ' · ' + [...document.querySelectorAll('.sgroup h2')].map(h => h.textContent).join(', ')`));
    if (want) {
      await click(`#main a[href="#/map/files/open/${encodeURIComponent(want)}"]`);
      await settle();
      check('global search opens the exact file when two files share its name', JSON.stringify(await hits()) === JSON.stringify([want])
        && await run(`document.querySelector('#fresults button[data-copypath]')?.dataset.copypath`) === want);
    }
  }
  await run(`document.getElementById('gq').value = ''; document.getElementById('gq').blur()`);
  await go('#/map/files/order-pages');
  check('a part\'s address in Files opens its area at that part, the part open', JSON.stringify(await openAreas()) === '["pages"]' && JSON.stringify(await openParts()) === '["files-order-pages"]'
    && await run(`(() => { const r = document.getElementById('files-order-pages').getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight / 2; })()`),
    `${JSON.stringify(await openAreas())} ${await run(`document.getElementById('files-order-pages').getBoundingClientRect().top`)}`);


  }
  // --- a large map: 79 parts, about 320 connections ---
  if (large) {
    await size(1440, 900);
    const t0 = Date.now();
    await load(large);
    console.log(`INFO the large map's page was ready in ${Date.now() - t0} ms`);
    for (const [scope, what] of [['root', 'the whole system'], ['classes', 'a busy area'], ['class-running', 'a dense part']]) {
      await go(`#/map/${scope}`);
      await click('[data-fit]');
      const z = await zoom(), small = await run(smallest);
      check(`large map, ${what}: every box shows at 85 % or more, no text under 11 px`, (await run(allInView)).length === 0 && z >= 0.85 && small >= 11, `${await run(allInView)} at ${z} · ${small} px`);
      check(`large map, ${what}: the panel ends inside the window, its toolbar one row`, await run(fits));
      check(`large map, ${what}: nothing is cut or overlapping`, !(await run(cut)).length && !(await run(overlaps)).length, JSON.stringify([await run(cut), await run(overlaps)]));
    }
    // With wider fonts (a CI run on Linux found a dense part's toolbar wrapping), forced here with a wide one: still one
    // toolbar row, and the panel still ends inside the window.
    await run(`document.head.insertAdjacentHTML('beforeend', '<style id="widefont">*{font-family:"DejaVu Sans",Verdana,sans-serif!important}</style>')`);
    for (const [scope, what] of [['root', 'the whole system'], ['classes', 'a busy area'], ['class-running', 'a dense part']]) {
      await go(`#/map/${scope}`);
      check(`large map, wider fonts, ${what}: the panel ends inside the window, its toolbar one row`, await run(fits),
        await run(`JSON.stringify([document.querySelector('.maptool').getBoundingClientRect().height, document.querySelector('.mappanel').getBoundingClientRect().bottom, innerHeight])`));
    }
    await run(`document.getElementById('widefont').remove()`);
    // Find a part: part of a name goes to that part; a name nothing has says so and stays said until the text changes.
    await go('#/map/root');
    await run(`document.getElementById('findpart').focus()`);
    await send('Input.insertText', { text: 'testing' }); await sleep(200);
    check('large map: Find a part suggests parts in the app\'s own list, not the browser\'s', await run(`(() => { const i = document.getElementById('findpart'), l = document.getElementById(i.getAttribute('aria-controls'));
      return !i.hasAttribute('list') && !document.querySelector('datalist') && i.getAttribute('role') === 'combobox' && i.getAttribute('aria-expanded') === 'true' && !!l && l.getAttribute('role') === 'listbox' && !!l.offsetParent
        && [...l.querySelectorAll('[role=option]')].some(o => o.textContent.includes('Testing and docs')); })()`), await run(`document.querySelector('.findwrap')?.outerHTML.slice(0, 400)`));
    await key('ArrowDown', 'ArrowDown', 40);
    check('…the arrow keys move through it', await run(`(() => { const a = document.getElementById('findpart').getAttribute('aria-activedescendant'); return !!a && document.getElementById(a)?.getAttribute('aria-selected') === 'true'; })()`));
    await key('Enter', 'Enter', 13);
    check('large map: Find a part goes to a part from part of its name', (await hash()).endsWith('/testing-and-docs'), await hash());
    // A deep level's breadcrumb is never cut: a long one wraps.
    await run(`D.comps['messaging-and-grading-links'].title = 'Messaging and grading links for every class and term'`);
    await go('#/map/part/messaging-and-grading-links');
    check('large map: a deep level\'s long breadcrumb shows whole, wrapping rather than cut', await run(`(() => { const c = document.querySelector('.crumbs'), t = document.querySelector('.maptool').getBoundingClientRect();
      return c.innerText.includes('for every class and term') && c.scrollWidth <= c.clientWidth + 1 && c.getBoundingClientRect().right <= t.right; })()`),
      await run(`(() => { const c = document.querySelector('.crumbs'); return [c.scrollWidth, c.clientWidth, getComputedStyle(c).overflow]; })()`));
    await run(`D.comps['messaging-and-grading-links'].title = 'Messaging and grading links'`);
    await go('#/map/root');
    await run(`document.getElementById('findpart').focus()`);
    await send('Input.insertText', { text: 'no such thing' }); await key('Enter', 'Enter', 13);
    const findMsg = () => run(`(() => { const m = document.getElementById('findpart-msg'); return m && !m.hidden ? m.textContent : ''; })()`);
    check('…and a name no part has is said under the box in the app\'s words, not the browser\'s bubble', (await findMsg()).startsWith('No part called')
      && await run(`document.getElementById('findpart').validationMessage`) === '', await findMsg());
    await go('#/map/root');
    const band = key => run(`[...document.querySelectorAll('#canvas .mbox.${key}')].map(b => b.dataset.part)`);
    const shared = await band('shared');
    check('large map: the parts nearly everything uses sit in a row of their own', shared.includes('data-and-settings') && shared.includes('messaging-service'), JSON.stringify(shared));
    check('…and the testing area in the support row', JSON.stringify(await band('support')) === JSON.stringify(['testing-and-docs']));
    // Drawn lines join parts of the same group only: none runs to the rows from the graph above them.
    check('…and of the connections into those rows, only the selected part\'s are drawn (quietly)', await run(`[...document.querySelectorAll('#canvas .medge')].filter(p => getComputedStyle(p).display !== 'none')
      .every(p => { const g = id => document.querySelector('#canvas .mbox[data-part="' + id + '"]').classList; const sel = UI.mapSel.root;
        return p.classList.contains('reach') ? p.dataset.a === sel || p.dataset.b === sel : ['core', 'shared', 'support'].some(k => g(p.dataset.a).contains(k) && g(p.dataset.b).contains(k)); })`));
    // The whole system can't be drawn at 85 % here: focus mode. It opens on the graph's part with the most connections,
    // draws that part's lines to the graph's other parts and no others, and says what to do in one short line.
    check('large map: the whole system is in focus mode, with no hint over the canvas while a part is selected, nothing faded',
      await run(`document.getElementById('canvas').classList.contains('focus')`) && !(await run(`[...document.querySelectorAll('#canvas .mband-t')].map(t => t.textContent).join()`)).includes('Select a part')
      && await run(`document.querySelectorAll('#canvas .mbox.dim').length`) === 0, await run(`[...document.querySelectorAll('#canvas .mband-t')].map(t => t.textContent).join()`));
    // Every box of the whole system on one grid of columns, each line of boxes starting at the left.
    check('…all its boxes on the graph\'s columns, left-aligned', await run(`(() => { const xs = [...document.querySelectorAll('#canvas .mbox')].map(b => Math.round(b.getBoundingClientRect().left));
      const cols = new Set([...document.querySelectorAll('#canvas .mbox.core')].map(b => Math.round(b.getBoundingClientRect().left)));
      return xs.every(x => cols.has(x)) && Math.min(...xs) === Math.min(...cols); })()`));
    const most = await run(`(() => { const G = scopeGraph('root'), n = id => G.edges.filter(e => !e.out && (e.from === id || e.to === id)).reduce((k, e) => k + e.under.length, 0);
      return G.core.filter(id => D.comps[id].role !== 'service').sort((a, b) => n(b) - n(a))[0]; })()`);
    // A judge: at rest the map was boxes with blank gaps. With nothing chosen every line is drawn, faintly.
    check('…and opens with no part chosen, every line of its graph drawn faintly', !await selected() && await run(`(() => { const ls = [...document.querySelectorAll('#canvas .medge')]; return ls.length > 0 && ls.every(l => l.classList.contains('idle') && +getComputedStyle(l).opacity < 0.5); })()`),
      `${await selected()} · ${await run(`document.querySelectorAll('#canvas .medge').length`)} lines`);
    await click(`#canvas .mbox[data-part="${most}"]`);
    // Each line drawn: one of the selected part's, between the two boxes it joins (its ends on their edges).
    const fanned = () => run(`(() => { const cv = document.getElementById('canvas'), G = scopeGraph('root'), sel = UI.mapSel.root;
      const want = G.lines.filter(e => (e.from === sel || e.to === sel) && G.band(e.from) === 'core' && G.band(e.to) === 'core').length;
      const near = (pt, id) => { const r = document.querySelector('#canvas .mbox[data-part="' + id + '"]').getBoundingClientRect();
        return pt.x >= r.left - 3 && pt.x <= r.right + 3 && pt.y >= r.top - 3 && pt.y <= r.bottom + 3; };
      // Thin and in the muted colour of a drawn level's lines: 1.5 to 2 px at 100 %.
      const probe = document.createElement('span'); probe.style.color = 'var(--ink3)'; document.body.append(probe);
      const muted = getComputedStyle(probe).color; probe.remove();
      const lines = [...cv.querySelectorAll('.medge:not(.reach)')].filter(p => getComputedStyle(p).display !== 'none').map(p => {
        const m = p.getScreenCTM(), a = p.getPointAtLength(0).matrixTransform(m), b = p.getPointAtLength(p.getTotalLength()).matrixTransform(m);
        const st = getComputedStyle(p), w = parseFloat(st.strokeWidth);
        return (p.dataset.a === sel || p.dataset.b === sel) && st.stroke === muted && w >= 1.5 && w <= 2 && near(a, p.dataset.a) && near(b, p.dataset.b); });
      return {sel, want, drawn: lines.length, good: lines.filter(Boolean).length}; })()`);
    let f = await fanned();
    check('…drawing all its lines to the graph\'s other parts, end to end, thin and muted, and no others', f.want > 0 && f.drawn === f.want && f.good === f.want, JSON.stringify(f));
    const other = await run(`(() => { const G = scopeGraph('root'); return G.core.find(id => id !== UI.mapSel.root && G.lines.some(e => (e.from === id || e.to === id) && G.band(e.from) === 'core' && G.band(e.to) === 'core')); })()`);
    await click(`#canvas .mbox[data-part="${other}"]`);
    f = await fanned();
    check('…and selecting another part draws its lines instead', f.sel === other && f.drawn === f.want && f.good === f.want, JSON.stringify(f));
    // Its lines to the parts in the rows under the graph (or, for a part in a row, to the graph's parts) are drawn too,
    // quietly: dashed, end to end, one to each part it connects to.
    const reach = () => run(`(() => { const G = scopeGraph('root'), sel = UI.mapSel.root, core = id => G.band(id) === 'core';
      const want = new Set(G.edges.filter(e => !e.out && (e.from === sel || e.to === sel)).map(e => e.from === sel ? e.to : e.from).filter(o => !(core(o) && core(sel))));
      const near = (pt, id) => { const r = document.querySelector('#canvas .mbox[data-part="' + id + '"]').getBoundingClientRect(); return pt.x >= r.left - 3 && pt.x <= r.right + 3 && pt.y >= r.top - 3 && pt.y <= r.bottom + 3; };
      const lines = [...document.querySelectorAll('#canvas .medge.reach')].filter(p => getComputedStyle(p).display !== 'none');
      const good = lines.filter(p => { const m = p.getScreenCTM(), a = p.getPointAtLength(0).matrixTransform(m), b = p.getPointAtLength(p.getTotalLength()).matrixTransform(m);
        return near(a, p.dataset.a) && near(b, p.dataset.b) && (p.dataset.a === sel || p.dataset.b === sel) && getComputedStyle(p).strokeDasharray !== 'none'; });
      const to = new Set(lines.map(p => p.dataset.a === sel ? p.dataset.b : p.dataset.a));
      return {sel, want: want.size, drawn: lines.length, good: good.length, all: [...want].every(o => to.has(o))}; })()`);
    let r = await reach();
    check('…and its lines to the parts in the rows below, quietly (dashed), end to end', r.want > 0 && r.drawn === r.want && r.good === r.want && r.all, JSON.stringify(r));
    await run(`selectNode('data-and-settings')`); await sleep(200);
    r = await reach();
    check('…and a part in a row, selected, gets its lines to the graph\'s parts the same way', r.sel === 'data-and-settings' && r.want > 0 && r.drawn === r.want && r.good === r.want && r.all, JSON.stringify(r));
    await run(`selectNode(${JSON.stringify(other)})`); await sleep(200);
    check('…tagging the parts it connects to quietly, inside their boxes', await run(`[...document.querySelectorAll('#canvas .mtag')].every(t => { const b = t.closest('.mbox').getBoundingClientRect(), r = t.getBoundingClientRect();
      return r.top >= b.top && r.bottom <= b.bottom && getComputedStyle(t).backgroundColor !== getComputedStyle(document.documentElement).getPropertyValue('--accent'); })`));
    // The details' connections: one row per part in one format, the six most-linked, then "Show all" opening the
    // rest in place, the order kept, and "Show fewer" folding them again. Only one or two more: all of them show.
    const rowsOf = `(id => new Set(scopeGraph('root').edges.filter(e => e.from === id || e.to === id).map(e => e.from === id ? e.to : e.from)).size)`;
    const few = await run(`children('root').find(id => [7, 8].includes(${rowsOf}(id)))`), busiest = await run(`children('root').sort((a, b) => ${rowsOf}(b) - ${rowsOf}(a))[0]`);
    if (few) { await go(`#/map/root/${few}`);
      check('large map: a part with only one or two connections past six shows them all, with no button', await run(`document.querySelectorAll('#compdetail .conns:not(.thru) > li').length === [...document.querySelectorAll('#compdetail .conns:not(.thru) > li')].filter(li => li.offsetParent).length && !document.querySelector('#compdetail [data-allconns]')`)); }
    await go('#/map/root/classes');
    check('large map: a part used both ways is one row, "both ways", that lists its links each way inside', await run(`(() => { const me = D.comps.classes.title, both = [...document.querySelectorAll('#compdetail .conns:not(.thru) > li')].find(li => li.querySelector('.cway').textContent.startsWith('both ways'));
      const other = both?.querySelector('.cname').textContent, lines = [...(both?.querySelectorAll('ul li') || [])].map(l => l.textContent);
      return !!both && lines.length >= 2 && !lines.some(l => /[→←⇄]/.test(l)) && !!me && !!other; })()`),
      await run(`[...document.querySelectorAll('#compdetail .conns:not(.thru) > li')].map(li => li.querySelector('summary').textContent).join(' | ')`));
    await go(`#/map/root/${busiest}`);
    const conns = () => run(`[...document.querySelectorAll('#compdetail .conns:not(.thru) > li')].filter(li => li.offsetParent).map(li => li.querySelector('summary').textContent.trim())`);
    const shortList = await conns(), heading = await run(`document.querySelector('#compdetail .conns:not(.thru)').closest('section').querySelector('h3 .cnt')?.textContent`);
    const allBtn = () => run(`document.querySelector('#compdetail button[data-allconns]')?.textContent.trim()`);
    check('large map: connections: one row per part in one format, the six most-linked, then "Show all"', shortList.length === 6 && shortList.every(t => /^.+(uses|used by|both ways) · \d+ links?$/.test(t.replace(/\s+/g, ' ')) && !/[→←⇄]/.test(t))
      && await allBtn() === 'Show all', JSON.stringify([shortList, heading, await allBtn()]));
    await run(`document.querySelector('#compdetail button[data-allconns]').focus()`);
    await key('Enter', 'Enter', 13);
    const longList = await conns(), names = longList.map(t => t.replace(/\s*(uses|used by|both ways) · \d+ links?$/, ''));
    check('…"Show all" (by keyboard) shows the rest in place, the order kept, each part once, as many as the heading says', longList.length === parseInt(heading) && JSON.stringify(longList.slice(0, 6)) === JSON.stringify(shortList)
      && new Set(names).size === names.length && await run(`document.querySelector('#compdetail button[data-allconns]').getAttribute('aria-expanded')`) === 'true', JSON.stringify(longList));
    // (A row says how many links in words now, under its name: no count beside it to keep apart.)
    const chev = await run(`(() => { const st = document.createElement('style'); st.textContent = '.t-nomark::before{content:none!important}'; document.head.append(st);
      const out = [...document.querySelectorAll('#compdetail .conns:not(.thru) summary, #compdetail details.authored > summary')].filter(el => !el.parentElement.open).map(el => { const b = getComputedStyle(el, '::before'), s = document.createElement('span');
        for (const k of b) if (k !== 'content') s.style.setProperty(k, b.getPropertyValue(k)); el.classList.add('t-nomark'); el.prepend(s); const c = s.getBoundingClientRect();
        const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let t; while ((t = w.nextNode()) && !t.textContent.trim());
        const p = document.createElement('span'); p.style.cssText = 'display:inline-block;width:0;height:1cap;vertical-align:baseline'; t.parentNode.insertBefore(p, t);
        const g = p.getBoundingClientRect(); p.remove(); s.remove(); el.classList.remove('t-nomark'); return Math.round((c.top + c.height / 2 - g.top - g.height / 2) * 10) / 10; });
      st.remove(); return out.every(x => Math.abs(x) <= 2) ? 'ok' : JSON.stringify(out.slice(0, 8)); })()`);
    check('…each row\'s chevron on the centre of its words\' first line, like the other disclosures (2 px or less)', chev === 'ok', chev);
    // (How many links is said in words under the row's name; nothing to keep on one line beside it.)
    check('…its button now "Show fewer"', await allBtn() === 'Show fewer', await allBtn());
    await key('Enter', 'Enter', 13);
    check('…which folds them again', (await conns()).length === 6 && await allBtn() === 'Show all', JSON.stringify([await conns(), await allBtn()]));
    // "Show all" lines up with the column above it; a row's name isn't underlined under the mouse (the row opens).
    const lean = await run(`(() => { const b = document.querySelector('#compdetail button[data-allconns]'), ul = document.querySelector('#compdetail .conns:not(.thru)');
      const r = document.createRange(); r.selectNodeContents(b); const t = r.getClientRects()[0], s = getComputedStyle(ul);
      return Math.round(t.left - (ul.getBoundingClientRect().left + parseFloat(s.paddingLeft) + parseFloat(s.borderLeftWidth))); })()`);
    check('…its "Show all" lined up with the list above it (2 px or less)', Math.abs(lean) <= 2, lean + 'px');
    const nameAt = await centre('#compdetail .conns:not(.thru) .cname');
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: nameAt[0], y: nameAt[1] }); await sleep(120);
    check('…and a row\'s name isn\'t underlined under the mouse: the row opens, its link is inside', await run(`getComputedStyle(document.querySelector('#compdetail .conns:not(.thru) .cname')).textDecorationLine === 'none'`));
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 5, y: 5 });
    const short = await run(`children('root').find(id => { const n = ${rowsOf}(id); return n > 1 && n <= 6; })`);
    await go(`#/map/root/${short}`);
    check('large map: the Connections heading always says how many, also when all are shown', await run(`(() => { const h = document.querySelector('#compdetail .conns:not(.thru)').closest('section').querySelector('h3 .cnt');
      return !!h && parseInt(h.textContent) === document.querySelectorAll('#compdetail .conns:not(.thru) > li').length; })()`));
    // An outside service reached through a part in another area: its details list each part that reaches it that way
    // once, a row that opens to what it goes through ("Classes", with "through 3 parts" at its right), never the same phrase row after
    // row; and its box, its details and the list view say "Used by" the same way: the parts that use it directly, then
    // how many more through them.
    const svc = await run(`(() => { const G = scopeGraph('root'); return G.members.filter(m => D.comps[m].role === 'service' && G.through(m).length).sort((a, b) => G.through(b).length - G.through(a).length)[0]; })()`);
    const who = await run(`(() => { const G = scopeGraph('root'), id = ${JSON.stringify(svc)}; return {direct: new Set(G.edges.filter(e => !e.out && e.to === id).map(e => e.from)).size, by: new Set(G.through(id).map(t => t.by)).size}; })()`);
    await go(`#/map/root/${svc}`);
    const via = await run(`(() => { const s = [...document.querySelectorAll('#compdetail h3')].find(h => /^Reached through/.test(h.textContent))?.closest('section'); if (!s) return null;
      const rows = [...s.querySelectorAll(':scope > ul > li')], lead = rows.map(li => [li.querySelector('.cname'), li.querySelector('.thru-n')].map(x => x.textContent.trim()).join(' · '));
      return {n: parseInt(s.querySelector('h3 .cnt')?.textContent), rows: rows.length, lead, opens: rows.every(li => /· via /.test(lead[rows.indexOf(li)]) ? !li.querySelector('details') : li.querySelector('details > summary') && li.querySelector('details ul li'))}; })()`);
    // An owner's review found "/orders list today" in file descriptions shown as a chip for "/orders" and plain
    // words after it. A command the project's pages name whole is one chip wherever text mentions it.
    const slash = await run(`rich('Handles /class join for students and /self host live, not /opt/data or a bare /class. /self host picks a room.')`);
    check('large map: a command of several words that the project names, or its group, is one code chip in any text', slash.includes('<code>/class join</code> for')
      && slash.includes('<code>/self host live</code>,') && !slash.includes('<code>/opt') && slash.includes('<code>/class</code>.')
      && slash.includes('<code>/self host</code> picks'), slash);
    check('large map: an outside service reached through other parts lists each such part once, a row that opens to what it goes through', !!via && via.rows === who.by && via.n === who.by && via.opens
      && via.lead.every(t => /^.+ · (through ([2-9]|\d\d+) parts|via .+)$/.test(t.replace(/ /g, ' '))) && new Set(via.lead.map(t => t.split(' · ')[0])).size === via.rows, JSON.stringify([via, who]));
    // Coordinator's review: "through [1]" named nothing. A part reaching it through one part names that part; through
    // more, the row says how many (the large map's parts reach it through several, so the rows are given here).
    const two = await run(`(() => { const ids = Object.keys(D.comps).filter(id => D.comps[id].role !== 'service'), d = document.createElement('div'), [a, b, p, q, v] = ids;
      d.innerHTML = throughSection(${JSON.stringify(svc)}, {...scopeGraph('root'), through: () => [{by: a, via: v, part: p}, {by: b, via: v, part: p}, {by: b, via: v, part: q}]});
      const rows = [...d.querySelectorAll('.conns.thru > li')];
      return rows.map(li => [!!li.querySelector('details'), li.querySelector('.thru-n').textContent]).concat([[D.comps[p].title, D.comps[v].title]]); })()`);
    check('…a part reaching it through one part names it ("via …"), a row that opens to nothing; through more, how many', !two[0][0] && two[0][1] === `via ${two[2][0]} in ${two[2][1]}` && two[1][0] && two[1][1] === 'through 2 parts',
      JSON.stringify(two));
    await go(`#/map/root/${svc}`);
    const usedLine = who.by ? `Used by ${who.direct} · ${who.by} more through ${who.direct === 1 ? 'it' : 'them'}` : `Used by ${who.direct}`;
    check('…its box, its details and the list view say "Used by" one way', await run(`document.querySelector('#canvas .mbox[data-part="${svc}"] .mused')?.textContent.replace(/\\u00a0/g, ' ')`) === usedLine
      && await run(`parseInt(document.querySelector('#compdetail .conns:not(.thru)')?.closest('section').querySelector('h3 .cnt')?.textContent)`) === who.direct,
      JSON.stringify([usedLine, await run(`document.querySelector('#canvas .mbox[data-part="${svc}"] .mused')?.textContent`)]));
    await click('[data-mapview="list"]'); await settle();
    check('…the list view too', (await run(`(() => { const card = [...document.querySelectorAll('.mcards .mcard')].find(c => c.querySelector('.mct')?.getAttribute('href').endsWith('/${svc}'));
      return [...(card?.querySelectorAll('.mcardc') || [])].map(p => p.textContent.replace(/\\u00a0/g, ' ')).join(' | '); })()`)).includes(`· ${who.by} more through ${who.direct === 1 ? 'it' : 'them'}`),
      await run(`[...document.querySelectorAll('.mcards .mcard')].find(c => c.querySelector('.mct')?.getAttribute('href').endsWith('/${svc}'))?.innerText`));
    await click('[data-mapview="canvas"]'); await settle();
    // A leaf's details list some of its files: they say how many of all its files that is.
    await go('#/map/part/class-running/live-classes');
    check('large map: a part\'s details say how many of its files they list ("2 of 14 files shown")', /^\d+ of \d+ files shown/.test(await run(`document.querySelector('#compdetail .mfilesline')?.textContent.trim()`) || ''),
      await run(`document.querySelector('#compdetail .mfilesline')?.textContent`));
    // Full screen: the details sheet that scrolls fades at its foot while there's more below.
    await run(`UI.allConns = ${JSON.stringify(busiest)}`); await go(`#/map/root/${busiest}`);
    await run(`window.scrollTo(0, 0)`); await sleep(100);
    await click('[data-fullscreen]'); await settle();
    // (Opened without their 0.2 s opening: at this point in the run this headless browser stopped advancing the
    // transition, leaving every row open at no height.)
    await run(`document.head.insertAdjacentHTML('beforeend', '<style id="nomove">#compdetail details::details-content{transition:none!important}</style>'); document.querySelectorAll('#compdetail details').forEach(d => { d.open = true; })`); await sleep(200);
    const fade = () => run(`(() => { const d = document.getElementById('compdetail'), s = getComputedStyle(d); return [d.scrollHeight > d.clientHeight + 1, (s.maskImage || s.webkitMaskImage || 'none') !== 'none']; })()`);
    const f1 = await fade();
    // (The scroll event is sent by hand: at this point in the run the headless browser didn't deliver it, though a
    // fresh page does.)
    await run(`(() => { const d = document.getElementById('compdetail'); d.scrollTop = 1e6; d.dispatchEvent(new Event('scroll')); })()`); await sleep(200);
    const f2 = await fade();
    check('large map, full screen: the details sheet fades at its foot while there\'s more below, and not at its end', f1[0] && f1[1] && !f2[1], JSON.stringify([f1, f2]));
    await run(`document.getElementById('nomove').remove()`);
    await key('Escape', 'Escape', 27);
    // A link at the end of a line keeps its arrow with its last word.
    check('large map: a link in the details keeps its arrow on its line', await run(`[...document.querySelectorAll('#compdetail .links a')].every(a => getComputedStyle(a, '::after').content.includes(String.fromCharCode(160)))`));
    // A file's path in the details breaks only after a "/", never inside a name ("orders.p|y").
    await go('#/map/part/class-running/live-classes');
    const midBreaks = await run(`(() => { const out = []; document.querySelectorAll('#compdetail .kfiles .mono, #compdetail .kfiles code').forEach(el => {
      const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), r = document.createRange();
      for (let n; (n = w.nextNode());) { const t = n.textContent; let top = null, prev = '';
        for (let i = 0; i < t.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1); const b = r.getClientRects()[0]; if (!b) continue;
          if (top !== null && Math.abs(b.top - top) > 2 && !/[\\/\\s]/.test(prev)) out.push(el.textContent.slice(0, 60) + ' at ' + JSON.stringify(t.slice(Math.max(0, i - 6), i + 6)));
          top = b.top; prev = t[i]; } } });
      return {paths: document.querySelectorAll('#compdetail .kfiles').length, out}; })()`);
    check('large map: a file path in the details breaks only after a "/"', midBreaks.paths > 0 && !midBreaks.out.length, JSON.stringify(midBreaks));
    // A line's label is its words in full, the words and how many when they're all the same, or how many links.
    await go('#/map/part/classes');
    // A phrase reads from one part to the other when it's short and has one preposition at most ("saves orders in");
    // one that doesn't ("moves seats between classes in", which an owner's review found dangling) gives way to "uses",
    // or to how many links.
    const reads = `(w => w.split(/\\s+/).length <= 5 && w.split(/\\s+/).filter(x => /^(from|in|on|to|into|onto|through|with|for|by|at|of|about|via|between|across|over|under|after|before|around|inside|within|against|among)$/i.test(x)).length <= 1)`;
    const odd = await run(`(() => { const G = scopeGraph('classes'), e = G.lines[0];
      e.under.forEach(u => { D.comps[u.a].deps = D.comps[u.a].deps.map(([b, t]) => b === u.b ? [b, 'moves seats between classes in'] : [b, t]); }); return e.id; })()`);
    await go('#/map/root'); await go('#/map/part/classes');
    const labels = await run(`(() => { const G = scopeGraph('classes'), reads = ${reads}; return [...document.querySelectorAll('#canvas .mlabel')].map(l => { const e = G.lines[+l.dataset.edge], words = [...new Set(e.under.map(u => u.label || 'uses'))];
      const n = e.under.length, want = words.length > 1 ? n + ' links' : reads(words[0]) ? (n === 1 ? words[0] : words[0] + ' · ' + n) : (n === 1 ? 'uses' : n + ' links');
      return [l.textContent.replace(/\\u00a0/g, ' '), want, e.id]; }).filter(([got, want]) => got !== want); })()`);
    check('large map: a line\'s label reads from one part to the other: its words, or "uses" or how many links when they wouldn\'t', !labels.length
      && !!await run(`[...document.querySelectorAll('#canvas .mlabel')].find(l => scopeGraph('classes').lines[+l.dataset.edge].id === ${JSON.stringify(odd)})`), JSON.stringify(labels.slice(0, 4)));
    // A service has no files: its details say nothing about files.
    const service = await run(`Object.keys(D.comps).find(id => D.comps[id].role === 'service' && !D.comps[id].parent)`);
    await go(`#/map/root/${service}`);
    check('large map: an outside service\'s details have no Files section', await run(`![...document.querySelectorAll('#compdetail h3')].some(h => h.textContent === 'Files') && !document.querySelector('#compdetail').textContent.includes('No files yet')`));
    // Choosing a part fades the parts it doesn't connect to, to 70 % at the least, so they stay readable.
    await go('#/map/part/class-running');
    const loner = await run(`(() => { const G = scopeGraph('class-running'), near = id => new Set(G.edges.filter(e => !e.out && (e.from === id || e.to === id)).flatMap(e => [e.from, e.to]));
      return G.members.find(id => near(id).size > 1 && near(id).size < G.members.length); })()`);
    check('large map: on arrival nothing is faded', await run(`document.querySelectorAll('#canvas .mbox.dim').length`) === 0);
    await click(`#canvas .mbox[data-part="${loner}"]`);
    check('…choosing a part fades the others, still readable (70 % or more)', await run(`(() => { const d = [...document.querySelectorAll('#canvas .mbox.dim')];
      return d.length > 0 && d.every(b => +getComputedStyle(b).opacity >= 0.7); })()`), await run(`[...document.querySelectorAll('#canvas .mbox')].map(b => b.dataset.part + ':' + getComputedStyle(b).opacity).join()`));
    // A part with no connections inside its level fades nothing (the tests area: tests check parts elsewhere).
    await go('#/map/part/testing-and-docs');
    await click('#canvas .mbox:not(.sel)');
    check('large map: choosing a part with no connections on its level fades nothing', await run(`document.querySelectorAll('#canvas .mbox.dim').length`) === 0);
    await go('#/map/root');
    await click('#canvas .mbox[data-part="classes"]');
    check('large map: selecting a part marks the parts it connects to, their kind line kept as it is, what links them in their tooltip', await run(`(() => { const b = document.querySelector('#canvas .mbox[data-part="data-and-settings"]');
      return b.classList.contains('linked') && /^Classes uses it · \\d+ links?$/.test(b.title) && !b.querySelector('.mtag') && b.querySelector('.mkt').textContent.trim().length > 0; })()`),
      await run(`(b => [b.className, b.title, b.querySelector('.mkt').textContent])(document.querySelector('#canvas .mbox[data-part="data-and-settings"]'))`));
    for (const theme of ['dark', 'light']) {
      await run(`document.documentElement.dataset.theme = '${theme}'`); await sleep(150);
      check(`large map, focus mode: its text, tags included, at 4.5:1 or more (${theme})`, !(await run(contrast)).length, JSON.stringify(await run(contrast)));
    }
    await go('#/map/files');
    // An area's parts with parts inside are headings with their parts under them, one indent per level, and the
    // heading's count says how many rows show at its first level.
    await run(`UI.fileArea = 'classes'; UI.filePart = null; UI.fileQ = ''; render(true)`); await sleep(300);
    const nest = await run(`(() => { const sec = document.querySelector('.fsec[data-area="classes"]'), body = sec.querySelector('.fbody');
      const top = [...body.children].filter(e => e.matches('.fpart, .fgrp')), groups = [...body.querySelectorAll('.fgrp')];
      const said = +(sec.querySelector('.fsec-c').textContent.match(/(\\d+) parts?\\b/) || [])[1];
      const left = e => Math.round((e.querySelector('.fpart-t, .fgrp-h') || e).getBoundingClientRect().left);
      const lefts = new Set(top.map(left)), steps = groups.map(g => [...g.querySelectorAll(':scope > .fgrp-b > .fpart, :scope > .fgrp-b > .fgrp')].map(k => left(k) - left(g)));
      return {top: top.length, said, groups: groups.length, lefts: [...lefts], steps}; })()`);
    check('large map, Files: an area lists its parts as many as its heading says, parts with parts inside as headings over them, one indent per level',
      nest.top === nest.said && nest.groups > 0 && nest.lefts.length === 1 && nest.steps.every(xs => xs.length > 0 && xs.every(x => x === 16)), JSON.stringify(nest));
    // The filter doesn't outlive the page: leaving How it works clears it.
    await run(`(() => { const q = document.getElementById('filefind'); q.value = 'module_3'; q.dispatchEvent(new Event('input')); })()`);
    // A judge: one search gave 60 rows and a 4,345 px page. Twenty at a time, then Show more.
    await run(`(() => { const q = document.getElementById('filefind'); q.value = 'e'; q.dispatchEvent(new Event('input')); })()`);
    const twenty = await run(`[document.querySelectorAll('#fresults .fhits > li').length, !!document.querySelector('#fresults [data-filemore]')]`);
    await run(`document.querySelector('#fresults [data-filemore]')?.click()`); await sleep(150);
    check('large map, Files: a search shows 20 files, then Show more 20 more', twenty[0] === 20 && twenty[1] && await run(`document.querySelectorAll('#fresults .fhits > li').length`) === 40,
      JSON.stringify([twenty, await run(`document.querySelectorAll('#fresults .fhits > li').length`)]));
    await go('#/home'); await go('#/map/files');
    check('large map, Files: the filter is cleared after leaving How it works', await run(`document.getElementById('filefind').value === '' && !/ of /.test(document.getElementById('filecount').textContent)`),
      await run(`[document.getElementById('filefind').value, document.getElementById('filecount').textContent]`));
    check('large map, Files: a long folder path is shortened from the left, the whole path on hover', await run(`[...document.querySelectorAll('.fdir .fpath')].some(e => e.textContent.startsWith('…') && e.title.endsWith(e.textContent.slice(1)) && e.title.length > e.textContent.length)`));
    await go('#/map/part/classes');
    check('large map: an area\'s "What it does" sits right under its diagram, the details beside them held in view on their own', await run(`(() => {
      const m = document.querySelector('.mappanel').getBoundingClientRect(), s = document.querySelector('.mstory')?.getBoundingClientRect(), d = document.getElementById('compdetail');
      return !!s && Math.abs(s.left - m.left) < 2 && s.top >= m.bottom && s.top - m.bottom <= 30 && getComputedStyle(d).position === 'sticky' && d.scrollHeight <= d.clientHeight + 1; })()`),
      await run(`[document.querySelector('.mappanel').getBoundingClientRect().bottom, document.querySelector('.mstory')?.getBoundingClientRect().top, getComputedStyle(document.getElementById('compdetail')).position]`));
    // A long details panel isn't a box that scrolls on its own (its text was sliced at the bottom): it grows, and its end
    // comes into view as the page scrolls.
    await go('#/map/part/classes/class-running');
    await run(`window.scrollTo(0, document.documentElement.scrollHeight)`); await sleep(150);
    check('…and its end comes into view at the bottom of the page', await run(`(() => { const d = document.getElementById('compdetail').getBoundingClientRect(); return d.bottom <= innerHeight + 1 && d.height > 200; })()`),
      await run(`[document.getElementById('compdetail').getBoundingClientRect().bottom, innerHeight]`));
    await run('window.scrollTo(0, 0)');
    check('large map: an area\'s outside parts are chips with how many connections', (await run(`document.querySelector('.mappanel .mchip[data-chip="data-and-settings"]')?.textContent`) || '').match(/Data and settings\s*\d+/),
      await run(`document.querySelector('.mappanel .mchipband')?.innerText`));
    // At phone width a row's title can leave no room for a chip beside it: the row once showed only "+4 more".
    await size(390, 844, true);
    await load(large);
    await go('#/map/part/classes');
    const chipRows = () => run(`[...document.querySelectorAll('.mappanel .mchips')].map(r => { const all = [...r.querySelectorAll('.mchip')], shown = all.filter(c => !c.hidden),
      more = r.querySelector('.mchipmore'), tops = new Set(shown.map(c => Math.round(c.getBoundingClientRect().top)));
      return [shown.length, all.length, more ? +more.textContent.match(/\\d+/)[0] : 0, tops.size, shown.every(c => c.getBoundingClientRect().right <= r.getBoundingClientRect().right + 1)]; })`);
    const rows = await chipRows();
    check('phone, large map: each row of outside parts shows one line of them, "+n more" for the rest, none past the edge',
      rows.length > 0 && rows.some(([, , more]) => more) && rows.every(([shown, all, more, lines, inside]) => shown >= 1 && shown + more === all && lines === 1 && inside), JSON.stringify(rows));
    await click('.mappanel .mchipmore');
    check('…and "+n more" shows them all', (await chipRows()).some(([shown, all, more]) => shown === all && all > 1 && !more), JSON.stringify(await chipRows()));
    await go('#/map/root/classes');
    await run('window.scrollTo(0, 0)');
    await click('[data-mapview="canvas"]');
    await settle();
    check('phone, large map: focus mode opens with the selected part wholly in view', await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect(),
      b = document.querySelector('#canvas .mbox.sel').getBoundingClientRect();
      return document.getElementById('canvas').classList.contains('focus') && b.left >= c.left && b.right <= c.right && b.top >= c.top && b.bottom <= c.bottom; })()`),
      await run(`(() => { const c = document.getElementById('canvas').getBoundingClientRect(), b = document.querySelector('#canvas .mbox.sel').getBoundingClientRect(); return [c.left, c.top, c.right, c.bottom, b.left, b.top, b.right, b.bottom].map(Math.round).join(); })()`));
  }
  // --- a fresh project's first map on a phone: whole boxes, the chips clear of them ---
  // The diagram once opened panned so the left-hand boxes showed only the ends of their names, Fit still cut them,
  // and the chips of parts outside a level sat over faded boxes.
  if (phone) {
    await size(390, 844, true);
    await load(phone);
    const view = `(() => { const c = document.getElementById('canvas').getBoundingClientRect(), band = document.querySelector('.mappanel .mchipband')?.getBoundingClientRect();
      const boxes = [...document.querySelectorAll('#canvas .mbox')].map(b => [b.dataset.part, b.getBoundingClientRect()]);
      const seen = boxes.map(([id, r]) => [id, r, Math.max(r.left, c.left), Math.max(r.top, c.top), Math.min(r.right, c.right), Math.min(r.bottom, c.bottom)])
        .filter(([, , l, t, rt, bt]) => rt > l + 0.5 && bt > t + 0.5);
      const cut = seen.filter(([, r]) => r.left < c.left - 0.5 || r.right > c.right + 0.5 || r.top < c.top - 0.5).map(([id]) => id);
      const under = band ? seen.filter(([, , l, t, rt, bt]) => l < band.right && rt > band.left && t < band.bottom && bt > band.top).map(([id]) => id) : [];
      const sel = document.querySelector('#canvas .mbox.sel')?.getBoundingClientRect();
      const first = Math.min(...boxes.map(([, r]) => r.top));
      return {cut, under, focus: document.getElementById('canvas').classList.contains('focus'), chips: !!band,
        chosen: !!sel, whole: !!sel && sel.left >= c.left && sel.right <= c.right && sel.top >= c.top && sel.bottom <= c.bottom,
        atTop: first >= c.top - 0.5 && first <= c.top + 40}; })()`;
    for (const level of ['#/map/root', '#/map/part/repairs']) {
      await go(level);
      await run(`window.scrollTo(0, 0); document.querySelector('[data-mapview="canvas"]').click()`);
      await settle();
      for (const when of ['first view', 'after Fit']) {
        if (when === 'after Fit') { await run(`document.querySelector('[data-fit]').click()`); await sleep(300); }
        const v = await run(view);
        // The first view keeps the selected part whole; Fit shows the level from its top (it once did nothing there).
        check(`phone, a fresh project's ${level === '#/map/root' ? 'whole system' : 'busiest area'}, ${when}: no box cut at the diagram's sides or top, ${when === 'after Fit' ? 'the level shown from its top' : 'no part chosen, the level shown from its top'}`,
          v.focus && !v.cut.length && v.atTop && (when === 'after Fit' || !v.chosen), JSON.stringify(v));
        if (level !== '#/map/root') check(`…the chips of the parts outside it cover no box`, v.chips && !v.under.length, JSON.stringify(v));
      }
      if (level !== '#/map/root') {
        // Moved up, the map's boxes pass under the chips' band only if the band lies over the canvas.
        const [cx, cy] = await run(`(() => { const r = document.getElementById('canvas').getBoundingClientRect(); return [r.left + 12, r.bottom - 20]; })()`);
        await mouse('mousePressed', cx, cy);
        for (let i = 1; i <= 8; i++) { await mouse('mouseMoved', cx, cy - 25 * i); await sleep(15); }
        await mouse('mouseReleased', cx, cy - 200); await sleep(200);
        const v = await run(view);
        check('…nor when the map is moved up towards them', !v.under.length, JSON.stringify(v));
      }
      await run(`document.querySelector('[data-mapview="list"]').click()`);
      await settle();
    }
  }
  check('no script errors', !errors.length, errors.join(' | '));
} finally {
  ws.close();
}
console.log(fail ? `DONE ${fail} failed` : 'DONE all passed');
process.exit(fail ? 1 : 0);
