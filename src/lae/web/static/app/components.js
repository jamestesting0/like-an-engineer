// Shared markup: the components every page builds from (DESIGN.md, Components), then icons, status, the list filter
// bar and More rows. A page uses these rather than writing its own markup for the same pattern.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== Components ===== */
// A status chip: one shape for every state. `tone` is ok, warn, bad, info, accent or muted.
const chip = (label, tone = '') => `<span class="chip${tone ? ' ' + tone : ''}">${label}</span>`;
// A label that keeps the width of its bold self, so selecting it moves nothing beside it.
const boldSafe = text => `<span class="bs" data-t="${plainOf(text)}">${text}</span>`;
// A tab bar: the views of one place as pills, each a link, the current one with the selected look. `items` are
// [key, href, label, extra] (extra: a count badge or a chip after the label); `cls` 'wrap' lets the pills wrap.
const tabBar = (label, items, cur, cls = '') => `<nav class="tabs${cls ? ' ' + cls : ''}" aria-label="${label}">${items.map(([key, href, text, extra = '']) => `<a href="${href}" ${cur === key ? 'aria-current="page"' : ''}>${boldSafe(text)}${extra}</a>`).join('')}</nav>`;
// A card's heading row: its title, and what sits at the row's end (a count, a date, an action).
const cardHead = (title, end = '', id = '') => `<div class="panel-h"><h2${id ? ` id="${id}"` : ''}>${title}</h2>${end}</div>`;
// Only opt in when the user can leave a detail (e.g. to inspect a file) and come back.
// The existing toggle handler keeps this per tab. Use the record, not its position in a list.
const keepDisclosure = key => key ? ` data-keep="${esc(key)}"${UI.openGroups[key] ? ' open' : ''}` : '';
const disclosure = (summary, body, cls = 'more', key = '') => `<details class="${cls}"${keepDisclosure(key)}><summary>${summary}</summary><div class="disclosure-body">${body}</div></details>`;
const technicalDetail = body => disclosure('Technical detail', body, 'more technical-toggle');
// An empty state: what will appear here and how, in one quiet sentence, with an action when there's one to take. A
// card of its own (`emptyCard`) where a whole view is empty; a line (`emptyLine`) inside a card or list that has none.
const emptyCard = (text, act = '') => `<section class="panel empty">${text}${act ? `<div class="actions empty-act">${act}</div>` : ''}</section>`;
const emptyLine = (text, tag = 'p') => `<${tag} class="empty">${text}</${tag}>`;
// A list row that opens its record: its ID as a chip when it has one, the title (weight 600), and one quiet line.
const listRow = ({ href, id = '', title, sub = '' }) => `<li><a class="rowlink" href="${href}">${id ? `<span class="id">${esc(id)}</span> ` : ''}<span class="t">${title}</span>${sub ? `<p class="small soft">${sub}</p>` : ''}</a></li>`;
/* A focused review: a long list of the same question (what LAE learned, decisions without a reason, house rules to
   adopt) asked one item at a time. The item, its answers (each with its key, shown on it), how far along it is, and the
   arrow keys to move between items. An answer's button carries the page's own action (`attrs`), so answering works as
   it does anywhere; the answered item leaves `items` on the next state and the next one takes its place. */
const focusReview = ({ key, label, items, body, answers, done = 'Nothing left to check.' }) => {  // `answers`: a list, or item => list
  if (!items.length) return emptyCard(done);
  const i = Math.min(UI.review[key] || 0, items.length - 1), item = items[i];
  if (typeof answers === 'function') answers = answers(item);
  return `<section class="panel review" data-review="${key}" data-review-n="${items.length}" aria-label="${label}">
    <div class="panel-h"><h2>${label}</h2><span class="small muted review-n" aria-live="polite">${i + 1} of ${items.length}</span></div>
    <div class="review-bar" aria-hidden="true"><span style="width:${(i + 1) / items.length * 100}%"></span></div>
    <div class="review-item">${body(item)}</div>
    <div class="actions review-act">${answers.map(a => `<button class="btn${a.primary ? ' primary' : ''} small" type="${a.submit ? 'submit' : 'button'}" data-review-key="${a.key}" aria-keyshortcuts="${a.key}" ${a.attrs(item)}>${a.label}<kbd aria-hidden="true">${a.key.toUpperCase()}</kbd></button>`).join('')}
      <span class="review-nav"><button class="btn icon quiet small" type="button" data-review-go="-1" title="Previous" aria-label="Previous"${i ? '' : ' disabled'}>${icon('back')}</button><button class="btn icon quiet small" type="button" data-review-go="1" title="Next" aria-label="Next"${i < items.length - 1 ? '' : ' disabled'}>${icon('chev')}</button></span></div>
  </section>`; };
// A count badge: the number alone in a quiet pill beside a heading, tab or row, where they name what it counts. Its
// unit ('link', or ['piece of work', 'pieces of work']) is in its tooltip and, for screen readers, in hidden words.
const countBadge = (n, unit) => { const [one, many = one + 's'] = Array.isArray(unit) ? unit : [unit], word = +n === 1 ? one : many;
  return `<span class="cnt" title="${n} ${word}">${n}<span class="sr"> ${word}</span></span>`; };
// An action standing on its own (not inside a sentence): the one quiet button, its words alone (a verb, at most two
// words; what it acts on goes in `aria`, its accessible name, which starts with the words it shows). A link when it
// goes somewhere (`href`), a button when it does something.
const ariaAttr = aria => aria ? ` aria-label="${aria.replace(/<[^>]+>/g, '').replace(/"/g, '&quot;')}"` : '';
// An icon (`ic`) only where it adds meaning: a button whose words a narrow screen hides keeps it.
const action = (label, { href, attrs = '', cls = '', aria = '', ic = '' } = {}) => href
  ? `<a class="btn quiet small${cls ? ' ' + cls : ''}" href="${href}"${ariaAttr(aria)}${attrs ? ' ' + attrs : ''}>${ic ? icon(ic) : ''}${label}</a>`
  : `<button class="btn quiet small${cls ? ' ' + cls : ''}" type="button"${ariaAttr(aria)}${attrs ? ' ' + attrs : ''}>${ic ? icon(ic) : ''}${label}</button>`;
// Who does a step, as an icon only: a person for you, the agent's for your agent, a service's for anyone else; the
// name is in its tooltip and, for screen readers, its accessible name. Never the words beside it.
const actorKind = who => { const w = (who || '').trim().toLowerCase(); return w === 'you' ? 'person' : /^(your )?agent$|^your coding agent$/.test(w) ? 'agent' : 'service'; };
const actor = who => { const name = who || 'No one named', k = actorKind(who);
  return `<span class="actor a-${k}" role="img" title="${esc(name)}" aria-label="${esc(name)}">${icon(k)}</span>`; };
// Navigation on a heading row: an icon button, its tooltip and accessible name saying where it goes.
// A universal action whose icon says it (Copy, Export, Undo, Remove, Add, Back, Filter): an icon button, its name in
// its tooltip and for screen readers. A decision keeps its words.
const iconButton = (ic, label, attrs = '', cls = '') => `<button class="btn icon quiet${cls ? ' ' + cls : ''}" type="button" title="${label}" aria-label="${label}"${attrs ? ' ' + attrs : ''}>${icon(ic)}</button>`;
const iconLink = (ic, label, href, attrs = '', cls = '') => `<a class="btn icon quiet small${cls ? ' ' + cls : ''}" href="${href}" title="${label}" aria-label="${label}"${attrs ? ' ' + attrs : ''}>${icon(ic)}</a>`;
// A popover: a button that opens a small panel under it, over the page (the browser's Popover API: Esc, a click
// outside or the button again closes it). `trigger`: the button's inside; `cls`: its classes; `label`: its accessible
// name and tooltip, for a button whose inside is an icon or a few words; `panel`: classes for the panel.
const popover = (id, trigger, body, { cls = 'btn small', label = '', panel = '' } = {}) =>
  `<button class="${cls}" type="button" popovertarget="${id}"${label ? ` title="${label}" aria-label="${label}"` : ''}>${trigger}</button><div class="pop${panel ? ' ' + panel : ''}" id="${id}" popover>${body}</div>`;
// A popover opens under its button, starting at the button's left edge when the button is in the left half of the
// window and ending at its right edge otherwise, so it never needs measuring first; it follows the page as it scrolls.
function placePop(p){
  const b = document.querySelector(`[popovertarget="${CSS.escape(p.id)}"]`); if (!b) return;
  const r = b.getBoundingClientRect(), left = r.left + r.width / 2 < innerWidth / 2;
  Object.assign(p.style, {top: r.bottom + 6 + 'px', bottom: 'auto', left: left ? r.left + 'px' : 'auto', right: left ? 'auto' : innerWidth - r.right + 'px',
    maxWidth: Math.min(360, left ? innerWidth - r.left - 8 : r.right - 8) + 'px', maxHeight: Math.max(120, innerHeight - r.bottom - 14) + 'px'});
}
document.addEventListener('beforetoggle', e => { if (e.target.classList?.contains('pop') && e.newState === 'open') placePop(e.target); }, true);
addEventListener('scroll', () => document.querySelectorAll('.pop:popover-open').forEach(placePop), {passive: true, capture: true});
addEventListener('resize', () => document.querySelectorAll('.pop:popover-open').forEach(placePop));

// A choice of two to four, as a segmented control: `opts` are [value, label, hint, disabled].
const segc = (name, cur, opts, labelledby, attrs = '') => `<div class="segc" role="radiogroup" aria-labelledby="${labelledby}">${opts.map(([v, l, , dis]) => `<label><input type="radio" name="${name}" value="${esc(v)}" ${cur === v ? 'checked' : ''} ${dis ? 'disabled' : ''} ${attrs}>${boldSafe(l)}</label>`).join('')}</div>`;
// A field that takes a screenshot: pasted or dropped into the box, or chosen with "Add a picture". The picture is kept
// in UI.shots under the form's key until the form is saved, so a redraw keeps it.
const shotBox = (k, id, placeholder, label = '', opts = {}) => { const img = UI.shots[k];
  const attach = label ? `<button type="button" class="btn small" data-shot-add="${esc(k)}">${esc(label)}</button>`
    : `${iconButton('plus', 'Add picture', `data-shot-add="${esc(k)}"`)}<span class="hint-mouse">or paste a screenshot into the box</span>`;
  return `<div class="dropzone" data-shot="${esc(k)}"><textarea id="${id}" rows="4" placeholder="${placeholder}"${opts.required ? ' aria-required="true"' : ''}></textarea>
    <div class="attach">${img ? `<span class="shotprev"><button type="button" class="shotzoom" data-shot-zoom="1" aria-expanded="false" aria-label="Show the picture larger"><img src="${esc(img)}" alt="The picture you added"></button>${iconButton('close', 'Remove picture', `data-shot-remove="${esc(k)}"`)}</span>`
      : attach}<input type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden data-shot-file="${esc(k)}"></div></div>`; };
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
const FSTATUS = {done:['Done','ok'], built:['Built','warn'], partly:['Built · more to build','info'], building:['Being built','info'], defining:['Agreeing what to build','warn'], agreed:['Agreed','ok'], planned:['Approved · not started','info'], idea:['Idea','muted'], paused:['Paused','muted'], dropped:['Dropped','muted']};
function fchip(f){
  if (badFeature(f)) return chip('Couldn’t read', 'bad');
  if (['done','building','built','partly'].includes(f.status) && f.reqs.length) { const c = counts(f), strong = c.confirmed + c.stillpassing + c.evidence;
    if (c.problem) return chip('Problem reported', 'bad');
    if (c.failing) return chip('Check now fails', 'bad');
    if (f.status === 'partly') return chip(...FSTATUS.partly);  // built work and newly agreed requirements not started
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

function collectionFilter(kind, state, key, label, options) {
  const id = 'f-'+kind+'-'+key, attr = `data-coll="${kind}" data-key="${key}"`, decision = kind === 'decisions';
  if (options.length <= 4) {
    const short = {all:'All', given:'At the time', study:'Study', unknown:'Unknown', 'agent-draft':'Agent draft'};
    const choices = decision ? options.map(([v,t]) => [v, v === 'all' || key === 'reason' ? short[v] || t : t]) : options;
    const labelNode = `<span class="${decision ? 'lbl' : 'sr'}" id="${id}">${label}</span>`;
    const control = labelNode + segc(id, state[key], choices, id, attr);
    return decision ? `<div class="decision-facet">${control}</div>` : control;
  }
  return `<label class="sr" for="${id}">${label}</label><select id="${id}" ${attr}>${options.map(([v,t]) => `<option value="${esc(v)}" ${state[key]===v?'selected':''}>${esc(t)}</option>`).join('')}</select>`;
}
function collBar(kind, shown, total){

  const s = UI.coll[kind], spec = COLL[kind];
  const few = total < 10 && !spec.alwaysFilter;
  const active = s.q || spec.filters.some(([k]) => s[k] !== 'all'), nActive = spec.filters.filter(([k]) => s[k] !== 'all').length;
  return `<div class="coll${kind === 'decisions' ? ' coll-decisions' : ''}" role="search" aria-label="Filter ${spec.label}">
    <label class="sr" for="q-${kind}">Search ${spec.label}</label><input class="search" type="search" id="q-${kind}" data-coll="${kind}" data-key="q" value="${esc(s.q)}" placeholder="Search ${spec.label}">
    ${few ? '' : `<button class="btn${kind === 'decisions' ? '' : ' icon'} collbtn" type="button" data-coll-sheet="${kind}" aria-expanded="${!!UI.collSheet[kind]}" aria-controls="cf-${kind}" aria-label="${kind === 'decisions' ? 'Filters' : 'Filter'}${nActive ? ` (${nActive} on)` : ''}"${kind === 'decisions' ? '' : ` title="Filter${nActive ? ` (${nActive} on)` : ''}"`}>${icon('filter')}${kind === 'decisions' ? '<span>Filters</span>' : ''}${nActive ? `<span class="cnt" aria-hidden="true">${nActive}</span>` : ''}</button><span class="collfilters${UI.collSheet[kind] ? ' open' : ''}" id="cf-${kind}"><span class="sortgrp">${spec.sorts.length <= 4 ? `<span class="lbl" id="sort-l-${kind}">Sort</span>${segc(`sort-${kind}`, s.sort, spec.sorts, `sort-l-${kind}`, `data-coll="${kind}" data-key="sort"`)}` : `<label class="sr" for="sort-${kind}">Sort by</label><select id="sort-${kind}" data-coll="${kind}" data-key="sort">${spec.sorts.map(([v,l]) => `<option value="${v}" ${s.sort===v?'selected':''}>Sort: ${l}</option>`).join('')}</select>`}<button class="btn icon" type="button" data-coll-dir="${kind}" aria-label="${s.dir==='asc' ? 'Ascending; switch to descending' : 'Descending; switch to ascending'}">${icon('up', 'i')}</button></span>`}
    ${few ? '' : `${spec.filters.filter(([k]) => !(kind === 'activity' && ['month','feature'].includes(k) && D.log.length < 30)).map(([k,l,opts]) => collectionFilter(kind,s,k,l,opts)).join('')}</span>`}
    ${active ? '' : `<span class="count">${countBadge(total, spec.noun)}</span>`}
    ${active ? `<span class="collend"><span class="count">${shown} of ${total}</span><button class="btn quiet" type="button" data-coll-clear="${kind}">Clear filters</button></span>` : ''}
  </div><style>[data-coll-dir="${kind}"] svg{transform:rotate(${s.dir==='asc'?0:180}deg)}</style>`;
}
const noResults = () => '<div class="noresults">Nothing matches these filters.</div>';

function moreRow(what, shown, total, step){ return total > shown ? `<div class="morerow"><button class="btn small" type="button" data-more="${what}" aria-label="Show ${Math.min(step, total - shown)} more">Show more</button><span class="small muted">${shown} of ${total}</span></div>` : ''; }
