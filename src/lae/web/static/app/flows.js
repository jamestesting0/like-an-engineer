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
function flowList(fl, steps, branches, {base = null, sel = null, hi = null, recovery = [], recoveryHref} = {}){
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
    const show = !base ? '' : `<span class="fl-act">${on && Object.hasOwn(D.comps, s.c) ? iconLink('map', `Show ${esc(name(s.c))} on the map`, partHref(s.c), '', 'fl-show') : ''}</span>`;
    // The code's own names in a step go to its Technical detail.
    const [said, names] = ownerWords(s.text), tech = [...s.tech, ...names];
    const cases = recovery.filter(x => x.step === n);
    const links = cases.map(x => `<a href="${recoveryHref(x.key)}">${rich(x.title)}</a>`);
    const step = `<div class="fl-row fl-step${cls}" data-fstep="${n}"${base ? ' tabindex="0"' : ''}${on ? ' aria-current="step"' : ''}><span class="stepcol"><span class="stepn">${n}</span>${who(s.c)}</span>
      <div class="fl-body">${show}<p class="fl-text">${once(s.c)}<span class="fl-say">${rich(said)}</span>${s.added ? ' ' + chip('New or reworded in this version', 'accent') : ''}</p>
        ${links.length ? `<p class="small soft flow-recovery-links">${links.join(' · ')}</p>` : ''}${tech.length ? technicalDetail(`<p class="mono">${tech.map(esc).join('<br>')}</p>`) : ''}</div></div>`;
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
const FLOWS_HOME = '#/map/flows';
const flowHref = fl => (fl.kind === 'Work procedure' ? '#/workflows/' : FLOWS_HOME + '/') + fl.id;

function flowGroup(fl){
  if (fl.group) return fl.group;
  for (const step of fl.steps) {
    const root = lineage(step.c)[0];
    if (!root || !Object.hasOwn(D.comps, root)) continue;
    const area = D.comps[root];
    if (!area.support && area.role !== 'service') return bare(area.title);
  }
  return '';
}
const flowGroupKey = name => 'group:' + name;
function recoveryMatch(fl, query){
  const words = query.toLowerCase().match(/[\p{L}\p{N}-]+/gu) || [];
  if (!words.length) return null;
  return (fl.recovery || []).find(x => {
    const text = `${x.title} ${x.signal} ${x.state} ${x.next}`.toLowerCase();
    return words.every(w => text.includes(w));
  });
}
const recoveryAddress = (fl, key, v) => `${flowHref(fl)}/${v ? `v${v}-` : ''}recovery-${key}`;

function flowCatalog(flows){
  if (!flows.length) return emptyCard('No flows yet. Ask your agent how something works, and it can draw the steps here.');
  const rows = flows.map(fl => ({fl, group:flowGroup(fl)}));
  const groups = [...new Set(rows.map(r => r.group))].sort((a, b) => a ? (b ? a.localeCompare(b) : -1) : 1);
  const groupName = name => name || 'Other flows';
  const filters = groups.length > 1 ? [['group', 'Group', [['all', 'All groups'], ...groups.map(g => [flowGroupKey(g), groupName(g)])], true]] : [];
  COLL.flows = {sorts:[['title','Title']], filters, label:'flows', noun:['flow'], alwaysFilter:true};
  const state = UI.coll.flows;
  if (state.group !== 'all' && (!filters.length || !groups.some(g => flowGroupKey(g) === state.group))) state.group = 'all';
  const hits = collApply('flows', rows, {
    text: ({fl, group}) => [fl.title, fl.summary, group, ...fl.lanes.map(c => D.comps[c]?.title),
      ...fl.steps.map(s => s.text), ...fl.branches.flatMap(b => [b.label, b.t]), recoveryMatch(fl, state.q) ? state.q.trim() : ''].map(bare).join('\n'),
    group: row => flowGroupKey(row.group),
    sortKey: {title: row => bare(row.fl.title).toLowerCase()},
  });
  const byGroup = new Map(groups.map(g => [g, []]));
  hits.forEach(row => byGroup.get(row.group).push(row.fl));
  const mixed = flows.some(fl => !fl.draft);
  const row = fl => {
    const recovery = recoveryMatch(fl, state.q), direct = recovery && !bare(fl.title).toLowerCase().includes(state.q.trim().toLowerCase());
    return listRow({href:direct ? recoveryAddress(fl, recovery.key) : flowHref(fl), title:rich(direct ? recovery.title : fl.title),
      sub:[direct ? rich(fl.title) : fl.summary && rich(wordCut(fl.summary, 180)), mixed && fl.draft && chip('Waiting for approval', 'warn')].filter(Boolean).join(' ')});
  };
  let room = UI.flowLimit;
  const list = [...byGroup].map(([group, records]) => {
    const shown = records.slice(0, room);
    room -= shown.length;
    if (!shown.length) return '';
    const count = records.length < hits.length ? ' ' + countBadge(records.length, 'flow') : '';
    const heading = group || groups.length > 1 ? `<h2>${esc(groupName(group))}${count}</h2>` : '';
    return `<section class="sgroup">${heading}<ul class="list joined">${shown.map(row).join('')}</ul></section>`;
  }).join('');
  return collBar('flows', hits.length, flows.length)
    + `<div class="panel sresults flow-catalog">${list || noResults()}</div>`
    + moreRow('flows', Math.min(hits.length, UI.flowLimit), hits.length, FLOWS_PER_PAGE);
}
function vFlows(id, extra){
  const head = `<div class="page"><div class="head"><h1>How it works</h1></div>${mapTabs('flows')}`, flows = systemFlows();
  if (!id) return head + flowCatalog(flows) + '</div>';
  const fl = flows.find(x => x.id === id);
  const back = `<a class="crumb" href="${FLOWS_HOME}">${icon('back')}All flows</a>`;
  return head + back + (fl ? flowPanel(fl, extra) : emptyCard('This flow could not be found.')) + '</div>';
}
/* A flow's version rows and its steps. `extra`: `v<n>` opens an approved version, read-only; a number selects that
   step of the latest. */
function flowPanel(fl, extra){
  const part = /^(?:v(\d+)-)?(recovery|step)-([a-z0-9-]+)$/.exec(extra || '');
  const want = /^v\d+$/.test(extra || '') ? +extra.slice(1) : part?.[1] ? +part[1] : null;
  const sel = /^\d+$/.test(extra || '') ? +extra : part?.[2] === 'step' ? +part[3] : null;
  const exact = want ? fl.versions.find(x => x.v === want) : null;
  if (want && !exact) return emptyCard(`Version ${want} of this flow is unavailable.`);
  const old = exact && (fl.draft || exact !== fl.versions[0]) ? exact : null;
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
  const procedure = fl.kind === 'Work procedure';
  const recovery = procedure ? [] : (exact || fl).recovery || [];
  const recoveryHref = key => recoveryAddress(fl, key, want);
  const stepHref = n => want ? `${flowHref(fl)}/v${want}-step-${n}` : `${flowHref(fl)}/${n}`;
  const notes = !procedure && (exact || fl).notes;
  const recoveryPanel = recovery.length ? `<h3>If something goes wrong</h3>${recovery.map(x => {
    const key = `recovery-${x.key}`, keep = `${fl.id}:${want || 'current'}:${key}`;
    const open = part?.[2] === 'recovery' && part[3] === x.key || UI.openGroups[keep];
    return `<details class="more flow-case" id="${key}" data-keep="${esc(keep)}" ${open ? 'open' : ''}><summary>${rich(x.title)}</summary><div class="disclosure-body">
      <dl class="recovery-facts"><dt>What you see</dt><dd>${rich(x.signal)}</dd><dt>What’s saved</dt><dd>${rich(x.state)}</dd><dt>What to do</dt><dd>${rich(x.next)}</dd></dl>
      ${x.source ? `<p class="small soft">From the code · ${flowSource(x.source)}</p>` : ''}${x.test ? `<p class="small soft">Test in source · ${flowSource(x.test)}</p>` : ''}
      <a href="${stepHref(x.step)}">Step ${x.step}</a></div></details>`;
  }).join('')}` : '';
  return `<section class="panel fullable flowcard${procedure ? '' : ' flow-system'}" aria-labelledby="fl-h"><div class="flowhead"><div class="flowhead-t"><h2 id="fl-h"${procedure ? ' class="sr fs-show"' : ''}>${rich(fl.title)}</h2>${ver ? `<p class="small soft">${ver}</p>` : ''}</div><span class="actions">${acts}${fullButton()}</span></div>
    ${fl.summary ? `<p class="fl-summary">${rich(fl.summary)}</p>` : ''}${rows}
    ${steps.length ? flowList(old ? {...fl, lanes:old.lanes} : fl, steps, branches, {base:want ? null : flowHref(fl), sel, recovery, recoveryHref}) : '<p class="soft" style="padding:4px 20px 18px">No steps yet. Your agent writes them when it describes how this works.</p>'}
    ${recoveryPanel || notes ? `<div class="flow-recovery"><div class="flow-reading">${recoveryPanel}${notes ? disclosure('Notes', richBlock(notes), 'more flow-notes') : ''}</div></div>` : ''}
  </section>`;
}
function flowSource(source){
  const match = /^([\w./-]+)(?::\d+)?$/.exec(source);
  if (!match) return rich(source);
  const path = match[1];
  const mapped = (D.mapFiles?.unmapped || []).includes(path) || Object.values(D.comps).some(c => c.files.includes(path));
  return mapped ? `<a href="#/map/files/open/${encodeURIComponent(path)}">${codeHtml(source)}</a>` : codeHtml(source);
}
