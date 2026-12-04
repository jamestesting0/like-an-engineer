// How it works: flows.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

const measureCtx = document.createElement('canvas').getContext('2d');
const textW = (t, font = '500 14.5px') => { measureCtx.font = `${font} ${getComputedStyle(document.body).fontFamily}`; return measureCtx.measureText(t).width; };
// Words wrapped to lines `maxW` wide; past `max` lines the last ends in "…" (Infinity: every line, nothing cut). A word
// wider than a line is broken where it reaches the edge.
function wrapText(t, maxW, font, max = 2){ const W = x => textW(x, font), lines = [''], words = [];
  t.split(' ').forEach(w => { while (W(w) > maxW && w.length > 1) { let k = w.length - 1; while (k > 1 && W(w.slice(0, k)) > maxW) k--; words.push(w.slice(0, k)); w = w.slice(k); } words.push(w); });
  words.forEach(w => { const cur = lines.at(-1), next = cur ? cur + ' ' + w : w; if (cur && W(next) > maxW) lines.push(w); else lines[lines.length - 1] = next; });
  if (lines.length > max) { let l = lines[max - 1].replace(/…$/, ''); while (l.includes(' ') && W(l + '…') > maxW) l = l.slice(0, l.lastIndexOf(' ')); lines[max - 1] = l + '…'; }
  return lines.slice(0, max); }
function laneName(fl, c){
  if (c === '') return fl.kind === 'Work procedure' ? 'No one named' : 'No part named';
  return Object.hasOwn(D.comps, c) ? D.comps[c].title : String(c);
}
/* A flow as a numbered list (web-app.md, How it works): each step whole, the part that does it named in a chip at its
   start; its branches and loops under the step they leave from, in a quiet box. (A rail of dots, a column per part,
   once sat beside it; nothing named its columns, so it couldn't be read.) `base`: the flow's address, so a step can be
   selected and kept in it (`sel`, its number), and the arrow keys move between steps; without it the list is
   read-only. `hi`: the step a study pictures (its index), the others quieter. */
function flowList(fl, steps, branches, {base = null, sel = null, hi = null} = {}){
  const name = c => laneName(fl, c), chip = c => Object.hasOwn(D.comps, c) ? `<a class="fl-part" href="${partHref(c)}">${esc(name(c))}</a>` : `<span class="fl-part">${esc(name(c))}</span>`;
  const stepHref = n => base ? `${base}/${n}` : null;
  // A part is named where its run of steps starts: a step (or a branch) by the part named just before it, on the
  // step or branch above, doesn't repeat it.
  // In a documented procedure the steps are people's and tools': who does each is an icon beside its number (the
  // owner: actors as icons, named in their tooltip), never words.
  const people = fl.kind === 'Work procedure', who = c => people ? actor(name(c)) : '';
  let last = null;
  const once = c => { if (people) return ''; const same = c === last; last = c; return same ? '' : chip(c) + ' '; };
  const rows = steps.map((s, i) => {
    const n = i + 1, on = sel === n, cls = on ? ' sel' : hi == null ? '' : i === hi ? ' hi' : ' dim';
    // "Show on map" sits at the right of the step's first line, in room every step keeps there, so selecting a step
    // moves nothing below it, and the words below that line use the row's whole width (on a phone, the part's line).
    const show = !base ? '' : `<span class="fl-act">${on && Object.hasOwn(D.comps, s.c) ? action('<span class="fl-show-t">Show map</span>', { href: partHref(s.c), cls: 'fl-show', ic: 'map', attrs: `aria-label="Show map: ${esc(name(s.c))}"` }) : ''}</span>`;
    // The code's own names in a step go to its Technical detail.
    const [said, names] = ownerWords(s.text), tech = [...s.tech, ...names];
    const step = `<div class="fl-row fl-step${cls}" data-fstep="${n}"${base ? ' tabindex="0"' : ''}${on ? ' aria-current="step"' : ''}><span class="stepcol"><span class="stepn">${n}</span>${who(s.c)}</span>
      <div class="fl-body">${show}<p class="fl-text">${once(s.c)}<span class="fl-say">${rich(said)}</span>${s.added ? ' ' + chip('New or reworded in this version', 'accent') : ''}</p>
        ${tech.length ? `${disclosure('Technical detail', `<p class="mono">${tech.map(esc).join('<br>')}</p>`)}` : ''}</div></div>`;
    const branchRows = branches.filter(b => b.after === i).map(b => `<div class="fl-row fl-branch${b.back != null ? ' loop' : ''}"><span class="stepcol">${b.back == null ? who(b.c) : ''}</span>
      <div class="fl-if"><p class="fl-cond">${b.back != null ? icon('undo') : ''}${b.label === 'otherwise' ? 'Otherwise' : `If ${rich(b.label)}`}</p><p>${b.back != null ? (stepHref(b.back) ? `Back to <a href="${stepHref(b.back)}">step ${b.back}</a>` : `Back to step ${b.back}`) : `${once(b.c)}${rich(b.t)}`}</p></div></div>`).join('');
    return `<li>${step}${branchRows}</li>`; }).join('');
  return `<div class="flowlist"${base ? ` data-base="${base}"` : ''}><ol aria-label="${esc(bare(fl.title))}: ${plural(steps.length, 'step')}">${rows}</ol></div>`;
}
/* Selecting a step marks it and keeps it in the address without a new history entry, as on a workflow's page. */
function pickFlowStep(row){
  const base = row.closest('.flowlist').dataset.base; if (!base) return;
  history.replaceState(null, '', `${base}/${row.dataset.fstep}`); lastHash = location.hash; render(true);
  document.querySelector(`.flowlist [data-fstep="${row.dataset.fstep}"]`)?.focus({preventScroll:true});
}
// "Waiting for approval" shows only while some flows aren't waiting: said on every card, it wouldn't tell them apart.
// Procedures are steps people do, so they live under Workflows (workflows.md §9); How it works shows system flows.
const flowNote = x => x.draft && systemFlows().some(y => !y.draft) ? 'Waiting for approval' : '';
const flowHref = fl => (fl.kind === 'Work procedure' ? '#/workflows/' : '#/map/flows/') + fl.id;
function vFlows(id, extra){
  const head = `<div class="page"><div class="head"><h1>How it works</h1></div>${mapTabs('flows')}`, flows = systemFlows();
  if (!flows.length) return head + `${emptyCard(`No flows yet. Ask your agent how something works, and it can draw the steps here.`)}</div>`;
  const fl = flows.find(x => x.id === id) || flows[0];
  const picker = flows.length > 6 ? flowSelect(fl, flows) : tabBar('Choose a flow', flows.map(x => [x.id, `#/map/flows/${x.id}`, rich(x.title), flowNote(x) ? chip(esc(flowNote(x)), 'warn') : '']), fl.id, 'wrap');
  return head + picker + flowPanel(fl, extra) + '</div>';
}
/* A flow's version rows and its steps. `extra`: `v<n>` opens an approved version, read-only; a number selects that
   step of the latest. */
function flowPanel(fl, extra){
  const want = /^v\d+$/.test(extra || '') ? +extra.slice(1) : null, sel = /^\d+$/.test(extra || '') ? +extra : null;
  const old = want ? fl.versions.find(x => x.v === want && (fl.draft || x !== fl.versions[0])) : null;
  const shownV = old ? old.v : fl.draft ? fl.draft.v : fl.versions.length ? fl.versions[0].v : 0;
  // "New or reworded" marks the steps the version shown adds, never on an older version.
  const steps = (old || fl).steps.map(s => !old && s.added === shownV ? s : {...s, added:null}), branches = (old || fl).branches;
  const used = (fl.usedBy || []).map(i => D.log.find(l => l.id === i)).filter(Boolean);
  // One header row: the flow's title, the version shown, Approve (or the way back to the latest) and full screen. The
  // other versions are rows under it.
  const verLine = x => `<strong>Version ${x.v}</strong> · approved ${esc(x.approved)}${x.note ? ' · ' + rich(x.note) : ''}`;
  let ver = '', acts = '', rows = '';
  if (old) { ver = `${verLine(old)} · an older version, read-only`; acts = action('See latest', { aria: 'See latest version', href: flowHref(fl) }); }
  else {
    if (fl.draft) { ver = `<strong>Draft version ${fl.draft.v}</strong> · written ${fl.draft.written ? esc(fl.draft.written) + ' ' : ''}by your agent`;
      acts = fl.steps.length ? `<button class="btn primary" type="button" data-approve-flow="${fl.id}" aria-label="Approve version ${fl.draft.v}">Approve</button>` : ''; }
    else if (fl.versions.length) { const x = fl.versions[0];
      ver = `${verLine(x)}${used.length ? ` · used by ${used.map(l => `<a href="#/activity/${l.id}">${rich(l.title)}</a>`).join(', ')}` : ''}`;
      acts = fl.justApproved === x.v ? `<button class="btn small" type="button" data-withdraw-flow="${fl.id}" data-v="${x.v}">Withdraw approval</button>` : ''; }
    // A flow read from the code says so in its header line, once (said in a row of its own, on every flow, it read
    // as the flow's introduction).
    if (fl.learned && !ver) ver = `Read from the code by your agent${fl.learned !== 'now' ? ` when LAE started, ${fmtShort(fl.learned)}` : ''}`;
    rows += fl.versions.slice(fl.draft ? 0 : 1).map(x => `<div class="verrow"><span>${verLine(x).replace('</strong> ·', '</strong> <span class="soft">·')}</span></span><span class="actions"><a class="btn small quiet" href="${flowHref(fl)}/v${x.v}">View</a>${fl.justApproved === x.v ? `<button class="btn small" type="button" data-withdraw-flow="${fl.id}" data-v="${x.v}">Withdraw approval</button>` : ''}</span></div>`).join('');
  }
  // The flow's name is on the pill above it (or a procedure's page title), so its heading is for screen readers, and
  // shows in full screen, where the pill isn't.
  return `<section class="panel fullable flowcard" aria-labelledby="fl-h"><div class="flowhead"><div class="flowhead-t"><h2 id="fl-h" class="sr fs-show">${rich(fl.title)}</h2>${ver ? `<p class="small soft">${ver}</p>` : ''}</div><span class="actions">${acts}${fullButton()}</span></div>
    ${fl.summary ? `<p class="fl-summary">${rich(fl.summary)}</p>` : ''}${rows}
    ${steps.length ? flowList(old ? {...fl, lanes:old.lanes} : fl, steps, branches, {base:old ? null : flowHref(fl), sel}) : '<p class="soft" style="padding:4px 20px 18px">No steps yet. Your agent writes them when it describes how this works.</p>'}
  </section>`;
}
