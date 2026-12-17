// The detail standard (DESIGN.md, "Detail standard") on every route the app has, at 1440 × 900 and 390 × 844, in the
// light and the dark theme. Routes are not listed by hand: the crawl starts from the sidebar and follows the app's
// own links (a few of each kind of page), and it fails if the router has a page the crawl never reached.
// Usage: node app_lint.mjs <login-url> [screenshot-dir]
// Each finding prints as: FAIL <rule> <route> @<width> <theme> :: <element> <numbers>
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { launchChrome } from './chrome.mjs';

const [login, shots] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const target = await launchChrome(0, ['--window-size=1440,900']);
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let seq = 0, pageLoaded; const pending = new Map(); const errors = [];
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Page.loadEventFired') { pageLoaded?.(); pageLoaded = undefined; }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
});
const send = (method, params = {}) => new Promise(r => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async expr => {
  const res = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (res.result?.exceptionDetails) throw new Error(res.result.exceptionDetails.exception?.description || 'evaluate failed');
  return res.result?.result?.value;
};
const loaded = async () => { for (let i = 0; i < 300; i++) { await sleep(100); if (await run(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) return; } };
await send('Runtime.enable'); await send('Page.enable');

/* ----- a control 8 px inside the highlighted or bordered box it sits in (used by the checks below and after a
   selection) ----- */
const INSET = String.raw`function insetFindings(root, ok, add) {
  const out = [], bg = el => { const m = getComputedStyle(el).backgroundColor.match(/rgba?\(([^)]+)\)/); if (!m) return null; const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return v[3] === 0 ? null : v.slice(0, 3).join(); };
  const back = el => { for (let x = el; x; x = x.parentElement) { const b = bg(x); if (b) return b; } return null; };
  const boxed = x => { const s = getComputedStyle(x), sides = parseFloat(s.borderLeftWidth) > 0 && parseFloat(s.borderRightWidth) > 0 && s.borderLeftStyle !== 'none';
    return sides || (bg(x) && bg(x) !== back(x.parentElement)); };
  for (const c of root.querySelectorAll('a, button')) { if (!ok(c) || c.closest('.mchip, .mbox, .chip, .fl-part, .whotag, .seg-switch, .segc, .sortgrp, .tabs')) continue;  // a chip, or a segment of a switch
    let box = null; for (let x = c.parentElement; x && x !== root.parentElement; x = x.parentElement) { if (boxed(x)) { box = x; break; } if (x.matches('.panel, td, th, li.list-row')) break; }
    // A control as wide as its box is the row itself (a list row that opens its record), not something in it; so is a
    // heading that is a button (the Files tab's, with its map button beside it).
    if (!box || c.matches('.fsec-t, .fpart-t, .rowlink')) continue; const r = c.getBoundingClientRect(), b = box.getBoundingClientRect(); if (r.width >= b.width * 0.9) continue;
    const gap = Math.min(r.left - b.left, b.right - r.right); if (gap < 7.5) (add ? add('edge-inset', c, gap.toFixed(0) + 'px from the edge of its box') : out.push(gap)); }
  return out; }`;

/* ----- where a disclosure's marker sits against its words' first line, for each disclosure (used by the checks) ----- */
const MARKERS = String.raw`function markerOffsets(root, ok) {
  const out = [], st = document.createElement('style'); st.textContent = '.lint-nomark::before{content:none!important}'; document.head.append(st);
  // Measured closed: open, the chevron turns into a "v" whose strokes sit in the lower half of its box.
  for (const el of root.querySelectorAll('summary, button[aria-expanded="false"]')) { if (!ok(el)) continue;
    const d = el.matches('summary') && el.parentElement.open ? el.parentElement : null; if (d) d.open = false; const b = getComputedStyle(el, '::before');
    if (!b.content || b.content === 'none' || b.content === 'normal' || parseFloat(b.width) > 16 || !(parseFloat(b.borderBottomWidth) > 0 || parseFloat(b.borderRightWidth) > 0)) { if (d) d.open = true; continue; }
    const stand = document.createElement('span'); for (const k of b) if (k !== 'content') stand.style.setProperty(k, b.getPropertyValue(k));
    el.classList.add('lint-nomark'); el.prepend(stand);
    const c = stand.getBoundingClientRect(), mid = c.top + c.height / 2, w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let t;
    while ((t = w.nextNode()) && !t.textContent.trim());
    // The words' middle: a probe one capital letter tall standing on their baseline, just before them (the middle of the
    // capitals, which is what a marker beside them lines up with).
    if (t) { const probe = document.createElement('span'); probe.style.cssText = 'display:inline-block;width:0;height:1cap;vertical-align:baseline;margin:0;padding:0;border:0';
      const i = t.textContent.search(/\S/), rest = i > 0 ? t.splitText(i) : t; rest.parentNode.insertBefore(probe, rest);
      const g = probe.getBoundingClientRect(); out.push([el, mid - (g.top + g.height / 2)]); probe.remove(); if (rest !== t) t.parentNode.normalize(); }
    stand.remove(); el.classList.remove('lint-nomark'); if (d) d.open = true; }
  st.remove(); return out; }`;

/* ----- the checks, run inside the page ----- */
/* ----- button labels longer than two words that are needed, each with its reason (rule 25) ----- */
const BUTTON_WORDS_OK = [
];

const LINT = String.raw`(() => { ${INSET} ${MARKERS} const BUTTON_WORDS_OK = [${BUTTON_WORDS_OK.map(String).join(', ')}];
  // The settled layout is what is measured: a disclosure that opens with an animation is checked open, not half way.
  if (!document.getElementById("lint-still")) document.head.insertAdjacentHTML("beforeend", "<style id=\"lint-still\">*,*::before,*::after,::details-content{transition:none!important;animation:none!important}</style>");
  const out = [], main = document.getElementById('main');
  // What the owner can open is checked open: every disclosure, closed again afterwards.
  const closed = [...main.querySelectorAll('details:not([open])')]; closed.forEach(d => { d.open = true; });
  const vis = el => { if (!el || el.closest('[hidden],[inert]')) return false; const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0; };
  const shown = el => { for (let x = el; x && x !== document.body; x = x.parentElement) { const s = getComputedStyle(x); if (s.display === 'none' || s.visibility === 'hidden') return false; if (x.matches('details:not([open]) > :not(summary)')) return false; } return true; };
  const name = el => { const cls = [...el.classList].slice(0, 3).join('.'); const t = (el.innerText || el.textContent || el.placeholder || el.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ');
    return el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (cls ? '.' + cls : '') + (t ? ' "' + t.slice(0, 50) + '"' : ''); };
  const add = (rule, el, msg) => out.push({ rule, el: name(el), msg });
  // Diagrams are spatial (app_map.mjs checks them); everything else on the page is text and controls.
  const diagram = el => !!el.closest('.canvas, svg, .flowwrap');
  const walker = root => { const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), xs = []; for (let n; (n = w.nextNode());) if (n.textContent.trim()) xs.push(n); return xs; };
  const allTexts = walker(document.querySelector('.app')).filter(n => { const p = n.parentElement; return p && !p.closest('textarea, input, select, option, script, style, svg, .sr, [contenteditable]') && shown(p) && vis(p); });
  const texts = allTexts.filter(n => !n.parentElement.closest('code, pre, .mono'));  // paths and commands are shown as written

  // 1. Rendered text: no raw backticks, ** or "- " list marks.
  for (const n of texts) { const t = n.textContent;
    if (t.includes('\x60')) add('raw-markup', n.parentElement, 'a backtick in ' + JSON.stringify(t.trim().slice(0, 80)));
    else if (t.includes('**')) add('raw-markup', n.parentElement, '** in ' + JSON.stringify(t.trim().slice(0, 80)));
    else if (/(^|\n)\s*- \S/.test(t) && (n === n.parentElement.firstChild || /\n\s*- /.test(t))) add('raw-markup', n.parentElement, 'a "- " list line in ' + JSON.stringify(t.trim().slice(0, 80))); }

  // A chip inside brackets sits against them: "(x)", never "( x )".
  const glyphAt = (node, i) => { const r = document.createRange(); r.setStart(node, i); r.setEnd(node, i + 1); return r.getClientRects()[0]; };
  for (const c of main.querySelectorAll('code')) { if (!vis(c) || !shown(c) || diagram(c)) continue; const pieces = walker(c), inner = pieces[0], end = pieces.at(-1); if (!inner) continue;  // a long code is in pieces: its end is the last
    const prev = c.previousSibling, next = c.nextSibling, first = glyphAt(inner, 0), last = glyphAt(end, end.textContent.length - 1);
    if (prev && prev.nodeType === 3 && prev.textContent.endsWith('(')) { const p = glyphAt(prev, prev.textContent.length - 1); if (p && first && Math.abs(first.top - p.top) < 8 && first.left - p.right > 3.5) add('paren-gap', c, (first.left - p.right).toFixed(1) + 'px between "(" and the code'); }
    if (next && next.nodeType === 3 && next.textContent.startsWith(')')) { const p = glyphAt(next, 0); if (p && last && Math.abs(last.top - p.top) < 8 && p.left - last.right > 3.5) add('paren-gap', c, (p.left - last.right).toFixed(1) + 'px between the code and ")"'); } }

  // A number is said once per view: a count beside a heading, in a tab, in a list's count or in a "Show all 13" link
  // isn't said again by another of these in the same card (or page).
  const nums = el => (el?.textContent.match(/\d+/g) || []).map(Number);
  const counted = [...main.querySelectorAll('.tabs [aria-current=page] .cnt, h2 .cnt, h3 .cnt, .panel-h > .small.muted, .count, a, button')].filter(el => vis(el) && shown(el) && !diagram(el))
    .map(el => [el, el.matches('a, button') ? (el.textContent.trim().match(/^(?:Show all|See all|All|Open)\b\D{0,12}(\d+)/) || [])[1] : nums(el).length === 1 ? nums(el)[0] : null])
    .filter(([, n]) => n != null && +n > 1).map(([el, n]) => [el, +n, el.closest('li, .fpart, .fgrp, section, .panel, .page')]);  // rows of a list (and the Files tab's parts) are separate subjects
  for (let i = 0; i < counted.length; i++) for (let j = i + 1; j < counted.length; j++) { const [a, n, sa] = counted[i], [b, m, sb] = counted[j];
    if (n === m && (sa === sb || sa.contains(b) || sb.contains(a)) && !a.contains(b) && !b.contains(a)) add('count-twice', b, n + ' is said by ' + name(a).slice(0, 50) + ' and again here'); }

  // Day headings in one list have one shape ("Today, 3 December", "Wednesday, 2 December").
  const shapes = [...new Set([...main.querySelectorAll('.day')].filter(vis).map(d => d.textContent.trim().replace(/\d+/g, 'N').replace(/[A-Za-z]+/g, 'W')))];
  if (shapes.length > 1) add('date-format', main.querySelector('.day'), 'day headings in ' + shapes.length + ' shapes: ' + shapes.join(' | '));

  // A row spans its card: rows stopping two-thirds across leave a dead third, their chips floating mid-card.
  for (const row of main.querySelectorAll('.panel .list > li, .panel .steps > li')) { if (!vis(row) || !shown(row) || diagram(row)) continue;
    const box = row.parentElement.getBoundingClientRect(), r = row.getBoundingClientRect();
    if (box.width >= 600 && r.width < box.width * 0.8) add('dead-third', row, 'a row ' + Math.round(r.width) + 'px wide in a ' + Math.round(box.width) + 'px list'); }

  // Form cards on one page share one width.
  const forms = [...main.querySelectorAll('form.panel')].filter(f => vis(f) && shown(f)), widths = [...new Set(forms.map(f => Math.round(f.getBoundingClientRect().width)))];
  if (widths.length > 1) add('form-width', forms[0], 'form cards of ' + widths.join(', ') + 'px on one page');

  // Commands copy as they run: no "$" in the text (it's drawn, not typed), and no line breaks inside a word or flag.
  for (const pre of main.querySelectorAll('pre')) { if (!shown(pre)) continue;
    if (/(^|\n)\$ /.test(pre.textContent)) add('prompt-text', pre, 'a "$" prompt is part of the copied text');
    if (!pre.matches('.cmds') || !vis(pre)) continue;
    for (const t of walker(pre)) for (const m of t.textContent.matchAll(/\S+/g)) {
      const r = document.createRange(); r.setStart(t, m.index); r.setEnd(t, m.index + m[0].length);
      if (new Set([...r.getClientRects()].map(x => Math.round(x.top))).size > 1) add('command-break', pre, 'broken inside ' + JSON.stringify(m[0])); } }

  // A row says its word once: "Conversations · 5 conversations with your agents" repeats it.
  for (const row of main.querySelectorAll('.list > li, .proofline')) { if (!vis(row) || !shown(row)) continue;
    const m = row.textContent.trim().match(/^([A-Z][a-z]+)\s+·\s+(.*)$/s); if (!m) continue;
    const word = m[1].toLowerCase().replace(/s$/, '');
    if (new RegExp('\\b' + word + 's?\\b', 'i').test(m[2])) add('word-twice', row, JSON.stringify(m[1]) + ' is said again in ' + JSON.stringify(m[2].slice(0, 60))); }

  // A disclosure starts where the text above it stops: its first sentence isn't that text again (brackets aside).
  const said = t => t.replace(/\([^()]*\)/g, '').replace(/[^a-z0-9]+/gi, ' ').trim().toLowerCase();
  for (const d of main.querySelectorAll('details')) { const above = d.previousElementSibling, first = [...d.children].find(c => c.tagName !== 'SUMMARY');
    if (!above || !first || !shown(above)) continue; const a = said(above.textContent), f = said((first.textContent.match(/^[\s\S]*?[.!?](?=\s|$)/) || [first.textContent])[0]);
    if (a && f && (a === f || f.startsWith(a))) add('repeat-disclosure', d, 'opens with the text above it: ' + JSON.stringify(above.textContent.trim().slice(0, 60))); }

  // A choice of two to four in a filter bar is a segmented control (DESIGN.md, Detail standard), not a dropdown.
  for (const sel of main.querySelectorAll('.coll select')) if (sel.options.length >= 2 && sel.options.length <= 4) add('segmented-choice', sel, sel.options.length + ' options in a dropdown');

  // Inline code: a short one never breaks; a long one breaks only at its spaces.
  for (const c of main.querySelectorAll('code')) { if (!vis(c) || !shown(c)) continue; const t = c.textContent;
    if (t.length <= 24 && c.getClientRects().length > 1) add('code-break', c, 'a short code is split over two lines');
    else for (const w of c.querySelectorAll('.w')) if (w.getClientRects().length > 1) add('code-break', c, 'broken inside ' + JSON.stringify(w.textContent)); }

  // 2. Contrast against what is actually behind the text.
  const rgba = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v[3] ?? 1]; };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const backOf = el => { const layers = []; let opacity = 1;
    for (let x = el; x; x = x.parentElement) { const s = getComputedStyle(x); opacity *= +s.opacity; const c = rgba(s.backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= 0.99) break; } }
    let bg = rgba(getComputedStyle(document.body).backgroundColor); for (const c of layers.reverse()) bg = over(c, bg); return [bg, opacity]; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const need = s => { const px = parseFloat(s.fontSize), bold = +s.fontWeight >= 600; return px >= 18 || (px >= 14 && bold) ? 3 : 4.5; };
  const contrast = (el, color, s, what) => { const [bg, op] = backOf(el); let fg = rgba(color); if (!fg || !bg) return;
    fg = over([fg[0], fg[1], fg[2], fg[3] * op], bg); const r = ratio(fg, bg), min = need(s);
    if (r < min - 0.005) add('contrast', el, what + r.toFixed(2) + ':1, needs ' + min + ':1'); };
  const seen = new Set();
  for (const n of allTexts) { const p = n.parentElement; if (seen.has(p) || diagram(p) || p.closest('button:disabled')) continue; seen.add(p); contrast(p, getComputedStyle(p).color, getComputedStyle(p), ''); }
  for (const f of main.querySelectorAll('input[placeholder], textarea[placeholder]')) if (!f.value && vis(f) && shown(f)) { const s = getComputedStyle(f, '::placeholder'); contrast(f, s.color, s, 'placeholder '); }

  // 3. One height per row, centres in line. (A heading or row that is itself a button, the Files tab's, is a row.)
  const isControl = el => el.matches('input:not([type=radio]):not([type=checkbox]):not([type=file]):not([type=hidden]), select, button:not(.linkbtn):not(.fpart-t):not(.fsec-t):not(.frow):not(.rowlink), a.btn, .segc, .chipbtn') && !el.closest('.segc > *, .canvas, svg, .flowwrap') && vis(el) && shown(el);
  const unit = el => isControl(el) ? el : (() => { const cs = [...el.querySelectorAll('*')].filter(isControl); return cs.length && getComputedStyle(el).display.includes('flex') && el.matches('.sortgrp, .segc') ? el : null; })();
  for (const box of main.querySelectorAll('*')) { const d = getComputedStyle(box).display; if (!/flex|grid/.test(d) || !vis(box) || diagram(box)) continue;
    const kids = [...box.children].map(unit).filter(Boolean); if (kids.length < 2) continue;
    const rows = []; for (const k of kids) { const r = k.getBoundingClientRect(), mid = r.top + r.height / 2; const row = rows.find(x => Math.abs(x.mid - mid) < Math.max(r.height, x.h) / 2); if (row) row.items.push([k, r]); else rows.push({ mid, h: r.height, items: [[k, r]] }); }
    for (const row of rows) { if (row.items.length < 2) continue; const hs = row.items.map(([, r]) => r.height), ms = row.items.map(([, r]) => r.top + r.height / 2);
      if (Math.max(...hs) - Math.min(...hs) > 1) add('row-height', box, 'controls ' + row.items.map(([k, r]) => name(k).slice(0, 40) + '=' + r.height.toFixed(1)).join(', '));
      else if (Math.max(...ms) - Math.min(...ms) > 1) add('row-centre', box, 'centres ' + ms.map(m => m.toFixed(1)).join(', ')); } }

  // 3b. A segment's label keeps one line on wider screens ("Medium and larger" once wrapped and made its control taller).
  if (innerWidth >= 600) for (const l of main.querySelectorAll('.segc label')) { if (!vis(l) || !shown(l)) continue;
    // Only the words count: the hidden radio inside the label has a box of its own.
    const lines = new Set(); for (const t of [...l.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim())) {
      const tr = document.createRange(); tr.selectNodeContents(t); for (const r of tr.getClientRects()) if (r.width > 0) lines.add(Math.round(r.top)); }
    if (lines.size > 1) add('segment-wrap', l, 'the label ' + JSON.stringify(l.textContent.trim()) + ' wraps onto ' + lines.size + ' lines'); }

  // 4. An icon beside text sits on the text's centre line.
  for (const svg of main.querySelectorAll('svg')) { if (!vis(svg) || !shown(svg) || svg.closest('.canvas, .flowwrap, .seg') || svg.parentElement.closest('svg')) continue;
    const ir = svg.getBoundingClientRect(); if (ir.height > 24 || svg.closest(".btn.icon")) continue;  // an icon button has no words beside its icon
    let host = svg.parentElement; for (let i = 0; i < 3 && host && !walker(host).some(n => !svg.contains(n)); i++) host = host.parentElement; if (!host) continue;
    const after = walker(host).find(n => !svg.contains(n) && (svg.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING) && !n.parentElement.closest('.sr'));
    if (!after) continue; const rg = document.createRange(), t = after.textContent, i0 = t.search(/\S/); rg.setStart(after, i0); rg.setEnd(after, Math.min(t.length, i0 + 1));
    const tr = rg.getClientRects()[0]; if (!tr || tr.left - ir.right > 16 || tr.left < ir.left) continue;
    const off = (ir.top + ir.height / 2) - (tr.top + tr.height / 2);
    // 2.5px: the text's box is its font's ascent and descent, which sit up to 2px differently on Linux and Windows fonts
    // than on macOS for the same centred line; a real misalignment (a baseline-aligned icon, a stray margin) is larger.
    if (Math.abs(off) > 2.5) add('icon-centre', svg.parentElement, 'icon centre ' + off.toFixed(1) + 'px off the text beside it'); }

  // 5. No browser chrome where the app has its own: a file input never shows; a radio or checkbox is drawn by the app.
  for (const el of main.querySelectorAll('input[type=file], input[type=radio], input[type=checkbox]')) { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    const drawn = el.type !== 'file' && s.appearance === 'none';
    if (r.width > 2 && r.height > 2 && s.opacity !== '0' && !drawn && shown(el) && !el.closest('[hidden]')) add('native-control', el, 'a browser ' + el.type + ' control is visible'); }
  for (const el of main.querySelectorAll('select')) if (vis(el) && shown(el) && getComputedStyle(el).appearance !== 'none') add('native-control', el, 'a browser-drawn select');
  for (const f of main.querySelectorAll('form')) if (!f.noValidate && f.querySelector('[required], [pattern], [type=email], [type=url]')) add('browser-validation', f, 'a form without novalidate that the browser would validate');

  // 6. Breathing room between stacked blocks, measured between their text (a list's rows bring their own padding). A
  // heading and the line under it are one unit, as is a line of metadata and what it describes; a list, a quote or a
  // tab bar never is.
  const BLOCK = 'p, ul, ol, dl, pre, table, blockquote, details, h1, h2, h3, nav.tabs, .tabs, .quote, .callout';
  const STRONG = 'ul, ol, dl, pre, table, blockquote, nav.tabs, .tabs, .quote, .callout';
  const textEls = b => [b, ...b.querySelectorAll('*')].filter(e => vis(e) && shown(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
  // Where an element's text sits: an inline link's padding (a bigger tap target on a phone) is not text.
  const lineBox = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return s.display !== 'inline' ? r : { top: r.top + parseFloat(s.paddingTop), bottom: r.bottom - parseFloat(s.paddingBottom) }; };
  const blocks = [...main.querySelectorAll(BLOCK)].filter(b => vis(b) && shown(b) && !diagram(b) && b.textContent.trim() && !b.closest('li > a, button, label, .chips, .proof, .seg-switch, td, th, .segc')
    && !(b.matches('details') && getComputedStyle(b.querySelector('summary') || b).borderTopStyle !== 'none'));
  const small = b => parseFloat(getComputedStyle(b).fontSize) < 14 && !b.matches(STRONG);
  for (let i = 1; i < blocks.length; i++) { const b = blocks[i], br = b.getBoundingClientRect();
    for (let j = i - 1; j >= 0 && j >= i - 6; j--) { const a = blocks[j]; if (a.contains(b) || b.contains(a)) continue; const ar = a.getBoundingClientRect();
      if (ar.right <= br.left || br.right <= ar.left || ar.bottom > br.top + 2) continue;
      // Two rows of one list are spaced by the row rule below, not as blocks.
      const la = a.closest('li'), lb = b.closest('li'); if (la && lb && la !== lb && la.parentElement === lb.parentElement) break;
      if (a.matches('h1, h2, h3') || small(a) || small(b)) break;
      const ta = textEls(a), tb = textEls(b); if (!ta.length || !tb.length) break;
      const gap = Math.min(...tb.map(e => lineBox(e).top)) - Math.max(...ta.map(e => lineBox(e).bottom));
      if (gap < 8) add('block-gap', b, gap.toFixed(1) + 'px below ' + name(a).slice(0, 60));
      break; } }
  // List rows: at least 12 px above and below their text.
  // How far text reaches below the block it is in, in its font: what moves it is often one system's font metrics.
  const why = e => { const blk = (() => { let x = e.parentElement; while (x && getComputedStyle(x).display.startsWith('inline')) x = x.parentElement; return x || e; })(), s = getComputedStyle(e);
    return (lineBox(e).bottom - blk.getBoundingClientRect().bottom).toFixed(1) + 'px below its ' + blk.tagName.toLowerCase() + ', ' + s.fontSize + '/' + s.lineHeight + ' ' + s.fontFamily.split(',')[0]; };
  for (const row of main.querySelectorAll('.list > li, .entry, .verrow')) { if (!vis(row) || !shown(row) || diagram(row)) continue;
    const inner = [...row.querySelectorAll('*')].filter(e => vis(e) && shown(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
    if (!inner.length) continue; const rr = row.getBoundingClientRect(), top = Math.min(...inner.map(e => lineBox(e).top)), bottom = Math.max(...inner.map(e => lineBox(e).bottom));
    // Named: which text sits highest and lowest, since a font's own size (another system's) can move just one of them.
    const hi = inner.reduce((a, e) => lineBox(e).top < lineBox(a).top ? e : a), lo = inner.reduce((a, e) => lineBox(e).bottom > lineBox(a).bottom ? e : a);
    if (top - rr.top < 11.5 || rr.bottom - bottom < 11.5) add('row-padding', row, 'text ' + (top - rr.top).toFixed(1) + 'px from the top and ' + (rr.bottom - bottom).toFixed(1)
      + 'px from the bottom (highest ' + name(hi).slice(0, 30) + ', lowest ' + name(lo).slice(0, 30) + ': ' + why(lo) + ')'); }

  // 7. No silent truncation outside list rows that link to the full record.
  const rowLink = el => { const row = el.closest('li, .entry, tr'); return !!row && !!row.querySelector('a[href]'); };
  for (const el of main.querySelectorAll('*')) { if (diagram(el) || !vis(el)) continue; const s = getComputedStyle(el);
    if (s.textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth + 1 && !rowLink(el)) add('truncated', el, 'cut with … in a reading pane'); }
  for (const n of texts) if (/[A-Za-z]…/.test(n.textContent) && !diagram(n.parentElement) && !rowLink(n.parentElement) && !/Saving…/.test(n.textContent)) add('truncated', n.parentElement, 'text cut mid-word: ' + JSON.stringify(n.textContent.trim().slice(-40)));

  // 8. Nothing sticks out of what holds it: a chip, pill or row wider than its panel is cut or spills past the edge.
  // Text cut by a box that hides what overflows it (a breadcrumb in a toolbar) is cut silently. A box that scrolls is fine.
  const holder = el => { for (let x = el.parentElement; x && x !== main; x = x.parentElement) { const s = getComputedStyle(x);
    if (s.overflowX !== 'visible' || x.matches('.panel')) return [x, s.overflowX]; } return [null]; };
  for (const el of main.querySelectorAll('*')) { if (diagram(el) || !vis(el) || !shown(el) || el.closest('.sr, svg')) continue;
    const [box, how] = holder(el); if (!box || how === 'auto' || how === 'scroll') continue;
    const r = el.getBoundingClientRect(), b = box.getBoundingClientRect(), past = Math.max(r.right - b.right, b.left - r.left);
    if (past > 1.5) add(how === 'visible' ? 'overflow' : 'clipped', el, (how === 'visible' ? 'reaches ' : 'cut by its box, ') + past.toFixed(0) + 'px past ' + name(box).slice(0, 50)); }
  for (const el of main.querySelectorAll('.crumbs, .crumbs *')) if (vis(el) && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible') add('truncated', el, 'a breadcrumb is cut');

  // 9. The app's own suggestion lists, never the browser's (a datalist's arrow and popup are browser chrome).
  for (const el of main.querySelectorAll('input[list], datalist')) add('native-control', el, 'a browser suggestion list (datalist)');

  // 10. No coloured side stripe for emphasis (DESIGN.md): a left or right border 2 px or wider in a colour, not a grey.
  for (const el of main.querySelectorAll('*')) { if (!vis(el) || !shown(el)) continue; const s = getComputedStyle(el);
    for (const side of ['Left', 'Right']) { const w = parseFloat(s['border' + side + 'Width']), c = rgba(s['border' + side + 'Color']);
      if (w >= 2 && s['border' + side + 'Style'] !== 'none' && c && c[3] > 0.3 && Math.max(c[0], c[1], c[2]) - Math.min(c[0], c[1], c[2]) > 40 && parseFloat(s.borderTopWidth) < w)
        add('side-stripe', el, 'a ' + w + 'px coloured ' + side.toLowerCase() + ' stripe'); } }

  // 11. A file path breaks only after a "/" (or at a space), never inside a name ("orders.p|y"). Paths in code are the
  // code rule's; a line ended by markup (a <br>, a <wbr> after a "/") starts a new text node, where nothing is cut.
  for (const el of main.querySelectorAll('.mono, .fpath')) { if (diagram(el) || !vis(el) || !shown(el) || el.closest('pre') || !el.textContent.includes('/')) continue;
    if (el.parentElement.closest('.mono, .fpath')) continue;
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), r = document.createRange();
    for (let n; (n = w.nextNode());) { const t = n.textContent; let top = null, prev = '';
      for (let i = 0; i < t.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1); const b = r.getClientRects()[0]; if (!b || !b.width) { prev = t[i]; continue; }
        if (top !== null && Math.abs(b.top - top) > 2 && !/[\/\s]/.test(prev)) { add('path-break', el, 'broken inside a name at ' + JSON.stringify(t.slice(Math.max(0, i - 6), i) + '|' + t.slice(i, i + 6))); top = null; break; }
        top = b.top; prev = t[i]; } } }

  // 12. A count said once: a panel's heading or kind line doesn't carry the number its own "Show all", "All" or "Open"
  // repeats ("Connections 7" with "Show all 7").
  for (const c of main.querySelectorAll('a.btn, button, a')) { if (!vis(c) || !shown(c) || diagram(c)) continue;
    const m = (c.textContent || '').trim().match(/^(?:Show all|All|Open)\b\D*(\d+)/); if (!m) continue;
    const box = c.closest('section, article, .panel'); if (!box) continue;
    const said = [...box.querySelectorAll('h1, h2, h3, .meta, h1 .cnt, h2 .cnt, h3 .cnt')].find(h => !h.contains(c) && new RegExp('(^|\\D)' + m[1] + '(\\D|$)').test(h.textContent));
    if (said) add('repeated-number', c, '"' + m[1] + '" is said in ' + name(said).slice(0, 60) + ' too'); }
  // 13. A control keeps 8 px inside a highlighted or bordered box it sits in ("Show on map" once touched the edge of
  // the selected step, and its focus ring).
  out.push(...insetFindings(main, el => !diagram(el) && vis(el) && shown(el), add));

  // 14. A lone control under a block of text lines up with it (2 px or less): its icon or words, when it has no box of
  // its own (a quiet button's icon is its left edge).
  for (const c of main.querySelectorAll('a.btn, button.btn')) { if (diagram(c) || !vis(c) || !shown(c)) continue;
    const prev = c.previousElementSibling, par = getComputedStyle(c.parentElement);
    if (!prev || !prev.matches('p, ul, ol, dl, .prose') || !vis(prev) || /flex|grid/.test(par.display) || c.nextElementSibling?.matches('a.btn, button.btn')) continue;
    // A box of its own: a border or a background you can see (a quiet button's border is transparent).
    const s = getComputedStyle(c), boxed = (parseFloat(s.borderLeftWidth) > 0 && (rgba(s.borderLeftColor) || [0, 0, 0, 0])[3] > 0) || (rgba(s.backgroundColor) || [0, 0, 0, 0])[3] > 0;
    let left = c.getBoundingClientRect().left;
    const lead = c.firstElementChild?.matches('svg') ? c.firstElementChild : null;
    if (!boxed && lead) left = lead.getBoundingClientRect().left;
    else if (!boxed) { const r = document.createRange(), t = walker(c)[0]; if (!t) continue; r.selectNodeContents(t); const g = r.getClientRects()[0]; if (!g) continue; left = g.left; }
    const ps = getComputedStyle(prev), col = prev.getBoundingClientRect().left + parseFloat(ps.paddingLeft) + parseFloat(ps.borderLeftWidth);
    if (Math.abs(left - col) > 2) add('align', c, (left - col).toFixed(0) + 'px off the left of ' + name(prev).slice(0, 50)); }
  // 15. A disclosure's marker (the chevron before its words) sits on the centre of its words' first line, 2 px or less
  // off. Its place is read from a stand-in element given the marker's own computed style, the marker hidden meanwhile.
  for (const [el, off] of markerOffsets(main, el => !diagram(el) && vis(el) && shown(el))) if (Math.abs(off) > 2) add('marker-centre', el, 'its marker ' + off.toFixed(1) + 'px off the centre of its first line');

  // 16. No list in a panel says the same thing row after row: more than three rows opening with the same words.
  for (const l of main.querySelectorAll('ul, ol')) { if (diagram(l) || !vis(l) || !shown(l) || l.closest('details')) continue;
    const heads = [...l.children].filter(li => vis(li)).map(li => (li.innerText || '').trim().split(/\s+/).slice(0, 3).join(' ')).filter(Boolean), seen = new Map();
    heads.forEach(h => seen.set(h, (seen.get(h) || 0) + 1));
    for (const [h, n] of seen) if (n > 3) { add('repeated-rows', l, n + ' rows open with ' + JSON.stringify(h)); break; } }

  // 17. Words side by side in a grid keep 12 px apart: a name and the count beside it once nearly touched. (For How it
  // works for now: other pages set ids and dates 4 to 10 px from their words, left to their own rules.)
  for (const g of main.querySelectorAll('#compdetail *, .mappanel *, .fsecs *, .flowcard *')) { if (diagram(g) || !vis(g) || getComputedStyle(g).display !== 'grid') continue;
    // (A one- or two-character glyph, an arrow before a name, belongs with the words beside it.)
    const items = [...g.children].filter(k => vis(k) && k.textContent.trim().length > 2 && !k.matches('button, a, input, select, label'));
    const lines = k => { const r = document.createRange(); r.selectNodeContents(k); return [...r.getClientRects()].filter(x => x.width > 0); };
    for (let i = 0; i < items.length; i++) for (let j = 0; j < items.length; j++) { if (i === j) continue;
      const a = lines(items[i]), b = items[j].getBoundingClientRect(); if (b.left <= items[i].getBoundingClientRect().left) continue;
      const near = a.filter(x => x.bottom > b.top + 2 && x.top < b.bottom - 2 && x.right <= b.left + 1).map(x => b.left - x.right);
      const bt = lines(items[j]).filter(x => a.some(y => y.bottom > x.top + 2 && y.top < x.bottom - 2)).map(x => x.left);
      const gaps = a.filter(x => bt.length).map(x => Math.min(...bt) - x.right).filter(d => d > -1);
      if (near.length && gaps.length && Math.min(...gaps) < 12) { add('tight', items[j], Math.min(...gaps).toFixed(0) + 'px from ' + name(items[i]).slice(0, 50)); } } }
  // 18. The component system (DESIGN.md, Components). Underlined text links only inside sentences: a link alone in its
  // block, or among other links and buttons, is an action (the quiet button) or a row, never underlined text.
  const app = document.querySelector('.app');
  const prose = el => { const block = el.closest('p, li, dd, td, blockquote, label, h1, h2, h3, h4, .callout'); if (!block) return false;
    const own = (el.innerText || '').trim(), all = (block.innerText || '').replace(own, ' ');
    return /[a-z]{3,}/i.test(all.replace(/[·|•]/g, ' ')) && [...block.querySelectorAll('a, button')].filter(x => x !== el && vis(x)).every(x => !all.includes((x.innerText || '').trim()) || (x.innerText || '').trim().length < 2); };
  for (const a of app.querySelectorAll('a, button')) { if (!vis(a) || !shown(a) || diagram(a) || a.closest('.sr')) continue;
    if (getComputedStyle(a).textDecorationLine.includes('underline') && !prose(a)) add('underlined-link', a, 'an underlined link outside a sentence: a quiet button or a row'); }
  // Navigation on a heading row is an icon button with a tooltip, not a text link.
  for (const a of main.querySelectorAll('.panel-h > a:not(.btn), .panel-h > span > a:not(.btn), .head > a:not(.btn), .fpart-h a:not(.btn)')) if (vis(a) && shown(a)) add('heading-link', a, 'a text link on a heading row: an icon button with a tooltip');

  // 19. One selected look: the selection token's fill, ink text, weight 600, for every selected place or choice.
  const probe = document.createElement('span'); probe.style.cssText = 'background:var(--sel);color:var(--ink);position:absolute'; app.appendChild(probe);
  const SEL = getComputedStyle(probe).backgroundColor, INK = getComputedStyle(probe).color; probe.remove();
  const selected = [...app.querySelectorAll('a[aria-current=page], a[aria-current=true], [aria-current=step], [aria-pressed=true], [aria-selected=true], .segc label:has(:checked)')]
    .filter(el => vis(el) && shown(el) && !diagram(el) && !el.closest('.crumbs, .crumb'));
  for (const el of selected) { const s = getComputedStyle(el);
    const wholeRow = el.matches('.perf-row, .mct') && el.closest('.list') ? el.closest('li') : null;
    const paint = wholeRow ? getComputedStyle(wholeRow,'::before') : s;
    if (wholeRow && (!wholeRow.classList.contains('sel') || [paint.left,paint.right,paint.top,paint.bottom].some(side => side !== '0px') || s.boxShadow !== 'none')) add('selection-surface', el, 'highlight must cover the padded row and its chevron without an inner stripe');
    if (SEL === 'rgba(0, 0, 0, 0)' || paint.backgroundColor !== SEL || s.color !== INK || (+s.fontWeight < 600 && !el.matches('.fl-step, .wfsteps li'))) add('selection', el, 'selected as ' + s.backgroundColor + ' / ' + s.color + ' / ' + s.fontWeight + ', not the selection token (' + SEL + ')'); }

  // A selected box on a diagram (a map part of any kind, a workflow's step) has the same fill.
  for (const b of document.querySelectorAll('.mbox.sel')) if (vis(b) && getComputedStyle(b).backgroundColor !== SEL) add('selection', b, 'a selected map box as ' + getComputedStyle(b).backgroundColor + ', not the selection token');
  for (const r of document.querySelectorAll('.wstep.sel rect')) if (getComputedStyle(r).fill !== SEL) add('selection', r.parentElement, 'a selected step as ' + getComputedStyle(r).fill + ', not the selection token');

  // 19b. No page wider than the screen: nothing makes the whole page scroll sideways (a long path once did, on a phone).
  // (Against the width the check emulates: on a phone the browser widens its layout viewport, innerWidth too, to fit a
  // page that's too wide.)
  { const W = window.__laeWidth || window.innerWidth; if (document.documentElement.scrollWidth > W + 1) add('page-wide', main, 'the page is ' + document.documentElement.scrollWidth + 'px wide on a ' + W + 'px screen'); }

  // 20. A status is a thin outlined pill in its colour (the owner's choice, 6B): an outline, no fill of its own, no icon.
  for (const c of main.querySelectorAll('.chip, .st')) { if (!vis(c) || !shown(c) || diagram(c)) continue; const s = getComputedStyle(c);
    const filled = (rgba(s.backgroundColor) || [0, 0, 0, 0])[3] > 0, outlined = parseFloat(s.borderTopWidth) > 0 && s.borderTopStyle !== 'none' && !/^rgba\(0, 0, 0, 0\)$|^transparent$/.test(s.borderTopColor), glyph = [...c.querySelectorAll('svg')].some(vis);
    if (filled || !outlined || glyph) add('status-pill', c, [filled && 'a fill ' + s.backgroundColor, !outlined && 'no outline', glyph && 'an icon'].filter(Boolean).join(', ')); }

  // 21. A count beside a heading, tab or row is a number alone: its unit is in its tooltip and for screen readers.
  const visibleText = el => [...el.childNodes].map(n => n.nodeType === 3 ? n.textContent : n.nodeType === 1 && !n.matches('.sr') ? visibleText(n) : '').join('');
  for (const el of main.querySelectorAll('.n, .cnt, .panel-h > span, h2 > span, h3 > span, summary span, .tabs a > span')) { if (!vis(el) || !shown(el) || diagram(el)) continue;
    const t = visibleText(el).trim(); if (/^[\d,]+\s+(?!(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*$)[a-z]+$/i.test(t) && el.children.length === [...el.querySelectorAll('.sr')].length) add('count-unit', el, JSON.stringify(t) + ': the number alone, the unit in its tooltip'); }

  // 22. Actions in one card are told apart: no two buttons there share an accessible name. A row's own button ("Right",
  // "Not now", "Copy") names its row for screen readers; two that do the same thing to the same subject are one too many.
  const acts = [...main.querySelectorAll('button, a.btn')].filter(a => vis(a) && shown(a) && !diagram(a) && !a.closest('nav, .tabs, .crumbs, summary'));
  const accName = a => (a.getAttribute('aria-label') || a.innerText || '').trim().replace(/\s+/g, ' ').toLowerCase();
  const cardOf = a => a.closest('section, .panel, .page');
  for (let i = 0; i < acts.length; i++) for (let j = i + 1; j < acts.length; j++) { const a = acts[i], b = acts[j];
    if (accName(a) && cardOf(a) === cardOf(b) && accName(a) === accName(b)) { add('same-action', b, 'the same action as ' + name(a).slice(0, 60) + ', and nothing tells them apart'); break; } }

  // 23. No block of text that is only punctuation (a guide row once showed ":" alone).
  for (const el of main.querySelectorAll('p, dd, td, li, div, span')) { if (!vis(el) || !shown(el) || diagram(el) || el.children.length || el.closest('pre, code, .mono, .diff, .wfdiff')) continue;
    if (/^[\s:;,.·—–-]+$/.test(el.textContent) && el.textContent.trim()) add('punct-only', el, JSON.stringify(el.textContent.trim()) + ' alone'); }

  // 24. No column of the same icon button where a mouse can point: more than three shown at once down one list, each
  // with the same icon (a map button beside every connection row read as repeated UI; it shows on the row under the
  // mouse, and on touch, always).
  if (matchMedia('(hover: hover) and (pointer: fine)').matches) { const cols = new Map();
    for (const b of main.querySelectorAll('.btn.icon')) { const list = b.closest('ul, ol, .fbody'), use = b.querySelector('use')?.getAttribute('href');
      if (!list || !use || diagram(b) || !vis(b) || !shown(b) || closed.some(d => d.contains(b) && !d.querySelector(':scope > summary')?.contains(b))) continue;
      const k = [list, use, Math.round(b.getBoundingClientRect().left)]; let key = [...cols.keys()].find(x => x[0] === k[0] && x[1] === k[1] && x[2] === k[2]);
      if (!key) cols.set(key = k, []); cols.get(key).push(b); }
    for (const bs of cols.values()) if (bs.length > 3) add('icon-column', bs.at(-1), bs.length + ' identical icon buttons down one list, all shown'); }
  // 25. A button says its action in at most two words, a verb first ("Adopt", "Not now", "Show all"); what it acts on is
  // in the heading or text around it and in its accessible name. Checked on every button the page has, the sidebar's
  // and those in forms not open yet included; not on what only looks like a button because it is a row, a tab, a
  // heading, a status, a reference to a source or a box of a diagram (its words are the content it opens).
  const words = el => [...el.childNodes].map(n => n.nodeType === 3 ? n.textContent : n.nodeType === 1 && !n.matches('.sr, kbd, svg') && getComputedStyle(n).display !== 'none' ? words(n) : '').join(' ');
  for (const b of document.querySelectorAll('.app :is(button, a.btn, [role=button], input[type=submit], input[type=button])')) {
    if (diagram(b) || b.matches('[role=tab], .rowlink, .req > button, .fsec-t, .fpart-t, .frow[data-copypath][title="Copy path"], .trail > a[href], .mbox, .chip, .ref, .steplist button, .gnav button') || b.closest('.tabs, .segc, .seg-switch, .crumbs, .gsel')) continue;  // .gsel: the guide's section picker names the section shown, a choice, not an action
    const label = (b.matches('input') ? b.value : words(b)).trim().replace(/\s+/g, ' ');
    if (label.split(' ').filter(w => /[\p{L}\d]/u.test(w)).length > 2 && !BUTTON_WORDS_OK.some(re => re.test(label))) add('button-words', b, JSON.stringify(label) + ': at most two words, the subject in the text around it'); }

  // 26. Who does a step is an icon only (the owner's choice): never "You" or "Your agent" written beside it, and its
  // name in its tooltip and accessible name.
  for (const a of main.querySelectorAll('.actor')) { if (!vis(a) || !shown(a)) continue;
    if (!a.getAttribute('aria-label') || !a.getAttribute('title')) add('actor-words', a, 'an actor icon without its name in a tooltip and accessible name');
    if (words(a).trim()) add('actor-words', a, 'words inside an actor icon: ' + JSON.stringify(words(a).trim()));
    for (const n of [a.previousSibling, a.nextSibling]) { const t = (n?.textContent || '').trim(); if (/^(you|your agent|agent|your coding agent)$/i.test(t)) add('actor-words', a, JSON.stringify(t) + ' written beside an actor icon'); } }

  // 27. Four text sizes and two weights beyond regular (DESIGN.md, Type): 26 px page titles, 16 px section titles, 15 px
  // body, 13 px meta; 600 for titles, 500 for row titles and controls. Code, the logo and diagrams are drawn as they are.
  { const SIZES = [13, 15, 16, 26], WEIGHTS = [400, 500, 600], seen = new Set();
    for (const n of texts) { const el = n.parentElement; if (seen.has(el) || el.closest('svg, .flowwrap') || !main.contains(el) || el.closest('code, pre, kbd, .mono, .id, .brand, .pop')) continue; seen.add(el);
      const s = getComputedStyle(el), px = parseFloat(s.fontSize), w = +s.fontWeight;
      if (!SIZES.some(x => Math.abs(x - px) < 0.3)) add('type-size', el, px + 'px, not one of ' + SIZES.join(', '));
      else if (!WEIGHTS.includes(w)) add('type-weight', el, 'weight ' + w + ', not one of ' + WEIGHTS.join(', ')); } }

  // 28. A row that opens something is never an underlined link: the row is the target.
  for (const a of main.querySelectorAll('.rowlink, tr[data-href] a')) if (vis(a) && shown(a) && getComputedStyle(a).textDecorationLine.includes('underline')) add('underlined-row', a, 'an underlined row title');
  // 29. One alignment line per row: whatever trails a row's title (a count, a status, a chevron, a button, the last
  // cell, a Copy) is centred on the title's first line, within 2 px. A chevron drawn by the row itself (::after) is
  // measured where it is drawn.
  { const firstLine = el => { const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let t; while ((t = w.nextNode()) && (!t.textContent.trim() || t.parentElement.closest('.sr, kbd'))); if (!t) return null;
      const r = document.createRange(); r.selectNodeContents(t); const q = [...r.getClientRects()].find(x => x.width > 0); return q ? q.top + q.height / 2 : null; };
    const mid = el => { const r = el.getBoundingClientRect(); return r.top + r.height / 2; };
    const drawn = el => { const a = getComputedStyle(el, '::after'); if (!a.content || a.content === 'none' || a.position !== 'absolute' || !(parseFloat(a.borderRightWidth) > 0)) return null;
      const cb = getComputedStyle(el).position === 'static' ? el.offsetParent || el : el, r = cb.getBoundingClientRect(), s = getComputedStyle(cb); return r.top + parseFloat(s.borderTopWidth) + parseFloat(a.top) + parseFloat(a.marginTop) + parseFloat(a.height) / 2; };
    const ROWS = [['.list > li', 'li .t, li .rt, li > p, li > span, li', [':scope .feat-row > .cnt, :scope .feat-row > .chip, :scope .need-act, :scope > .rowlink > .cnt']],
      ['table.reqs tr[data-href]', 'td:nth-child(2)', [':scope > td:last-child']], ['.req > button', '.rt', [':scope .st-col > .st, :scope > .chev']],
      ['.panel-h', 'h2, h3', [':scope > :not(h2, h3, .sr)']], ['.cmdwrap', 'pre', [':scope > [data-copy-cmds]']], ['.next-in', '.next-t', [':scope > .btn']]];
    for (const [sel, titleSel, trail] of ROWS) for (const row of main.querySelectorAll(sel)) { if (!vis(row) || !shown(row) || diagram(row)) continue;
      const title = row.querySelector(titleSel) || row, line = firstLine(title); if (line == null) continue;
      const items = [...row.querySelectorAll(trail.join(', '))].filter(x => vis(x) && !title.contains(x) && x !== title).filter(x => x.getBoundingClientRect().top < line + 12)  // what wraps onto a line under the title (a phone) isn't beside it
        .map(x => [x, x.matches('td') ? firstLine(x) : mid(x)]);
      const own = drawn(sel.startsWith('table') ? row.lastElementChild : row); if (own != null) items.push([row, own]);
      for (const [x, c] of items) if (c != null && Math.abs(c - line) > 2) { add('row-align', x === row ? row : x, (c - line).toFixed(1) + 'px off the first line of ' + name(title).slice(0, 50) + (x === row ? ' (its chevron)' : '')); break; } } }

  // 30. At most two bordered surfaces nested (a section, an item in it): a framed box inside a framed box inside a
  // framed box is one frame too many. Controls (buttons, fields, pills, chips) aren't surfaces.
  { const framed = el => { const s = getComputedStyle(el); if (s.display.startsWith('inline') || el.matches('button, .btn, input, select, textarea, .chip, .st, .cnt, .pill, code, kbd, .segc, .opt, label, .whotag, .mchip, .tabs, .tabs *, .pop')) return false;
      return ['Top', 'Right', 'Bottom', 'Left'].every(k => parseFloat(s['border' + k + 'Width']) > 0 && s['border' + k + 'Style'] !== 'none' && !/^rgba\(0, 0, 0, 0\)$/.test(s['border' + k + 'Color'])); };
    for (const el of main.querySelectorAll('*')) { if (!vis(el) || !shown(el) || diagram(el) || !framed(el)) continue; let n = 0;
      for (let x = el.parentElement; x && x !== document.body; x = x.parentElement) if (framed(x)) n++;
      if (n >= 2) add('nested-frames', el, 'a framed box inside ' + n + ' framed boxes'); } }

  // 31. A divider spans its row and runs straight: a border on one side only (a row's separator) has no rounded ends,
  // which drew short curved strokes at the ends of the rows.
  for (const el of main.querySelectorAll('*')) { if (!vis(el) || !shown(el) || diagram(el)) continue; const s = getComputedStyle(el);
    const on = k => parseFloat(s['border' + k + 'Width']) > 0 && s['border' + k + 'Style'] !== 'none' && !/^rgba\(0, 0, 0, 0\)$/.test(s['border' + k + 'Color']);
    const sides = ['Top', 'Right', 'Bottom', 'Left'].filter(on); if (!sides.length || sides.length === 4) continue;
    const r = k => parseFloat(s['border' + k + 'Radius']) || 0;
    const curved = (sides.includes('Top') && (r('TopLeft') || r('TopRight'))) || (sides.includes('Bottom') && (r('BottomLeft') || r('BottomRight')));
    if (curved) add('divider', el, 'a ' + sides.join('/').toLowerCase() + ' divider with rounded ends'); }
  // 32. A universal action is its icon (Copy, Download, Export, Close, Back, Search, Filter, Undo, Edit, Delete,
  // Remove, Add, Settings, Show map, Show files, More), never the word; an icon button has a tooltip and a name.
  for (const b of document.querySelectorAll('.app :is(button, a.btn)')) { if (!vis(b) || !shown(b) || diagram(b) || b.closest('.tabs, .segc, .crumbs, .maptool, .mapctl, .zoomctl')) continue;
    const label = words(b).trim().replace(/\s+/g, ' ');
    if (!label && b.querySelector('svg') && (!b.getAttribute('aria-label') || !b.getAttribute('title'))) add('icon-name', b, 'an icon button without ' + (!b.getAttribute('aria-label') ? 'an accessible name' : 'a tooltip'));
    if (b.matches('#problem-form [data-shot-add]') && label === 'Add picture') continue;
    if (/^(copy|copy all|copy message|download|export|export guide|close|back|search|filter|undo|edit|delete|remove|remove picture|add|add picture|settings|show map|show files|more)$/i.test(label)) add('icon-word', b, JSON.stringify(label) + ' is a universal action: its icon, named in its tooltip'); }

  // 33. A set of actions is one set: buttons side by side share height, radius and font size; a bare text button never
  // sits beside a main button; a secondary button's words are at 7:1.
  for (const g of main.querySelectorAll('.actions, .review-act, .rec-act')) { const bs = [...g.children].filter(b => b.matches('.btn:not(.icon)') && vis(b)); if (bs.length < 2) continue;
    const key = b => { const s = getComputedStyle(b); return [Math.round(b.getBoundingClientRect().height), s.borderTopLeftRadius, s.fontSize].join('/'); };
    if (new Set(bs.map(key)).size > 1) add('button-set', g, 'buttons of ' + [...new Set(bs.map(key))].join(' and ') + ' (height/radius/font) in one set');
    const bare = b => { const s = getComputedStyle(b); return !(parseFloat(s.borderTopWidth) > 0 && !/^rgba\(0, 0, 0, 0\)$/.test(s.borderTopColor)) && !((rgba(s.backgroundColor) || [0, 0, 0, 0])[3] > 0); };
    if (bs.some(b => b.matches('.primary')) && bs.some(b => !b.matches('.primary') && bare(b))) add('button-set', g, 'a bare text button beside a main button');
    for (const b of bs) if (!b.matches('.primary')) { const [bg] = backOf(b), fg = rgba(getComputedStyle(b).color); if (bg && fg) { const r = ratio(fg, bg); if (r < 7) add('button-set', b, 'a secondary button’s words at ' + r.toFixed(2) + ':1, needs 7:1'); } } }
  // 34. Every list is the same row: rows that open something (a list's, History's, a table's) share their side padding,
  // their title's size and weight, and draw the same hover box (a fill behind the row, never an underline). Rows that
  // carry a button of their own (Not now) leave room above and below it, so their top padding is theirs.
  { const rows = [...main.querySelectorAll('.list > li:has(> .rowlink, .need .rowlink), .entry:has(.t a)')].filter(r => vis(r) && shown(r) && !diagram(r));
    const key = r => { const s = getComputedStyle(r), t = r.querySelector('.t'), ts = t && getComputedStyle(t), b = getComputedStyle(r, '::before');
      return [s.paddingLeft, s.paddingRight, ts ? ts.fontSize + ' ' + ts.fontWeight : '', b.content !== 'none' && b.position === 'absolute' ? 'box' : 'no box'].join(' | '); };
    const tops = new Set(rows.filter(r => !r.matches(':has(.need-act)')).map(r => getComputedStyle(r).paddingTop)); if (tops.size > 1) add('row-drift', rows[0], 'rows with top paddings of ' + [...tops].join(', '));
    const seen = new Map(); for (const r of rows) { const k = key(r); if (!seen.has(k)) seen.set(k, r); }
    if (seen.size > 1) { const [[k0], ...rest] = [...seen]; for (const [k, r] of rest) add('row-drift', r, 'a row of ' + k + ', where ' + name(seen.get(k0)).slice(0, 40) + ' is ' + k0); } }

  // 35. No row title is underlined under the mouse: the row's box says it opens.
  { const titles = [...main.querySelectorAll('.rowlink, .rowlink .t, .entry .t a, tr[data-href] a, .dgroup a')];
    for (const sheet of document.styleSheets) { let rules; try { rules = sheet.cssRules; } catch { continue; }
      for (const r of rules) { if (!r.selectorText || !r.selectorText.includes(':hover') || !/underline/.test(r.style.textDecoration + r.style.textDecorationLine)) continue;
        for (const sel of r.selectorText.split(',')) { const bare = sel.replace(/:hover/g, '').trim(); let hit; try { hit = titles.find(t => t.matches(bare)); } catch { continue; }
          if (hit) { add('hover-underline', hit, 'underlined under the mouse by ' + sel.trim()); break; } } } } }
  // ----- The visual gate's rules (local review, 4 Dec): the measurable form of the owner's complaints. -----
  const isFramed = el => { const s = getComputedStyle(el); if (s.display.startsWith('inline') || el.matches('button, .btn, input, select, textarea, .chip, .st, .cnt, .pill, code, kbd, .segc, .opt, label, .whotag, .mchip, .tabs, .tabs *, .pop, .mbox, .mbox *, .stepn, .trail a')) return false;
    return ['Top', 'Right', 'Bottom', 'Left'].every(k => parseFloat(s['border' + k + 'Width']) > 0 && s['border' + k + 'Style'] !== 'none' && !/^rgba\(0, 0, 0, 0\)$/.test(s['border' + k + 'Color'])); };
  const framedUp = el => { for (let x = el.parentElement; x && x !== main; x = x.parentElement) if (isFramed(x)) return x; return null; };
  const textRects = el => { const out = [], w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let t; while ((t = w.nextNode())) { if (!t.textContent.trim() || t.parentElement.closest('.sr, svg') || !vis(t.parentElement)) continue;
    const r = document.createRange(); r.selectNodeContents(t); out.push(...[...r.getClientRects()].filter(q => q.width > 1)); } return out; };
  // A framed element (a bordered button-like summary) or a name in inline code lines up by its box, not its text.
  const textLeft = el => { if (el.matches('summary') && parseFloat(getComputedStyle(el).borderLeftWidth) > 0) return el.getBoundingClientRect().left;
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let t; while ((t = w.nextNode())) { if (!t.textContent.trim() || t.parentElement.closest('.sr, svg, .cnt, .chip, .st, .btn, time') || !vis(t.parentElement)) continue;
    const code = t.parentElement.closest('code, .incode'); if (code && el.contains(code)) return code.getBoundingClientRect().left;
    const r = document.createRange(); r.selectNodeContents(t); const q = [...r.getClientRects()].find(x => x.width > 0); if (q) return q.left; } return null; };

  // G4. Table cells: one vertical-align per row, and their first lines centred within 1 px (cells side by side).
  for (const tr of main.querySelectorAll('table tr')) { if (!vis(tr) || !shown(tr) || diagram(tr)) continue; const tds = [...tr.children].filter(vis); if (tds.length < 2) continue;
    const top0 = tds[0].getBoundingClientRect().top; if (!tds.every(td => Math.abs(td.getBoundingClientRect().top - top0) < 2)) continue;
    if (new Set(tds.map(td => getComputedStyle(td).verticalAlign)).size > 1) { add('table-cells', tr, 'cells with different vertical-align'); continue; }
    // Where each cell's first line sits: its content top plus half its line (the line every inline in it shares).
    const c = tds.filter(td => td.textContent.trim()).map(td => { const s = getComputedStyle(td), lh = parseFloat(s.lineHeight) || parseFloat(s.fontSize) * 1.2; return td.getBoundingClientRect().top + parseFloat(s.borderTopWidth) + parseFloat(s.paddingTop) + lh / 2; });
    if (c.length > 1 && Math.max(...c) - Math.min(...c) > 1.5) add('table-cells', tr, 'first lines ' + (Math.max(...c) - Math.min(...c)).toFixed(1) + 'px apart'); }

  // G5. Stacked edges: cards stacked one above another (and a toolbar above its card), and framed siblings in one card,
  // share their left and right edges within 1 px.
  { const tops = [...main.querySelectorAll('.page > *, .page > .stack > *, .page > div > .panel, .coll, .gread > .gsect > .panel')].filter(e => vis(e) && shown(e) && !diagram(e) && (isFramed(e) || e.matches('.coll')) && !framedUp(e));
    const pairs = (xs, why) => { for (let i = 0; i < xs.length; i++) for (let j = 0; j < xs.length; j++) { if (i === j) continue; const a = xs[i].getBoundingClientRect(), b = xs[j].getBoundingClientRect();
      if (b.top < a.bottom - 1 || b.top - a.bottom > 40) continue; const ov = Math.min(a.right, b.right) - Math.max(a.left, b.left); if (ov < Math.min(a.width, b.width) * 0.5) continue;
      if (Math.abs(a.left - b.left) > 1 || Math.abs(a.right - b.right) > 1) { add('stacked-edges', xs[j], why + ': ' + Math.round(b.left) + '–' + Math.round(b.right) + ' under ' + Math.round(a.left) + '–' + Math.round(a.right)); return; } } };
    pairs(tops, 'a card not level with the one above it');
    for (const card of main.querySelectorAll('.panel')) { if (!vis(card) || !shown(card) || diagram(card)) continue; const kids = [...card.querySelectorAll('*')].filter(e => vis(e) && isFramed(e) && framedUp(e) === card && !e.matches('li, tr, td, .req, .qcard'));
      pairs(kids, 'a framed box in one card not level with the one above it'); } }

  // G6. Inner inset: a disclosure's or a heading row's text starts where its card's text starts; a card's first child is
  // as far from its top as from its sides (within 4 px).
  for (const card of main.querySelectorAll('.panel')) { if (!vis(card) || !shown(card) || diagram(card) || card.matches('.mappanel, .canvaswrap, .fsec, .nextstep') || card.querySelector(':scope > .steps, :scope > div > .steps, :scope > .flowwrap')) continue;
    const own = [...card.querySelectorAll('summary, .panel-h, p, h2, h3, dl')].filter(e => vis(e) && shown(e) && framedUp(e) === card && !e.closest('li, td, .req, .qcard, .rec-side, .verrow, .need, .entry, .gnav'));
    const base = own.find(e => e.matches('.panel-h, h2, h3, p'));
    const x0 = base && textLeft(base);
    if (x0 != null) for (const d of card.querySelectorAll('details:is(.more, .tech, .card) > summary')) { if (!vis(d) || !shown(d) || framedUp(d.parentElement) !== card || d.closest('li, td, dd, .entry, .req, .review-item')) continue; const x = textLeft(d); if (x != null && Math.abs(x - x0) > 1) { add('inner-inset', d, 'its text at ' + Math.round(x) + ', the card’s at ' + Math.round(x0)); break; } }
    const r = card.getBoundingClientRect(), first = [...card.children].find(vis); if (!first || card.matches('details') || first.matches('img, .seg, .canvaswrap, table')) continue;
    const tx = textLeft(card), ty = (() => { const w = document.createTreeWalker(card, NodeFilter.SHOW_TEXT); let t; while ((t = w.nextNode()) && (!t.textContent.trim() || !vis(t.parentElement))); if (!t) return null; const rg = document.createRange(); rg.selectNodeContents(t); const q = [...rg.getClientRects()][0]; return q ? q.top : null; })();
    if (tx != null && ty != null) { const cs = getComputedStyle(card), pad = parseFloat(cs.paddingLeft), side = pad > 0 ? pad + parseFloat(cs.borderLeftWidth) : tx - r.left, top = ty - r.top; if (top < side - 4 - 6 || top < 10) add('inner-inset', card, 'its first text ' + top.toFixed(0) + 'px from the top, ' + side.toFixed(0) + 'px from the side'); } }

  // G8. Controls on one line: sibling tabs, switches and buttons in one bar centre within 1 px; a borderless button that
  // starts a line starts its words where the text above starts.
  for (const bar of main.querySelectorAll('.wfbar, .actions, .review-act, .rec-act, .coll, .head > .actions, .flowhead .actions')) { if (!vis(bar) || !shown(bar) || diagram(bar)) continue;
    const kids = [...bar.children].filter(k => vis(k) && k.matches('button, a.btn, .tabs, .seg-switch, .segc, input, select, .sortgrp'));
    const lines = []; for (const k of kids) { const r = k.getBoundingClientRect(), m = r.top + r.height / 2; const l = lines.find(x => Math.abs(x[0] - m) < r.height / 2); if (l) l[1].push(m); else lines.push([m, [m]]); }
    for (const [, ms] of lines) if (ms.length > 1 && Math.max(...ms) - Math.min(...ms) > 1) { add('controls-line', bar, 'controls on one line centred ' + (Math.max(...ms) - Math.min(...ms)).toFixed(1) + 'px apart'); break; } }
  for (const b of main.querySelectorAll('.btn.quiet:not(.icon)')) { if (!vis(b) || !shown(b) || diagram(b)) continue; const host = b.parentElement, prev = host.previousElementSibling;
    if (!prev || [...host.children].find(vis) !== b || host.textContent.trim().indexOf(b.textContent.trim()) !== 0 || !vis(prev)) continue;
    const above = textLeft(prev), mine = textLeft(b); if (above == null || mine == null) continue;
    if (Math.abs(mine - above) > 1 && Math.abs(prev.getBoundingClientRect().left - host.getBoundingClientRect().left) < 2) add('quiet-inset', b, 'its words at ' + Math.round(mine) + ', the text above at ' + Math.round(above)); }

  // G9. Wraps: no label in a button, chip, tab, dt or th takes two lines on a wide screen (a file row is a row, whose
  // description may wrap); no short text ends with one
  // word alone on its last line; no toolbar badge sits alone on a line.
  if ((window.__laeWidth || innerWidth) > 700) for (const el of main.querySelectorAll('button, a.btn, .chip, .st, .tabs a, dt, th')) { if (!vis(el) || !shown(el) || diagram(el) || el.matches('.rowlink, .req > button, .fsec-t, .fpart-t, .qtoggle, .steplist button, .frow')) continue;
    const qs = textRects(el); if (!qs.length) continue; const h = Math.max(...qs.map(q => q.height)), ys = [...new Set(qs.map(q => Math.round(q.top + q.height / 2)))].sort((a, b) => a - b);
    if (ys.at(-1) - ys[0] > h * 0.8) add('label-wrap', el, 'its label takes two lines'); }
  for (const el of main.querySelectorAll('h1, h2, h3, p, li, dd, summary:not(.frow), .t, .frow .fr, .frow .fwhere, .evsource')) { if (!vis(el) || !shown(el) || diagram(el) || el.closest('pre, code, .mono, td, .chip') || el.querySelector('.cnt, .chip, .btn, ul, ol, p, .evsource, .frow')) continue; const t = words(el).trim().replace(/\s+/g, ' '); if (t.length < 20 || t.length > 160) continue;
    if (/\u00a0/.test(words(el).trim().split(/[^\S\u00a0]+/).at(-1))) continue;  // its last words are joined by a no-break space, so they share the last line as the page means them to
    const lastCode = [...el.querySelectorAll('code, .incode, .mono')].at(-1); if (lastCode && t.endsWith(lastCode.textContent.trim())) continue;  // a name ends it, and names don't break
    const qs = textRects(el); if (!qs.length) continue; const h = Math.max(...qs.map(q => q.height)); const ys = [...new Set(qs.map(q => Math.round((q.top + q.height / 2) / (h * 0.5))))].sort((a, b) => a - b); if (ys.length < 2) continue;
    const lastY = Math.max(...qs.map(q => q.top + q.height / 2)), w = qs.filter(q => q.top + q.height / 2 > lastY - h * 0.4).reduce((a, q) => a + q.width, 0), lastWord = t.split(' ').at(-1), words_ = t.split(' ');
    const px = parseFloat(getComputedStyle(el).fontSize); if (qs.some(q => q.top + q.height / 2 < lastY - h * 0.5) && w < lastWord.length * px * 0.62 + 4 && words_.length > 3) add('orphan', el, JSON.stringify(lastWord) + ' alone on its last line'); }
  for (const c of main.querySelectorAll('.coll .count, .coll .cnt')) { if (!vis(c) || !shown(c)) continue; const bar = c.closest('.coll'), r = c.getBoundingClientRect();
    const others = [...bar.querySelectorAll('input, button, select')].filter(vis).map(x => x.getBoundingClientRect()); if (others.length && !others.some(o => o.top < r.bottom && o.bottom > r.top)) add('badge-alone', c, 'a toolbar badge on a line of its own'); }

  // G10. Overlap and clipping: a toolbar over the canvas covers no part; nothing square paints over a rounded corner;
  // nothing in a sideways-scrolling box is cut without a cue.
  for (const bar of document.querySelectorAll('.mapctl')) { if (!vis(bar)) continue;
    const b = bar.getBoundingClientRect(), canvas = bar.closest('.canvaswrap').querySelector('.canvas'), cv = canvas.getBoundingClientRect();
    const parts = [...canvas.querySelectorAll('.mbox')].map(part => [part, part.getBoundingClientRect()]);
    if (parts.some(([, r]) => r.left < cv.left - 1 || r.right > cv.right + 1 || r.top < cv.top - 1 || r.bottom > cv.bottom + 1)) continue;
    for (const [part, r] of parts) {
      if (r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top) { add('overlap', bar, 'covers ' + name(part).slice(0, 40)); break; } } }
  for (const link of main.querySelectorAll('.trail a')) { if (!vis(link) || !shown(link)) continue;
    const border = rgba(getComputedStyle(link).borderTopColor);
    if (!border || border[3] === 0) add('link-affordance', link, 'a related-record link loses its outline in this container'); }
  for (const p of main.querySelectorAll('.panel')) { if (!vis(p) || !shown(p)) continue; const s = getComputedStyle(p), rad = parseFloat(s.borderBottomLeftRadius); if (!rad || s.overflow !== 'visible') continue; const r = p.getBoundingClientRect();
    for (const c of p.querySelectorAll(':scope > *, :scope > * > *')) { if (!vis(c)) continue; const cs = getComputedStyle(c), q = c.getBoundingClientRect(); if (!((rgba(cs.backgroundColor) || [0, 0, 0, 0])[3] > 0) && !(parseFloat(cs.borderBottomWidth) > 0 && cs.borderBottomStyle !== 'none')) continue;
      const corner = (q.bottom > r.bottom - rad / 2 || q.top < r.top + rad / 2) && (q.left < r.left + rad / 2 || q.right > r.right - rad / 2);
      if (corner && !(parseFloat(cs.borderBottomLeftRadius) || parseFloat(cs.borderTopLeftRadius) || parseFloat(cs.borderBottomRightRadius))) { add('corner', c, 'square corners over the rounded corner of ' + name(p).slice(0, 40)); break; } } }
  for (const el of main.querySelectorAll('pre, .tabs, .gnav, table, .scrollx')) { if (!vis(el) || !shown(el) || diagram(el)) continue; const s = getComputedStyle(el);
    if (!/auto|scroll/.test(s.overflowX) || el.scrollWidth <= el.clientWidth + 2) continue; if (s.maskImage !== 'none' || s.webkitMaskImage && s.webkitMaskImage !== 'none' || el.matches('.cue')) continue; add('clipped', el, 'scrolls sideways (' + el.scrollWidth + ' in ' + el.clientWidth + 'px) with no cue'); }
  closed.forEach(d => { d.open = false; });
  return out;
})()`;

/* ----- focus after a mouse press: never a ring unless the browser says the focus came from a keyboard ----- */
const CONTROLS = `button, a.btn, a.nav, .tabs a, .seg-switch a, .chipbtn, select, summary, .segc label, label.opt, .dropzone`;
const ring = `el => { const s = getComputedStyle(el); return (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 ? s.outlineColor + ' ' + s.outlineWidth : '') + '|' + s.boxShadow; }`;
async function focusChecks(tested) {
  const found = [];
  const list = await run(`(() => { const sig = el => el.tagName + '.' + [...el.classList].sort().join('.') + (el.type ? ':' + el.type : '');
    return [...document.querySelectorAll('#main :is(${CONTROLS})')].filter(el => { const r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2 && !el.closest('[hidden], .canvas') && !el.disabled; })
      .map((el, i) => { el.dataset.lintFocus = i; return [i, sig(el)]; }); })()`);
  for (const [i, sig] of list) {
    if (tested.has(sig)) continue; tested.add(sig);
    const at = await run(`(() => { const el = document.querySelector('[data-lint-focus="${i}"]'); if (!el) return null; el.scrollIntoView({block:'center'}); document.activeElement?.blur();
      const r = el.getBoundingClientRect(), f = ${ring}; window.__before = [f(el), f(el.closest('label, .segc, .opt, .dropzone') || el)]; return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
    if (!at) continue;
    // Pressed, then released away from it, so nothing is clicked (a click would act: approve, save, go somewhere).
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: at[0], y: at[1] });
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: at[0], y: at[1], button: 'left', clickCount: 1 });
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 1, y: 1, button: 'left' });
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: 1, y: 1, button: 'left', clickCount: 1 });
    // A label focuses its hidden radio on click only, which is safe: choosing the option already chosen changes nothing.
    if (/^LABEL/.test(sig)) await run(`(() => { const l = document.querySelector('[data-lint-focus="${i}"]'), r = l && l.querySelector('input'); if (r && r.checked) l.click(); })()`);
    const bad = await run(`(() => { const el = document.querySelector('[data-lint-focus="${i}"]'); if (!el) return null; const a = document.activeElement, f = ${ring};
      if (!a || a === document.body || a.matches(':focus-visible')) return null;
      const wrap = el.closest('label, .segc, .opt, .dropzone') || el, now = [f(el), f(wrap)];
      return now[0] !== window.__before[0] || now[1] !== window.__before[1] ? (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 40) + ' :: ' + now.join(' / ') : null; })()`);
    if (bad) found.push({ rule: 'focus-after-click', el: sig, msg: 'a ring after a mouse press: ' + bad });
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  }
  // A click on a part of the map selects it; neither the part nor the map around it gains a box.
  const box = await run(`(() => { const b = document.querySelector('#canvas .mbox:not(.sel)'); if (!b) return null; document.activeElement?.blur(); const f = ${ring}, cv = document.getElementById('canvas');
    window.__before = [f(cv), f(b)]; const r = b.getBoundingClientRect(); return [r.left + r.width / 2, r.top + Math.min(r.height / 2, 20), b.dataset.part]; })()`);
  if (box && !tested.has('canvas-click')) { tested.add('canvas-click');
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: box[0], y: box[1], button: 'left', clickCount: 1 });
    await sleep(150);
    const bad = await run(`(() => { const f = ${ring}, cv = document.getElementById('canvas'), b = document.querySelector('#canvas .mbox[data-part="${box[2]}"]'); if (!cv || !b) return null;
      const now = [f(cv), b.matches(':focus-visible') ? window.__before[1] : f(b)]; return now[0] !== window.__before[0] ? 'the map :: ' + now[0] : null; })()`);
    if (bad) found.push({ rule: 'focus-after-click', el: 'DIV.canvas', msg: 'a box around the map after a click on a part: ' + bad }); }
  return found;
}

/* ----- selecting an item in a list: nothing below it moves, and the mouse on it doesn't hide that it's selected ----- */
async function selectChecks(tested) {
  const found = [];
  for (const sel of ['[data-fstep][tabindex]', '#canvas .mbox']) {
    if (tested.has('select:' + sel)) continue;
    const at = await run(`(() => { const items = [...document.querySelectorAll(${JSON.stringify(sel)})].filter(e => e.getBoundingClientRect().width > 2 && !e.matches('.sel, [aria-current], [aria-pressed="true"]'));
      const it = items[0]; if (!it) return null; it.scrollIntoView({block: 'center'}); const all = [...document.querySelectorAll(${JSON.stringify(sel)})], last = all.at(-1);
      // Pressed on its words, not on a link inside it.
      window.__last = last === it ? null : last.getBoundingClientRect().top + scrollY; const r = (it.querySelector('.fl-say, .mt') || it).getBoundingClientRect();
      it.dataset.lintSel = '1'; return [r.left + Math.min(r.width / 2, 40), r.top + Math.min(r.height / 2, 9)]; })()`);
    if (!at) continue; tested.add('select:' + sel);
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: at[0], y: at[1], button: 'left', clickCount: 1 });
    await sleep(250);
    // Find the item again (selecting may draw the list anew), by its position.
    const after = await run(`(() => { const all = [...document.querySelectorAll(${JSON.stringify(sel)})], it = document.elementFromPoint(${at[0]}, ${at[1]})?.closest(${JSON.stringify(sel)});
      if (!it) return null; it.dataset.lintSel = '1'; const last = all.at(-1);
      return { moved: window.__last == null || last === it ? 0 : last.getBoundingClientRect().top + scrollY - window.__last, bg: getComputedStyle(it).backgroundColor, selected: it.matches('.sel, [aria-current], [aria-pressed="true"]') }; })()`);
    if (!after) continue;
    if (sel.startsWith('[data-fstep]') && Math.abs(after.moved) > 1) found.push({ rule: 'layout-shift', el: sel, msg: 'selecting an item moved the rows below it by ' + after.moved.toFixed(0) + 'px' });
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 1, y: 1 }); await sleep(150);
    const away = await run(`(() => { const it = document.querySelector('[data-lint-sel]'); return it ? getComputedStyle(it).backgroundColor : null; })()`);
    if (after.selected && away && away !== after.bg) found.push({ rule: 'hover-over-selected', el: sel, msg: 'the mouse on a selected item turns its background ' + after.bg + ' from ' + away });
    // A control inside the selected item keeps 8 px from its edges.
    const near = await run(`(() => { ${INSET}; const it = document.querySelector('[data-lint-sel]'); if (!it) return []; const out = [];
      insetFindings(it, c => c.getBoundingClientRect().width > 0, (rule, el, msg) => out.push(msg)); return out; })()`);
    for (const m of near || []) found.push({ rule: 'edge-inset', el: sel, msg: 'in a selected item, a control ' + m });
  }
  return found;
}

/* ----- hover (visual gate rule 7): a row's fill under the mouse is one rectangle, its badges still visible on it ----- */
async function hoverChecks(tested){
  const found = [];
  for (const sel of ['.list > li:has(.rowlink)', 'table.reqs tr[data-href]', '.entry:has(.t a)']) {
    if (tested.has('hover:' + sel)) continue;
    const at = await run(`(() => { const r = [...document.querySelectorAll('#main ${sel}')].find(x => { const q = x.getBoundingClientRect(); return q.width > 2 && q.top > 60 && q.bottom < innerHeight - 10; }); if (!r) return null;
      r.dataset.lintHover = '1'; const q = r.getBoundingClientRect(); return [q.left + 30, q.top + q.height / 2]; })()`);
    if (!at) continue; tested.add('hover:' + sel);
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: at[0], y: at[1] }); await sleep(120);
    const bad = await run(`(() => { const row = document.querySelector('[data-lint-hover]'); if (!row) return null; delete row.dataset.lintHover;
      const rgba = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v[3] ?? 1]; };
      const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
      const fill = [getComputedStyle(row, '::before').backgroundColor, getComputedStyle(row).backgroundColor].map(rgba).find(c => c && c[3] > 0); if (!fill) return 'no fill under the mouse';
      const out = []; for (const el of row.querySelectorAll('*')) { const c = rgba(getComputedStyle(el).backgroundColor); if (!c || c[3] === 0 || el.matches('.cnt, .chip, .st, .btn, .btn *, code, kbd, .seg, .seg *, img, svg *')) continue; out.push(el.tagName.toLowerCase() + '.' + el.className + ' paints its own fill'); break; }
      for (const b of row.querySelectorAll('.cnt')) { const c = rgba(getComputedStyle(b).backgroundColor); if (!c) continue; const x = lum(c), y = lum(fill), r = (Math.max(x, y) + .05) / (Math.min(x, y) + .05); if (r < 1.15) { out.push('a count badge at ' + r.toFixed(2) + ':1 on the hover fill'); break; } }
      return out.join('; '); })()`);
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 1, y: 1 });
    if (bad) found.push({ rule: 'hover-fill', el: sel, msg: bad });
  }
  return found;
}

/* ----- the crawl ----- */
// A kind of page: its section, its depth and its last word when that is a tab ("plan"), not a record's id.
const kindOf = h => { const s = h.replace(/^#\/?/, '').split('/'), last = s.at(-1); return [s[0], s.length, s.length > 1 && /^[a-z]{2,11}$/.test(last) ? last : ''].join(':'); };
const PER_KIND = 2, MAX_ROUTES = 140;
async function settle() { await sleep(60); for (let i = 0; i < 30; i++) { if (await run(`!document.querySelector('.mstage:not(.placed)')`)) break; await sleep(50); } await sleep(40); }
async function visit(route) { errors.length = 0; await run(`location.hash = ${JSON.stringify(route)}`); await settle(); }
const linksHere = () => run(`[...document.querySelectorAll('#main a[href^="#/"], #side a[href^="#/"]')].map(a => a.getAttribute('href').split('?')[0])`);

let findings = 0;
const report = (route, mode, xs) => { for (const f of xs) { findings++; console.log(`FAIL ${f.rule} ${route} @${mode} :: ${f.el} ${f.msg}`); } };
const routes = [], kinds = new Map();
const width = w => send('Emulation.setDeviceMetricsOverride', { width: w, height: w > 700 ? 900 : 844, deviceScaleFactor: 1, mobile: w < 700 });
const theme = t => send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: t }] });

for (const w of [1440, 390]) {
  await width(w); await theme('light');
  const navigation = new Promise(resolve => { pageLoaded = resolve; });
  if (w === 1440) await send('Page.navigate', { url: login });
  else await send('Page.reload');
  await navigation;
  await loaded(); await sleep(200);
  if (w === 1440) {
    // Seeds: the sidebar, and a search for a word the project uses. The rest is followed from the pages themselves.
    const word = await run(`(D.features[0]?.title || D.project.name || 'the').split(/\\s+/).find(x => x.length > 3) || 'the'`);
    const queue = [...await linksHere(), '#/search/' + encodeURIComponent(word.toLowerCase())];
    const take = h => { if (routes.includes(h) || routes.length >= MAX_ROUTES) return; const k = kindOf(h), n = kinds.get(k) || 0; if (n >= PER_KIND) return; kinds.set(k, n + 1); routes.push(h); };
    queue.forEach(take);
    for (let i = 0; i < routes.length; i++) { await visit(routes[i]); (await linksHere()).forEach(take); }
    // Every page the router knows, even one nothing links to in this project (an update for a client, without one).
    const known = await run(`[...new Set([...render.toString().matchAll(/route === '(\\w+)'/g)].map(m => m[1]))]`);
    const reached = new Set(routes.map(r => r.replace(/^#\/?/, '').split('/')[0]));
    for (const k of known) if (!reached.has(k)) { routes.push('#/' + k); reached.add(k); }
    console.log(`ROUTES ${routes.length}: ${routes.join(' ')}`);
  }
  // Skip to content focuses the page, leaves the address as it was, and clears the logo when it shows.
  {
    await visit('#/home');
    const bad = await run(`(() => { const s = document.querySelector('.skip'); s.focus(); const r = s.getBoundingClientRect(), logo = document.querySelector(matchMedia(PHONE).matches ? '.top' : '.brand').getBoundingClientRect();
      return r.right > logo.left && r.left < logo.right && r.bottom > logo.top && r.top < logo.bottom ? 'it covers the logo' : ''; })()`);
    for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, ...(type === 'keyDown' ? { text: '\r' } : {}) });
    await settle();
    const after = await run(`[location.hash, document.activeElement.id, document.getElementById('main').innerText.includes('Page not found')]`);
    if (bad || after[0] !== '#/home' || after[1] !== 'main' || after[2]) { findings++; console.log(`FAIL skip-link #/home @${w} :: ${bad} ${JSON.stringify(after)}`); }
  }
  const tested = new Set();
  for (const t of ['light', 'dark']) { const tested2 = new Set();
    await theme(t);
    for (const route of routes) {
      await visit(route);
      const mode = `${w} ${t}`;
      await run(`window.__laeWidth = ${w}`);
      report(route, mode, await run(LINT));
      if (shots) {
        const height = Math.min(5000, await run('document.documentElement.scrollHeight'));
        const clip = { x: 0, y: 0, width: w, height, scale: 1 };
        const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip });
        const name = route.slice(2).replace(/[^\w-]+/g, '_') || 'home';
        writeFileSync(join(shots, [name, w, t].join('-') + '.png'), Buffer.from(shot.result.data, 'base64'));
      }
      if (t === 'light') report(route, mode, await focusChecks(tested));
      if (t === 'light') report(route, mode, await selectChecks(tested));
      report(route, mode, await hoverChecks(tested2));
      if (errors.length) { findings++; console.log(`FAIL script-error ${route} @${mode} :: ${errors.join(' | ')}`); }
    }
  }
}
console.log(`DONE ${routes.length} routes × 4 views, ${findings} findings`);
ws.close();
process.exit(findings ? 1 : 0);
