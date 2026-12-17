// Workflows.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ----- workflows (workflows.md §8, §9) ----- */
const WFS = () => D.workflows || [];
const wfOf = id => WFS().find(w => w.id === id);
const procedures = () => D.flows.filter(fl => fl.kind === 'Work procedure');
const systemFlows = () => D.flows.filter(fl => fl.kind !== 'Work procedure');
const usesWords = n => n ? plural(n, 'recorded use') : 'No recorded uses yet';
// What a refresh keeps: per workflow, the step last shown, the diagram's scroll position, how far down the page was
// scrolled and notes not sent yet; and whether the owner reads flows as a Map or as Steps. The address carries the
// step as well, so Back returns to it.
const WFKEEP = 'lae-workflows';
UI.wf = (() => { const blank = {sel:{}, cam:{}, notes:{}, open:{}, y:{}}; try { return {...blank, ...JSON.parse(sessionStorage.getItem(WFKEEP) || '{}')}; } catch { return blank; } })();
// Map or Steps: on a phone Steps unless the owner chose the map there (a map's lanes are mostly empty at that width);
// a choice made at one width isn't taken to the other.
const wfNarrow = () => matchMedia('(max-width: 700px)').matches;
const wfView = () => UI.wf[wfNarrow() ? 'viewNarrow' : 'view'] || (wfNarrow() ? 'steps' : 'map');
const setFlowView = v => { UI.wf[wfNarrow() ? 'viewNarrow' : 'view'] = v; wfKeep(); render(true); };
// A refusal shows once, beside the version row whose button was pressed: {row: 'waiting' | 'inuse' | 'aside', text}.
UI.wfRefused = {};
const wfKeep = () => { try { sessionStorage.setItem(WFKEEP, JSON.stringify(UI.wf)); } catch {} };
let wfKeepTimer;
addEventListener('scroll', () => { const [r, id] = location.hash.replace(/^#\/?/, '').split('/');
  if (r !== 'workflows' || !id || lastRoute !== 'workflows') return;
  UI.wf.y[id] = Math.round(scrollY); clearTimeout(wfKeepTimer); wfKeepTimer = setTimeout(wfKeep, 200); }, {passive:true});
// While a version waits, the page shows it (it's what the owner decides on); otherwise the version in use. A draft
// the agent hasn't proposed yet isn't shown as if it were in use, and a retired workflow shows the version it retired.
const wfShown = w => w.waiting ? w.steps : w.installed ? w.installedSteps
  : w.versions.find(v => v.version === (w.retired?.version || w.latestApproved))?.steps || w.steps;
const wfChanged = w => new Set(w.waiting && w.installed ? w.changes.filter(c => c.step).map(c => c.step) : []);
const branchText = b => 'back_to' in b ? `If ${rich(b.if)} → back to step ${b.back_to}` : `If ${rich(b.if)} → ${b.who ? `${esc(b.who)} ${rich(lc(b.text))}` : rich(b.text)}`;
const stepWords = t => t.replace(/^\[([^\]]*)\]\s*(.)/, (_, who, c) => who ? `${who} ${c.toLowerCase()}` : c);
function wfNeedWhy(w){
  if (!w.installed) return w.run === 'on-request' ? 'Only when you ask for it' : `When ${rich(w.when)}`;
  return `Version ${w.waiting.version}${w.changes.some(c => c.kind === 'consequential') ? ' · changes what leaves this computer' : ''}`;
}
// Only the words that differ are marked, so a step that gained a branch doesn't read as rewritten.
function diffWords(a, b){
  if (!a || !b) return a ? `<del>${esc(a)}</del>` : `<ins>${esc(b)}</ins>`;
  const x = a.split(' '), y = b.split(' ');
  let i = 0; while (i < x.length && i < y.length && x[i] === y[i]) i++;
  let j = 0; while (j < x.length - i && j < y.length - i && x[x.length - 1 - j] === y[y.length - 1 - j]) j++;
  const part = (ws, tag) => ws.length ? (tag ? `<${tag}>${esc(ws.join(' '))}</${tag}>` : esc(ws.join(' '))) : '';
  return [part(x.slice(0, i)), part(x.slice(i, x.length - j), 'del'), part(y.slice(i, y.length - j), 'ins'), part(x.slice(x.length - j))].filter(Boolean).join(' ');
}
/* What changed between two versions, one line per step, steps whose consequential lines changed first (workflows.md
   §1): those say what leaves this computer, and when. `steps` is the newer version's. For the version waiting for
   approval, `w` adds when the agent would use it, said as its effect, and the exact changes to its instructions. */
function wfChanges(changes, steps, w){
  const by = new Map(); changes.filter(c => c.step).forEach(c => by.set(c.step, [...(by.get(c.step) || []), c]));
  const lines = [...by].sort(([a, x], [b, y]) => (y.some(c => c.kind === 'consequential') - x.some(c => c.kind === 'consequential')) || a - b).map(([n, cs]) => {
    const text = cs.find(c => c.kind === 'step'), s = steps.find(x => x.n === n), field = f => cs.find(c => c.kind === 'consequential' && c.field === f);
    const what = !text ? '' : !text.was ? `<ins>New: ${rich(stepWords(text.now))}</ins>` : !text.now ? `<del>${rich(stepWords(text.was))}</del> <span class="soft">removed</span>` : diffWords(stepWords(text.was), stepWords(text.now));
    const leaves = !field('does') && !field('stop') ? '' : !s || !s.does ? `<span class="lvline">${icon('leaves')}<span>No longer leaves this computer</span></span>`
      : `<span class="lvline">${icon('leaves')}<span>${text && !text.was ? rich(cap(s.does)) : field('does') ? diffWords(cap(field('does').was), cap(s.does)) : rich(cap(s.does))}, only after ${text && !text.was ? rich(s.stop) : field('stop') ? diffWords(field('stop').was, s.stop) : rich(s.stop)}</span></span>`;
    return `<li><span class="what">Step ${n}</span><span class="diff">${[what, leaves].filter(Boolean).join('<br>')}</span></li>`; });
  const run = changes.find(c => c.kind === 'run'), words = v => v === 'on-request' ? 'only when you ask' : 'when the situation comes up';
  if (w) {
    if (w.trigger) lines.push(`<li><span class="what">When</span><span>${rich(w.trigger)}</span></li>`);
    if (w.wording) lines.push(`<li class="wording"><span class="what"></span><span>${wfWording(w)}</span></li>`);
  } else {
    if (run) lines.push(`<li><span class="what">When</span><span class="diff">Your agent uses it <del>${words(run.was)}</del> <ins>${words(run.now)}</ins></span></li>`);
    if (!lines.length && changes.length) lines.push('<li><span class="what"></span><span>Only your agent’s instructions change.</span></li>');
  }
  return lines.length ? `<ul class="wfchanges">${lines.join('')}</ul>` : '';
}
// The instructions' exact wording, the version in use against the one waiting: each changed stretch with a little
// context, a removed line marked − and struck through, an added one marked +.
function wfWording(w){
  const {added, removed, hunks} = w.wording, k = 'wfwording:' + w.id;
  const counts = [added && plural(added, 'line') + ' added', removed && plural(removed, 'line') + ' removed'].filter(Boolean).join(', ');
  const line = ([op, t]) => op === '+' ? `<ins>+ ${esc(t)}</ins>` : op === '-' ? `<del>− ${esc(t)}</del>` : `<span>  ${esc(t)}</span>`;
  return `<details class="more" data-keep="${k}" ${UI.openGroups[k] ? 'open' : ''}><summary>Your agent’s instructions: ${counts}</summary>
    <pre class="wfdiff">${hunks.map(h => h.map(line).join('')).join('<span class="gap">⋯</span>')}</pre></details>`;
}
function wfLanes(steps){
  const who = [...new Set(steps.flatMap(s => [s.who, ...s.branches.filter(b => !('back_to' in b)).map(b => b.who || s.who)]))];
  const rank = w => ({you:0, 'your agent':1})[w.toLowerCase()] ?? 2;
  return who.sort((a, b) => rank(a) - rank(b));
}
/* The workflow's diagram (workflows.md §8): one row per person or tool, steps left to right. A branch's outcome sits
   in its step's column, in the row of whoever does it, and a loop ("back to 3") runs above the rows into the step it
   returns to. Every line runs through gaps between boxes, so none crosses a box. */
const WLW = 60, WG = 34, WSG = 18, WPAD = 12, WEND = 16;   // WEND: room after the last step
function wfSvg(title, steps, sel, changed){
  const lanes = wfLanes(steps), L = who => lanes.indexOf(who), n = steps.length;
  const main = document.getElementById('main'), cs = main && getComputedStyle(main);
  const room = Math.min(1158, main ? main.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 2 : 1100);
  const CW = Math.max(160, Math.min(240, Math.floor((room - WLW - WEND) / Math.max(n, 1)))), BW = CW - WG;
  const boxes = [];
  steps.forEach((s, i) => { const used = {}, slot = l => (used[l] = (used[l] || 0) + 1) - 1;
    boxes.push({s, i, lane:L(s.who), slot:slot(L(s.who))});
    s.branches.forEach(b => { if (!('back_to' in b)) { const l = L(b.who || s.who); boxes.push({s, i, b, lane:l, slot:slot(l)}); } }); });
  // Every box's words whole, never cut with "…": they wrap to as many lines as they take, and every box is as tall as
  // the tallest (three lines at least), so the rows stay even.
  boxes.forEach(x => { x.text = wrapText((x.b ? x.b.text : x.s.text).replaceAll('`', ''), BW - 24, undefined, Infinity);
    x.cond = x.b ? wrapText('If ' + x.b.if, BW - 24, '500 12.5px', Infinity) : [];
    x.top = x.b ? 45 + 16 * (x.cond.length - 1) : 42; });
  const WBH = Math.max(86, ...boxes.map(x => x.top + 17 * (x.text.length - 1) + (x.b ? 7 : 10)));
  const slots = lanes.map((_, l) => Math.max(1, ...boxes.filter(x => x.lane === l).map(x => x.slot + 1)));
  const laneH = l => WPAD * 2 + slots[l] * WBH + (slots[l] - 1) * WSG;
  const loops = steps.flatMap((s, i) => s.branches.filter(b => b.back_to >= 1 && b.back_to < s.n).map(b => ({from:i, to:b.back_to - 1, label:b.if})))
    .sort((a, b) => (a.from - a.to) - (b.from - b.to));
  const CH = loops.length ? 16 + loops.length * 28 : 0, laneY = [];
  let H = CH; lanes.forEach((_, l) => { laneY[l] = H; H += laneH(l); });
  const W = WLW + n * CW + WEND;
  boxes.forEach(x => { x.x = WLW + x.i * CW + WG / 2; x.y = laneY[x.lane] + WPAD + x.slot * (WBH + WSG); });
  const at = boxes.filter(x => !x.b);
  const line = (pts, cls) => `<path class="${cls}" d="M${pts.map(p => p.join(' ')).join(' L')}" marker-end="url(#arrw)"/>`;
  const arrows = at.slice(1).map((b, k) => { const a = at[k], ya = a.y + WBH / 2, yb = b.y + WBH / 2, gm = a.x + BW + WG / 2;
    return line(ya === yb ? [[a.x + BW, ya], [b.x, yb]] : [[a.x + BW, ya], [gm, ya], [gm, yb], [b.x, yb]], 'edge'); }).join('');
  // Straight down (or up) to the outcome, unless another outcome of the same step lies between: then along the gap.
  const outcomes = boxes.filter(x => x.b).map(x => { const a = at[x.i], cx = a.x + BW / 2, down = x.y > a.y, lo = Math.min(a.y, x.y), hi = Math.max(a.y, x.y);
    if (!boxes.some(o => o !== x && o !== a && o.i === x.i && o.y > lo && o.y < hi)) return line(down ? [[cx, a.y + WBH], [cx, x.y]] : [[cx, a.y], [cx, x.y + WBH]], 'edge planned');
    const from = down ? a.y + WBH - 14 : a.y + 14;
    return line([[a.x + BW, from], [a.x + BW + 8, from], [a.x + BW + 8, x.y + WBH / 2], [a.x + BW, x.y + WBH / 2]], 'edge planned'); }).join('');
  // A loop leaves the top of its step and comes down into the top of the step it returns to; when an outcome box
  // sits above either step, it goes through the gap beside it instead.
  const outs = {}, ins = {};
  const above = a => boxes.some(o => o.i === a.i && o.b && o.y < a.y);
  const loopLines = loops.map((lp, k) => { const a = at[lp.from], b = at[lp.to], cy = CH - 14 - k * 28;
    const oa = (outs[lp.from] = (outs[lp.from] || 0) + 1) - 1, ob = (ins[lp.to] = (ins[lp.to] || 0) + 1) - 1;
    const start = above(a) ? [[a.x, a.y + 16], [a.x - 8 - oa * 6, a.y + 16], [a.x - 8 - oa * 6, cy]] : [[a.x + BW / 2 + 14 + oa * 14, a.y], [a.x + BW / 2 + 14 + oa * 14, cy]];
    const end = above(b) ? [[b.x + BW + 10 + ob * 6, cy], [b.x + BW + 10 + ob * 6, b.y + 16], [b.x + BW, b.y + 16]] : [[b.x + BW / 2 - 14 - ob * 14, cy], [b.x + BW / 2 - 14 - ob * 14, b.y]];
    const label = `If ${lp.label} · back to ${lp.to + 1}`, tw = textW(label, '500 12.5px'), mid = (start.at(-1)[0] + end[0][0]) / 2;
    const lx = Math.min(W - 6 - tw / 2, Math.max(WLW + 6 + tw / 2, mid));
    return line([...start, ...end], 'edge loop') + `<text class="el" x="${lx}" y="${cy - 6}" text-anchor="middle">${esc(label)}</text>`; }).join('');
  const lines = (ls, x, y) => `<text x="${x}" y="${y}">${ls.map((t, j) => `<tspan x="${x}" dy="${j ? 17 : 0}">${esc(t)}</tspan>`).join('')}</text>`;
  const box = x => { const s = x.s, rect = `<rect x="${x.x}" y="${x.y}" width="${BW}" height="${WBH}" rx="9"/>`;
    if (x.b) return `<g class="fstep wstep branch" data-wstep="${s.n}"><title>If ${esc(bare(x.b.if))} → ${x.b.who ? esc(x.b.who) + ': ' : ''}${esc(bare(x.b.text))}</title>${rect}<text class="cond" x="${x.x + 12}" y="${x.y + 22}">${x.cond.map((t, j) => `<tspan x="${x.x + 12}" dy="${j ? 16 : 0}">${esc(t)}</tspan>`).join('')}</text>${lines(x.text, x.x + 12, x.y + x.top)}</g>`;
    const on = s.n === sel, said = `Step ${s.n}, ${s.who || 'no one named'}: ${s.text}${s.does ? ' Leaves this computer.' : ''}${changed.has(s.n) ? ' Changed.' : ''}`;
    return `<g class="fstep wstep${s.does ? ' leaves' : ''}${on ? ' sel' : ''}" data-wstep="${s.n}" tabindex="0" role="button" aria-pressed="${on}" aria-label="${esc(bare(said))}"><title>${esc(bare(s.text))}</title>${rect}<text class="n" x="${x.x + 12}" y="${x.y + 20}">${s.n}</text>${s.does ? `<use href="#i-leaves" class="lv" x="${x.x + 26}" y="${x.y + 7}" width="16" height="16"/>` : ''}${changed.has(s.n) ? `<text class="tag" x="${x.x + BW - 12}" y="${x.y + 20}" text-anchor="end">Changed</text>` : ''}${lines(x.text, x.x + 12, x.y + x.top)}</g>`; };
  const rows = lanes.map((_, l) => `<g class="lane"><rect x="0" y="${laneY[l]}" width="100%" height="${laneH(l)}"/></g>`).join('');
  // The row names form their own column, drawn last: render() keeps it in view while the diagram scrolls sideways.
  // Who each row is: an icon (a person, the agent, a service), named in its tooltip, never in words.
  const names = `<g class="lanelab">${CH ? `<rect x="0" y="0" width="${WLW}" height="${CH}"/>` : ''}${lanes.map((who, l) => { const mid = laneY[l] + laneH(l) / 2;
    return `<rect x="0" y="${laneY[l] + 1}" width="${WLW}" height="${laneH(l) - 2}"/><g class="lane-actor a-${actorKind(who)}" role="img" aria-label="${esc(who || 'No one named')}"><title>${esc(who || 'No one named')}</title><rect class="hit" x="${WLW / 2 - 16}" y="${mid - 16}" width="32" height="32"/><use href="#i-${actorKind(who)}" x="${WLW / 2 - 12}" y="${mid - 12}" width="24" height="24"/></g>`; }).join('')}</g>`;
  return `<svg width="100%" height="${H}" style="min-width:${W}px" role="group" aria-label="${esc(bare(title))}: ${plural(n, 'step')}, done by ${esc(lanes.map(x => x || 'no one named').join(', '))}"><defs><marker id="arrw" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" fill="var(--ink3)"/></marker></defs>${rows}${arrows}${outcomes}${loopLines}${boxes.map(box).join('')}${names}</svg>`;
}
/* The selected step: who does it, what it does, and where your agent stops first. */
function wfStepDetail(w, steps, n){
  const s = steps.find(x => x.n === n) || steps[0]; if (!s) return '';
  const change = steps === wfShown(w) && w.waiting && w.installed ? w.changes.find(c => c.kind === 'step' && c.step === s.n) : null;
  const facts = [
    s.does && `<li>${icon('leaves')}<span>${rich(cap(s.does))}</span></li>`,
    s.stop && `<li>${icon('flag')}<span>Only after ${rich(s.stop)}</span></li>`,
    ...s.branches.map(b => `<li>${icon('chev')}<span>${branchText(b)}</span></li>`),
    change && `<li>${icon('undo')}<span>${change.was ? `In version ${w.installed.version}: ${rich(stepWords(change.was))}` : `New in version ${w.waiting.version}`}</span></li>`].filter(Boolean);
  // The step's number and who does it (an icon, named in its tooltip); a step of yours is where your agent waits.
  return `<p class="wfstep-h"><span class="stepn">${s.n}</span>${actor(s.who)}${s.who.toLowerCase() === 'you' ? chip('Waits for you', 'warn') : ''}</p><p class="wft">${rich(s.text)}</p>${facts.length ? `<ul class="wffacts">${facts.join('')}</ul>` : ''}`;
}
/* Map or Steps for one version. `key` names it for the diagram's scroll position: the workflow, or `<id>@v<n>`. */
function wfFlow(w, steps, key, sel, top = ''){
  const changed = key.includes('@') ? new Set() : wfChanged(w), leaves = steps.some(s => s.does);
  if (!steps.length) return `<section class="panel">${top}${emptyLine(`No steps yet. Your agent writes them.`)}</section>`;
  const n = steps.some(s => s.n === sel) ? sel : steps[0].n;
  // The list marks the step the address names; its rows say everything already, so they aren't buttons (a usability
  // review: they took a pointer and a highlight and showed nothing more).
  if (wfView() === 'steps') return `<section class="panel" aria-label="Steps">${top}<div style="padding:4px 20px 14px"><ol class="steps wfsteps" data-wf="${key}">${steps.map(s => `<li data-wsn="${s.n}"${s.n === n ? ' class="sel" aria-current="step"' : ''}>${actor(s.who)}<span>${rich(s.text)}${changed.has(s.n) ? ' ' + chip('Changed', 'accent') : ''}${s.branches.map(b => `<br><span class="small soft">${branchText(b)}</span>`).join('')}${s.does ? `<br><span class="small lvline">${icon('leaves')}<span>${rich(cap(s.does))}, only after ${rich(s.stop)}</span></span>` : ''}</span></li>`).join('')}</ol></div></section>`;
  return `<section class="panel" aria-label="Map">${top}<div class="flowwrap" data-wf="${key}">${wfSvg(w.title, steps, n, changed)}</div>
    ${leaves ? `<div class="wflegend"><span><svg class="i lv" style="width:15px;height:15px"><use href="#i-leaves"/></svg>Leaves this computer</span></div>` : ''}
    <div class="wfdetail" id="wfdetail" aria-live="polite">${wfStepDetail(w, steps, n)}</div></section>`;
}
function wfVersionActions(w, v){
  const attrs = `type="button" class="btn small" data-wf-id="${esc(w.id)}"`;
  const native = !document.documentElement.hasAttribute('data-lae-review');
  return `${native && v.binding && w.installed?.version !== v.version ? `<button ${attrs} data-wf-install="${v.version}">Install as project skill</button>` : ''}
    ${v.exportText ? `<button ${attrs} data-wf-export="${v.version}">Export skill</button>` : ''}`;
}
function wfVersionRows(w){
  const form = (kind, label, button, hint) => { const k = `${kind}:${w.id}`, text = UI.wf.notes[k] || '';
    return `<form data-wf-form="${k}" class="note" ${text || UI.wf.open[k] ? '' : 'hidden'} style="max-width:640px"><label class="lbl" for="wf-${kind}">${label}</label>${hint ? `<p class="small soft" style="margin:-2px 0 6px">${hint}</p>` : ''}<textarea id="wf-${kind}" rows="3">${esc(text)}</textarea><div class="actions" style="margin-top:10px"><button class="btn small${kind === 'changes' ? ' primary' : ''}" type="submit">${button}</button></div></form>`; };
  const asked = w.asked.map(t => `<p class="small note">You asked for changes: “${esc(t)}” <span class="soft">· Waiting for agent</span></p>`).join('');
  const refused = row => UI.wfRefused[w.id]?.row === row ? `<p class="note-amber note" role="status" style="display:block">${esc(UI.wfRefused[w.id].text)}</p>` : '';
  // The owner took back an approval: say what that did, until the agent proposes a new version.
  const tb = w.takenBack, rows = [];
  if (w.waiting) rows.push(`<div class="verrow"><span><strong>Version ${w.waiting.version}</strong> <span class="soft">· proposed ${esc(w.waiting.date)} by your agent · not approved yet</span></span>
    <span class="actions"><button class="btn primary" type="button" data-wf-approve="${w.id}" aria-label="Approve version ${w.waiting.version}">Approve</button><button class="btn" type="button" data-wf-changes="${w.id}" aria-expanded="${!!(UI.wf.notes['changes:' + w.id] || UI.wf.open['changes:' + w.id])}">Request changes</button><button class="btn quiet" type="button" data-wf-decline="${w.id}">Decline</button></span>
    <p class="small soft note">Approval saves this version. It doesn’t install or run it.</p>${refused('waiting')}${asked}${form('changes', 'What should change?', 'Save request')}</div>`);
  const approved = w.versions.find(v => v.version === w.latestApproved);
  if (approved && w.status !== 'retired' && w.installed?.version !== approved.version) rows.push(`<div class="verrow"><span><strong>Version ${approved.version}</strong> <span class="soft">· approved · not installed</span></span>
    <span class="actions">${wfVersionActions(w, approved)}</span>${refused('version-' + approved.version)}
    ${!w.installed ? `<span class="actions"><button type="button" class="btn small quiet" data-wf-retire="${w.id}" aria-expanded="${!!UI.wf.open['retire:' + w.id]}">Retire</button></span>${refused('inuse')}${form('retire', 'Why retire it?', 'Retire', 'Its record and versions stay.')}` : ''}</div>`);
  if (w.installed) rows.push(`<div class="verrow"><span><strong>In use · version ${w.installed.version}</strong> <span class="soft">· approved ${esc(w.installed.approved)}</span></span>
    <span class="actions"><button class="btn small" type="button" data-wf-retire="${w.id}" aria-expanded="${!!(UI.wf.notes['retire:' + w.id] || UI.wf.open['retire:' + w.id])}">Retire</button></span>
    ${tb ? `<p class="small note">${tb.version > w.installed.version ? `You took back your approval of version ${tb.version} on ${esc(tb.date)}. Version ${w.installed.version} is installed.` : `You took back your approval on ${esc(tb.date)}. LAE couldn’t take it out of your coding apps; your agent will put it right.`}</p>` : ''}${refused('inuse')}${w.waiting ? '' : asked}${form('retire', 'Why retire it?', 'Retire', 'It comes out of every coding app; its record and versions stay.')}</div>`);
  if (w.aside) rows.push(`<div class="verrow"><span><strong>Version ${w.aside.version}</strong> <span class="soft">· set aside ${esc(w.aside.date)}</span></span>
    <span class="actions"><button class="btn small" type="button" data-wf-back="${w.id}">Bring back</button></span>${refused('aside')}${w.installed ? '' : asked}</div>`);
  // A copy someone edited by hand stays where the coding apps read it after an approval is taken back.
  // Declining can't be undone from the page (only the agent proposes a workflow), so the row says how to get it back.
  if (!rows.length && w.status === 'declined') rows.push(`<div class="verrow"><span><strong>Declined${w.declined && w.declined.date ? ' ' + esc(w.declined.date) : ''}.</strong> <span class="soft">Ask your agent if you want it after all.</span></span>${asked}</div>`);
  if (!rows.length) rows.push(`<div class="verrow"><span><strong>${tb ? `Version ${tb.version}` : esc(w.statusWords)}</strong> <span class="soft">· ${tb ? `approval taken back ${esc(tb.date)} · ${tb.kept ? 'a copy edited by hand is still installed' : 'not installed'}` : w.retired ? `${esc(w.retired.at)} · ${rich(w.retired.why)}` : 'your agent is still writing it'}</span></span>${tb && tb.kept
    ? '<p class="small note">Your agent may still use that copy. Ask your agent to remove it, or to keep the edit as a new version.</p>' : ''}${asked}</div>`);
  return rows.join('');
}
// The list's groups, each workflow in one: waiting for you (not in use yet), in use, not in use yet, retired and declined.
const wfGroups = ws => [ws.filter(w => w.waiting && !w.installed), ws.filter(w => w.status === 'in-use'),
  ws.filter(w => !w.waiting && ['draft', 'proposed'].includes(w.status)), ws.filter(w => ['retired', 'declined'].includes(w.status))];
function vWorkflows(){
  const ws = WFS(), procs = procedures();
  const head = '<div class="page"><div class="head"><h1>Workflows</h1></div>';
  if (!ws.length && !procs.length) return head + emptyCard(`No workflows yet. When a job works out, ask your agent to remember how it was done, for example “Remember how we put it live.”`) + '</div>';
  // A row: its title, then its state as a chip and when your agent uses it.
  const row = (w, status) => listRow({href: `#/workflows/${w.id}`, title: rich(w.title), sub: `${status} ${w.run === 'on-request' ? 'Only when you ask' : `When ${rich(w.when)}`}`});
  const group = (key, title, list, status, folded) => list.length ? groupBox('wf:' + key, title, countBadge(list.length, 'workflow'), `<ul class="list wflist">${list.map(w => row(w, status(w))).join('')}</ul>`, folded) : '';
  const [waiting, inUse, drafts, gone] = wfGroups(ws);
  const flowState = fl => fl.draft ? 'Waiting for approval' : fl.versions.length ? `Version ${fl.versions[0].v}` : '';
  // A workflow in use is listed once, under In use; a new version waiting for you reads as a call to look.
  return head + `<div class="stack">
    ${group('waiting', 'Waiting for you', waiting, w => chip(`Version ${w.waiting.version} to approve`, 'warn'))}
    ${group('inuse', 'In use', inUse, w => w.waiting ? chip(`Version ${w.waiting.version} waiting for you`, 'warn') : chip(`Version ${w.installed.version}${w.aside ? ` · version ${w.aside.version} set aside` : ''}`, 'ok'))}
    ${group('drafts', 'Not in use yet', drafts, w => chip(esc(w.statusWords)))}
    ${procs.length ? `<section class="panel">${cardHead(`Documented procedures ${countBadge(procs.length, 'procedure')}`)}<p class="small soft wfgroup-note">Steps written down before workflows. Not installed for your agent.</p><ul class="list wflist">${procs.map(fl => listRow({href: `#/workflows/${fl.id}`, title: rich(fl.title), sub: `${flowState(fl) ? chip(flowState(fl), fl.draft ? 'warn' : '') + ' ' : ''}${fl.lanes.filter(Boolean).map(esc).join(' · ')}`})).join('')}</ul></section>` : ''}
    ${group('gone', 'Retired and declined', gone, w => chip(esc(w.statusWords), 'muted'), true)}</div></div>`;
}
/* The way back to the list. The page names its workflow once, in its title (a selector beside it named it again). */
const wfTop = () => `<div class="wftop"><a class="crumb" href="#/workflows">${icon('back')}Workflows</a></div>`;
function vProcedure(fl, vtag){
  return `<div class="page">${wfTop()}<div class="head"><div><h1>${rich(fl.title)}</h1><p class="lede">A documented procedure: steps only, not installed for your agent.</p></div></div>${flowPanel(fl, vtag)}</div>`;
}
function vWorkflow(id, tab, extra){
  const w = wfOf(id); if (!w) { const fl = procedures().find(x => x.id === id); return fl ? vProcedure(fl, tab) : notFound(); }
  const shown = wfShown(w), sel = tab === 'flow' && +extra ? +extra : UI.wf.sel[id] || shown[0]?.n;
  const tabs = [['flow', 'Flow'], ['activity', 'Activity'], ['versions', 'Versions']].filter(([k]) => k === 'flow' || (k === 'activity' ? w.activity.length : w.versions.length));
  tab = tabs.some(([k]) => k === tab) ? tab : 'flow';
  // What leaves this computer is what the version in use does (or, before any is installed, what Approve would install);
  // a waiting change says what it would add.
  const leaves = (w.installed ? w.installedSteps : shown).filter(s => s.does), changes = w.waiting && w.installed ? w.changes : [];
  const changing = changes.length || w.trigger || w.wording;
  const uses = w.activity.length ? `${usesWords(w.activity.length)}, the last on ${fmtShort(w.activity[0].date)}` : usesWords(0);
  const old = tab === 'versions' && extra ? w.versions.find(v => v.version === +extra) : null;
  let body;
  if (old) body = wfFlow(w, old.steps, `${id}@v${old.version}`, UI.wf.sel[`${id}@v${old.version}`],
    `<div class="verrow"><span><strong>Version ${old.version}</strong> <span class="soft">· approved ${esc(old.approved)}${old.withdrawn ? ' · approval taken back' : ''} · frozen</span></span>
      <span class="actions">${wfVersionActions(w, old)}${action('See latest', { aria: 'See latest version', href: `#/workflows/${id}` })}</span>
      ${UI.wfRefused[id]?.row === `version-${old.version}` ? `<p class="note-amber note" role="status">${esc(UI.wfRefused[id].text)}</p>` : ''}</div>`);
  else if (tab === 'flow') body = wfFlow(w, shown, id, sel, w.waiting ? `<div class="wf-draft small">Draft v${w.waiting.version}</div>` : '');
  else if (tab === 'activity') { const OUT = {done:'Done', partial:'Partly done', abandoned:'Stopped', inconclusive:'Inconclusive', 'in-progress':'In progress', 'no-code-change':'Done, no code change'};
    body = `<section class="panel"><ul class="list">${w.activity.map(u => `<li><a class="t" href="#/activity/${u.id}" style="color:inherit;text-decoration:none">${rich(u.title)}</a><p class="small soft">${[u.date ? fmtShort(u.date) : '', `<a href="#/workflows/${id}/versions/${u.version}">version ${u.version}</a>`,
      u.undone ? 'Undone' : u.corrected ? `<span class="t-warn">${OUT[u.outcome]} · needed a correction</span>` : OUT[u.outcome] || ''].filter(Boolean).join(' · ')}</p></li>`).join('')}</ul>
      ${w.notes.length ? `<div class="detail" style="border-top:1px solid var(--line2);padding-top:16px"><h3 style="font-size:13px;color:var(--ink3);margin-bottom:6px">Notes</h3><ul style="margin:0;padding-left:18px">${w.notes.map(x => `<li>${rich(x)}</li>`).join('')}</ul></div>` : ''}
      <p class="small muted" style="padding:0 20px 14px">Uses on another computer, or in sessions LAE didn’t record, don’t show here.</p></section>`; }
  else body = `<section class="panel">${w.versions.map(v => `<div class="verrow"><span><strong>Version ${v.version}</strong> <span class="soft">· approved ${esc(v.approved)}${v.withdrawn ? ' · approval taken back' : ''}${w.installed?.version === v.version ? ' · in use' : ''}</span></span>${w.installed?.version === v.version && !w.waiting ? '' : `<a class="btn small quiet" href="#/workflows/${id}/versions/${v.version}">View</a>`}${v.changes.length ? `<div class="note">${wfChanges(v.changes, v.steps)}</div>` : ''}</div>`).join('')}</section>`;
  const facts = [
    (w.installed || w.waiting) && `<section><h3>${changing ? `What version ${w.installed.version} does that leaves this computer` : 'What your agent will do that leaves this computer'}</h3>${leaves.length ? `<ul class="wfleaves">${leaves.map(s => `<li>${icon('leaves')}<span>Step ${s.n} · ${rich(cap(s.does))}, only after ${rich(s.stop)}</span></li>`).join('')}</ul>` : '<p class="soft">Nothing. Everything stays on this computer.</p>'}</section>`,
    (w.learnedFrom || w.checkedRuns) && `<section><h3>Learned from</h3>${w.learnedFrom ? `<p>${rich(cap(w.learnedFrom.replace(/\.$/, '')))}.</p>` : ''}${w.checkedRuns ? `<p class="small soft" style="margin-top:4px">${rich(w.checkedRuns)}</p>` : ''}</section>`,
    changing && `<section class="wide"><h3>What version ${w.waiting.version} would change</h3>${wfChanges(changes, shown, w)}</section>`].filter(Boolean);
  const copies = w.copies.filter(c => c.state !== 'same'), COPY = {changed:'Changed outside LAE', missing:'Missing', unexpected:'Not written by LAE'};
  // A past run must never present the current proposal's actions, trigger or instructions as its own.
  // Show the diagram first. Review jumps to the exact effects immediately before the approval controls.
  const current = tab === 'flow';
  const review = current && w.waiting ? `<button type="button" class="btn" data-wf-review aria-controls="wf-review" aria-label="Review v${w.waiting.version} draft">Review v${w.waiting.version}</button>` : '';
  return `<div class="page">${wfTop()}
    <div class="head"><div><h1>${rich(w.title)}</h1>${current ? `${w.waiting && w.installed ? `<p class="small soft" style="margin-top:8px">In use: version ${w.installed.version}</p>` : ''}<p class="lede">${rich(w.sentence)}</p>
      ${w.antigravity ? `<p class="small t-warn" style="margin-top:6px;display:flex;gap:6px;align-items:center">${icon('alert')}Antigravity may still use it on its own.</p>` : ''}
      <p class="small soft" style="margin-top:6px">${[w.activity.length && w.versions.length + (w.waiting ? 1 : 0) > 1 ? `Across versions: ${uses}` : uses, (w.notTried ? 'Requested by you · not tried here yet' : w.untried && 'Not tried here yet')].filter(Boolean).join(' · ')}</p>` : ''}</div>${review}</div>
    <div class="wfbar${tabs.length > 1 ? '' : ' notabs'}">${tabs.length > 1 ? tabBar('Workflow', tabs.map(([k, l]) => [k, `#/workflows/${id}/${k}`, l]), tab) : ''}
      ${tab === 'flow' || old ? `<nav class="seg-switch" aria-label="Workflow view">${['map', 'steps'].map(v => `<a href="${old ? `#/workflows/${id}/versions/${old.version}` : `#/workflows/${id}/flow${sel ? '/' + sel : ''}`}" data-flowview="${v}" ${wfView() === v ? 'aria-current="page"' : ''}>${cap(v)}</a>`).join('')}</nav>` : ''}</div>${body}
    ${current ? `<section class="panel wf-review" id="wf-review" tabindex="-1" aria-label="Workflow details">
      ${facts.length ? `<div class="wfhead">${facts.join('')}</div>` : ''}${wfVersionRows(w)}</section>
    <details class="tech" data-keep="wfreads:${id}" ${UI.openGroups['wfreads:' + id] ? 'open' : ''}><summary>${w.installed ? "What your agent reads" : "Workflow instructions"}${w.changedOutside ? ' ' + chip('Changed outside LAE', 'warn') : ''}</summary>
      ${copies.length ? `<ul class="wfcopies">${copies.map(c => `<li><span class="mono">${esc(c.path)}</span> · ${COPY[c.state]}</li>`).join('')}</ul><p class="small soft">LAE never overwrites an edited copy. Your agent can turn the edit into the next version for you to approve.</p>` : ''}
      <div class="wfreads">${richBlock(w.skillText.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, ''))}</div></details>` : ''}</div>`;
}
/* A decision on a workflow's page. A refusal (stale page, a copy edited by hand, LAE not running) shows once, in
   the version row whose button was pressed; the next try clears it. */
async function wfAct(id, row, payload, btn, okMsg){
  delete UI.wfRefused[id];
  const ok = await act(payload, okMsg, btn, true);
  if (!ok) { UI.wfRefused[id] = {row, text:UI.lastError}; render(true); }
  return ok;
}
/* Selecting a step changes the highlight (and, on the map, the details below it), never the diagram's scroll position. */
function wfSelect(n){
  const wrap = document.querySelector('.flowwrap[data-wf]'), list = document.querySelector('.wfsteps[data-wf]'); if (!wrap && !list) return;
  const [id, v] = (wrap || list).dataset.wf.split('@v'), w = wfOf(id), steps = v ? w.versions.find(x => x.version === +v).steps : wfShown(w);
  if (list) list.querySelectorAll('li[data-wsn]').forEach(li => { const on = +li.dataset.wsn === n; li.classList.toggle('sel', on); if (on) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current'); });
  UI.wf.sel[(wrap || list).dataset.wf] = n; wfKeep();
  if (!v) { history.replaceState(null, '', `#/workflows/${id}/flow/${n}`); lastHash = location.hash; }
  if (!wrap) return;
  wrap.querySelectorAll('.wstep').forEach(g => { const on = +g.dataset.wstep === n; g.classList.toggle('sel', on && !g.classList.contains('branch')); if (g.hasAttribute('aria-pressed')) g.setAttribute('aria-pressed', on); });
  const detail = document.getElementById('wfdetail'); detail.innerHTML = wfStepDetail(w, steps, n);
  const [start, end] = workflowViewport(), r = detail.getBoundingClientRect();
  if (r.bottom > end || r.top < start) detail.scrollIntoView({block:r.height > end - start ? 'start' : 'nearest'});
}
/* Locate a deep-linked step in the usable viewport. An already visible step shouldn't cause a jump;
   the phone dock is at the bottom, while the workflow's own toolbar can stick at the top. */
function workflowViewport(){
  const dock = document.querySelector('.top'), toolbar = document.querySelector('.wfbar');
  const end = dock?.offsetHeight && getComputedStyle(dock).visibility !== 'hidden' ? dock.getBoundingClientRect().top : innerHeight;
  const start = toolbar && getComputedStyle(toolbar).position === 'sticky' ? toolbar.offsetHeight : 0;
  return [start, end];
}
function stepInView(){
  const el = document.querySelector('.wfsteps li.sel, .flowwrap[data-wf] .wstep.sel, .fl-step[aria-current="step"]'); if (!el) return;
  const [start, end] = workflowViewport(), r = el.getBoundingClientRect();
  if (r.top < start || r.bottom > end) window.scrollBy(0, r.top - Math.max(start + 12, (start + end - r.height) / 2));
}
function initWorkflow(){
  const wrap = document.querySelector('.flowwrap[data-wf]'); if (!wrap) return;
  const key = wrap.dataset.wf;
  if (UI.wf.cam[key] != null) wrap.scrollLeft = UI.wf.cam[key];
  // A selected step out of sight (a link to it, or a step chosen in the Steps list) is brought in just beside the
  // row names, which stay in view.
  const r = wrap.querySelector('.wstep.sel rect'), x = r ? +r.getAttribute('x') : 0;
  if (r && (x < wrap.scrollLeft + WLW || x + +r.getAttribute('width') > wrap.scrollLeft + wrap.clientWidth)) wrap.scrollLeft = x - WLW - 12;
  wrap.addEventListener('scroll', () => { UI.wf.cam[key] = wrap.scrollLeft; wfKeep(); }, {passive:true});
}
