// Shared markup: the components every page builds from (DESIGN.md, Components), then icons, status, the list filter
// bar and More rows. A page uses these rather than writing its own markup for the same pattern.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== Components ===== */
// A status chip: one shape for every state. `tone` is ok, warn, bad, info, accent or muted.
const chip = (label, tone = '') => `<span class="chip${tone ? ' ' + tone : ''}">${label}</span>`;
// A tab bar: the views of one place, each a link, the current one marked. `items` are [key, href, label].
const tabBar = (label, items, cur) => `<nav class="tabs" aria-label="${label}">${items.map(([key, href, text]) => `<a href="${href}" ${cur === key ? 'aria-current="page"' : ''}>${text}</a>`).join('')}</nav>`;
// A card's heading row: its title, and what sits at the row's end (a count, a date, an action).
const cardHead = (title, end = '', id = '') => `<div class="panel-h"><h2${id ? ` id="${id}"` : ''}>${title}</h2>${end}</div>`;
// A disclosure: a summary that opens to more.
const disclosure = (summary, body, cls = 'more') => `<details class="${cls}"><summary>${summary}</summary>${body}</details>`;

// A choice of two to four, as a segmented control: `opts` are [value, label, hint, disabled].
const segc = (name, cur, opts, labelledby, attrs = '') => `<div class="segc" role="radiogroup" aria-labelledby="${labelledby}">${opts.map(([v, l, , dis]) => `<label><input type="radio" name="${name}" value="${esc(v)}" ${cur === v ? 'checked' : ''} ${dis ? 'disabled' : ''} ${attrs}><span>${l}</span></label>`).join('')}</div>`;
// A field that takes a screenshot: pasted or dropped into the box, or chosen with "Add a picture". The picture is kept
// in UI.shots under the form's key until the form is saved, so a redraw keeps it.
const shotBox = (k, id, placeholder) => { const img = UI.shots[k];
  return `<div class="dropzone" data-shot="${esc(k)}"><textarea id="${id}" rows="4" placeholder="${placeholder}"></textarea>
    <div class="attach">${img ? `<span class="shotprev"><button type="button" class="shotzoom" data-shot-zoom="1" aria-expanded="false" aria-label="Show the picture larger"><img src="${esc(img)}" alt="The picture you added"></button><button class="linkbtn small" type="button" data-shot-remove="${esc(k)}">Remove picture</button></span>`
      : `<button class="linkbtn small" type="button" data-shot-add="${esc(k)}">${icon('plus')}Add a picture</button><span class="hint-mouse">or paste a screenshot into the box</span>`}<input type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden data-shot-file="${esc(k)}"></div></div>`; };
const icon = (n, cls='i') => `<svg class="${cls}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const GLYPH = {
  confirmed:'<circle cx="7" cy="7" r="6.5" fill="currentColor"/><path d="M4 7.2 6 9.2 10 5" fill="none" stroke="var(--surface)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
  evidence:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M4.3 7.2 6.1 9 9.8 5.2" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  reported:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.3" stroke-dasharray="2.4 1.8"/><path d="M4.3 7.2 6.1 9 9.8 5.2" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>',
  built:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M7 1.1a5.9 5.9 0 0 0 0 11.8z" fill="currentColor"/>',
  recheck:'<path d="M11.5 4.6A5.2 5.2 0 1 0 12.2 8" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/><path d="M12.4 1.8v3.3H9.1" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>',
  problem:'<path d="M7 1 13.2 12.4H.8z" fill="currentColor"/><path d="M7 5v3.4M7 10.3v.1" stroke="var(--surface)" stroke-width="1.6" stroke-linecap="round"/>',
  building:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.4"/><circle cx="7" cy="7" r="2.4" fill="currentColor"/>',
  planned:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.4" stroke-dasharray="2.2 2"/>',
  notstarted:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.2"/>',
  stale:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.3" stroke-dasharray="2.4 1.8"/><path d="M7 3.9V7.2l2.3 1.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>',
  undone:'<circle cx="7" cy="7" r="5.9" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="M5.6 4.4 3.9 6.1l1.7 1.7M4.1 6.1h3.6a2 2 0 0 1 0 4H6" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
};
GLYPH.stillpassing = GLYPH.confirmed; GLYPH.unsaved = GLYPH.evidence;
GLYPH.failing = '<path d="M7 1.3 13 12.3H1z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M7 5.3v3.1M7 10.3v.1" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>';
const glyph = k => `<svg viewBox="0 0 14 14" aria-hidden="true">${GLYPH[k]}</svg>`;
const status = k => `<span class="st t-${ST[k].tone}">${glyph(k)}${ST[k].label}</span>`;
// Tests or the agent's word are not a person trying it; owners read "checked" as "done" unless told. When someone
// said in a chat that it works, that isn't "nobody", but it counts only once the owner checks the record.
const untried = (k, r) => !['evidence', 'reported'].includes(k) ? '' : `<span class="small soft untried">${r && pendingSaid(r) ? 'you said it works · see Needs you' : 'nobody has tried it yet'}</span>`;
const agreeChip = r => { const [l,t] = AGREE[r.agreement]; return chip(l, t); };
function seg(f){
  if (!f.reqs.length) return '';
  const c = counts(f), n = f.reqs.length;
  const label = f.reqs.length ? `${working(c)} of ${f.reqs.length} working` : 'No requirements yet';
  return `<div class="seg" role="img" aria-label="${esc(bare(f.title))}: ${label}">${ORDER.map(k => c[k] ? `<span class="s-${k}" style="width:${c[k]/n*100}%"></span>` : '').join('')}</div>`;
}
const FSTATUS = {done:['Done','ok'], built:['Built','warn'], building:['Being built','info'], defining:['Agreeing what to build','warn'], agreed:['Agreed','ok'], planned:['Planned','muted'], idea:['Idea','muted'], paused:['Paused','muted'], dropped:['Dropped','muted']};
function fchip(f){
  if (badFeature(f)) return chip('Couldn’t read', 'bad');
  if (['done','building','built'].includes(f.status) && f.reqs.length) { const c = counts(f), strong = c.confirmed + c.stillpassing + c.evidence;
    if (c.problem) return chip('Problem reported', 'bad');
    if (c.failing) return chip('Check now fails', 'bad');
    if (strong === f.reqs.length) return c.confirmed + c.stillpassing ? chip('Done', 'ok') : chip('Built and auto-checked · nobody has tried it', 'warn');
    if (f.status === 'building' || c.building + c.planned + c.notstarted) return chip('Being built', 'info');
    const weak = f.reqs.length - strong; // The same words as the list's line under it ("1 of 3 working"): the chip says the state, the line the numbers.
    return chip(!strong && !c.reported ? 'Built, not checked' : !strong && c.reported === weak ? 'Built, reported working' : 'Built, not fully checked', 'warn'); }
  return chip(FSTATUS[f.status][0], FSTATUS[f.status][1]);
}
const errRow = f => { const u = D.errors.unreadable; return `<div class="errrow"><p><strong>${rich(f.title)}</strong> ${chip('Couldn’t read', 'bad')}</p><p class="small soft" style="margin-top:4px">The file <span class="mono">${esc(u.file)}</span> has a problem on line ${u.line}. Ask your agent to run <span class="mono">lae check</span>. Everything else keeps working.</p></div>`; };
// A proposed decision says "Your agent recommends this" where it's listed; "Waiting for your decision" sits only beside
// Accept, on its own page.
const decStateChip = d => d.status === 'replaced' ? chip('Replaced') : d.status === 'withdrawn' ? chip('Withdrawn') : '';

function collBar(kind, shown, total){
  const s = UI.coll[kind], spec = COLL[kind];
  const few = total < 10;
  const active = s.q || spec.filters.some(([k]) => s[k] !== 'all'), nActive = spec.filters.filter(([k]) => s[k] !== 'all').length;
  return `<div class="coll" role="search" aria-label="Filter ${spec.label}">
    <label class="sr" for="q-${kind}">Search ${spec.label}</label><input class="search" type="search" id="q-${kind}" data-coll="${kind}" data-key="q" value="${esc(s.q)}" placeholder="Search ${spec.label}">
    ${few ? '' : `<button class="btn collbtn" type="button" data-coll-sheet="${kind}" aria-expanded="${!!UI.collSheet[kind]}" aria-controls="cf-${kind}">Filter${nActive ? ` · ${nActive}` : ''}</button><span class="collfilters${UI.collSheet[kind] ? ' open' : ''}" id="cf-${kind}"><span class="sortgrp">${spec.sorts.length <= 4 ? `<span class="lbl" id="sort-l-${kind}">Sort</span>${segc(`sort-${kind}`, s.sort, spec.sorts, `sort-l-${kind}`, `data-coll="${kind}" data-key="sort"`)}` : `<label class="sr" for="sort-${kind}">Sort by</label><select id="sort-${kind}" data-coll="${kind}" data-key="sort">${spec.sorts.map(([v,l]) => `<option value="${v}" ${s.sort===v?'selected':''}>Sort: ${l}</option>`).join('')}</select>`}<button class="btn icon" type="button" data-coll-dir="${kind}" aria-label="${s.dir==='asc' ? 'Ascending; switch to descending' : 'Descending; switch to ascending'}">${icon('up', 'i')}</button></span>`}
    ${few ? '' : `${spec.filters.filter(([k]) => !(kind === 'activity' && ['month','feature'].includes(k) && D.log.length < 30)).map(([k,l,opts]) => opts.length <= 4 ? `<span class="sr" id="f-${kind}-${k}">${l}</span>${segc(`f-${kind}-${k}`, s[k], opts, `f-${kind}-${k}`, `data-coll="${kind}" data-key="${k}"`)}`
      : `<label class="sr" for="f-${kind}-${k}">${l}</label><select id="f-${kind}-${k}" data-coll="${kind}" data-key="${k}">${opts.map(([v,t]) => `<option value="${v}" ${s[k]===v?'selected':''}>${t}</option>`).join('')}</select>`).join('')}</span>`}
    ${active ? '' : `<span class="count">${plural(total, ...spec.noun)}</span>`}
    ${active ? `<span class="collend"><span class="count">${shown} of ${total}</span><button class="btn quiet" type="button" data-coll-clear="${kind}">Clear filters</button></span>` : ''}
  </div><style>[data-coll-dir="${kind}"] svg{transform:rotate(${s.dir==='asc'?0:180}deg)}</style>`;
}
const noResults = () => '<div class="noresults">Nothing matches these filters.</div>';

function moreRow(what, shown, total, step){ return total > shown ? `<div class="morerow"><button class="btn small" type="button" data-more="${what}">Show ${Math.min(step, total - shown)} more</button><span class="small muted">${shown} of ${total}</span></div>` : ''; }
