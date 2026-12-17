// Search.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

function monthName(k){ return new Date(k + '-15T12:00').toLocaleDateString('en-GB', {month:'long', year:'numeric'}); }
// Find a part: the parts whose names match what was typed: the same name first, then those that start with it, then
// those that contain it, the shortest name first in each ("order" finds "Order pages").
function partMatches(text){
  const v = text.trim().toLowerCase(), name = id => plain(D.comps[id].title).toLowerCase();
  if (!v) return [];
  const all = Object.keys(D.comps).sort((a, b) => name(a).length - name(b).length);
  return [...new Set([...all.filter(id => name(id) === v), ...all.filter(id => name(id).startsWith(v)), ...all.filter(id => name(id).includes(v))])];
}
// Enter goes to the suggestion chosen with the arrow keys, else to the best match.
function findPartGo(el){
  const v = el.value.trim().toLowerCase(), active = el.getAttribute('aria-activedescendant');
  const chosen = active && document.getElementById(active)?.dataset.part;
  if (!v || (!chosen && el.dataset.went === v)) return;
  el.dataset.went = v;
  const hit = chosen || partMatches(v)[0];
  // No match stays said beside the box until what's typed changes; the toast alone was gone before anyone read it.
  const msg = document.getElementById('findpart-msg');
  suggestParts(el, false);
  if (hit) { location.hash = partHref(hit); return; }
  // Said under the box in the app's own words (DESIGN.md, Detail standard: never the browser's bubble), until the text changes.
  if (msg) { msg.textContent = `No part called “${el.value.trim()}”`; msg.hidden = false; }
}
// The suggestions are the app's own list under the box (a combobox), never the browser's: up to 8 parts, each with
// where it sits. The arrow keys move through them, Enter or a click goes, Esc closes them.
function suggestParts(el, open = true){
  const list = document.getElementById('partsug'); if (!list) return;
  const ids = open ? partMatches(el.value).slice(0, 8) : [];
  list.innerHTML = ids.map((id, i) => { const c = D.comps[id];
    return `<li role="option" id="partsug-${i}" data-part="${esc(id)}" aria-selected="false">${rich(c.title)}<span class="findin">${c.parent && D.comps[c.parent] ? 'In ' + rich(D.comps[c.parent].title) : 'Whole system'}</span></li>`; }).join('');
  list.hidden = !ids.length; el.setAttribute('aria-expanded', !!ids.length); el.removeAttribute('aria-activedescendant');
}
function movePartSuggestion(el, by){
  const opts = [...document.querySelectorAll('#partsug [role=option]')]; if (!opts.length) return;
  const now = opts.findIndex(o => o.id === el.getAttribute('aria-activedescendant')), next = (now + by + opts.length + (now < 0 && by < 0 ? 1 : 0)) % opts.length;
  opts.forEach((o, i) => o.setAttribute('aria-selected', i === next)); el.setAttribute('aria-activedescendant', opts[next].id);
  opts[next].scrollIntoView({block: 'nearest'});
}
document.addEventListener('keydown', e => { if (e.target.id !== 'findpart') return;
  if (e.key === 'Enter') { e.preventDefault(); findPartGo(e.target); }
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (document.getElementById('partsug').hidden) suggestParts(e.target); movePartSuggestion(e.target, e.key === 'ArrowDown' ? 1 : -1); }
  else if (e.key === 'Escape' && !document.getElementById('partsug').hidden) { e.preventDefault(); e.stopPropagation(); suggestParts(e.target, false); } });
document.addEventListener('input', e => { if (e.target.id === 'findpart') { delete e.target.dataset.went; const m = document.getElementById('findpart-msg'); if (m) m.hidden = true; suggestParts(e.target); } });
document.addEventListener('focusout', e => { if (e.target.id === 'findpart') setTimeout(() => { if (document.activeElement !== e.target) suggestParts(e.target, false); }, 150); });
// A press on a suggestion keeps the focus in the box (so the list stays) and goes to that part.
document.addEventListener('mousedown', e => { const o = e.target.closest?.('#partsug [role=option]'); if (!o) return; e.preventDefault();
  const el = document.getElementById('findpart'); suggestParts(el, false); location.hash = partHref(o.dataset.part); });
function findPart(){ return `<label class="sr" for="findpart">Find a part</label><span class="findwrap"><input class="search" id="findpart" type="text" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="partsug" placeholder="Find a part" autocomplete="off" spellcheck="false" aria-describedby="findpart-msg"><ul class="findlist" id="partsug" role="listbox" aria-label="Parts" hidden></ul><span class="ferr findmsg" id="findpart-msg" role="status" hidden></span></span>`; }
const slugify = x => x.toLowerCase().replace(/[^a-z0-9]+/g, '-');
// Search everything (a usability review: "/challenge" found nothing, files were never searched): also files (their
// paths and what they do), what people can do with each part (its commands) and requirements' check steps. A leading
// "/" is ignored, so a command typed as it's used still finds its words.
function searchAll(q){
  const t = q.toLowerCase().replace(/^\/+/, '').trim(), has = (...xs) => xs.some(x => String(x || '').toLowerCase().replace(/`/g, '').includes(t));
  const roleOf = (c, f) => (c.keyFiles.find(([p]) => p === f) || [])[1] || '';
  const fileHref = fileAddress;
  const files = Object.values(D.comps).flatMap(c => c.files.filter(f => has(f, roleOf(c, f))).map(f => ({href: fileHref(f), title: f, sub: `${c.title}${roleOf(c, f) ? ' · ' + roleOf(c, f) : ''}`})))
    .concat((D.mapFiles?.unmapped || []).filter(f => has(f)).map(f => ({href: fileHref(f), title: f, sub: 'Not in any part'})));
  const places = [
    ['System map','Architecture · How it works','#/map/root'],
    ['Flows','How it works','#/map/flows'],
    ['Files','How it works','#/map/files'],
    ['Risks and safeguards','Project guide','#/guide/g-health']
  ];
  if (D.guide.quality) places.push(['Code health','Project guide','#/guide/g-quality']);
  return [
    ['Pages', places.filter(([title,sub]) => has(title,sub)).map(([title,sub,href]) => ({title,sub,href}))],
    ['Performance', seriesList().flatMap(s => {
      if (has('Performance', s.name, s.kind)) return [{title:s.name,sub:perfSource(s),href:metricHref(s)}];
      return s.points.filter(p => has(p.revision,p.change,p.workload)).map(p => ({
        title:p.change,sub:`${s.name} · ${p.revision.slice(0,7)}`,href:metricHref(s,p)}));
    })],
    ['Features', D.features.filter(f => has(f.title, f.summary, f.key)).map(f => ({href:`#/features/${f.slug}`, title:f.title, sub:f.summary}))],
    ['Requirements', allReqs().filter(r => has(r.id, r.text)).map(r => ({href:`#/features/${r.feature.slug}/req/${r.id}`, id:r.id, title:r.text, sub:`${r.feature.title} · ${ST[delivery(r)].label}`}))],
    ['Questions', D.features.flatMap(f => (f.questions || []).filter(x => has(x.id, x.text)).map(x => ({href:x.status === 'open' ? `#/needs/${x.id}` : `#/features/${f.slug}/questions`, id:x.id, title:x.text, sub:`${f.title} · ${x.status === 'open' ? 'open' : x.status}`})))],
    ['Plans', D.plans.filter(p => has(p.key, p.title, p.summary)).map(p => ({href:`#/plans/${p.key}`, title:p.title, sub:p.status === 'waiting' ? 'Waiting for you' : p.status === 'drafting' && !p.changedSince ? 'Being written' : `Approved ${p.approved}${p.changedSince ? ' · being changed' : ''}`}))],
    ['Studies', (D.studies || []).filter(st => has(st.id, st.question, st.short, ...(st.options || []).map(o => o.name))).map(st => ({
      href:`#/studies/${st.slug}`, title:st.question, sub:st.short || (STUDY_STATE[st.status] || STUDY_STATE.draft)[0]}))],
    ['Decisions', D.decisions.filter(d => has(d.id, d.title, d.summary)).map(d => ({href:`#/decisions/${d.id}`, title:d.title, sub:`${REASON[d.reason][0]} · ${decisionDateLabel(d)}`}))],
    ['Incidents', D.log.filter(l => l.incident && has(incidentText(l))).map(l => ({href:`#/activity/${l.id}`, title:l.title, sub:l.incident.closed ? 'Closed' : 'Open'}))],
    ['Work', D.log.filter(l => !l.incident && has(l.id, l.title, l.summary)).map(l => ({href:`#/activity/${l.id}`, title:l.title, sub:`${l.type} · ${fmtShort(l.date)}`}))],
    [notesHeading(D.sources), D.sources.filter(x => has(x.title, x.summary, ...x.quotes.map(y => y.q))).map(x => ({href:`#/notes/${x.id}`, title:x.title, sub:`${x.label || 'Note'} · ${x.type} · ${x.date}`}))],
    ['Parts of the system', Object.entries(D.comps).filter(([, c]) => has(c.title, c.summary)).map(([id, c]) => ({href:partHref(id), title:c.title, sub:c.kind}))],
    ['What people can do', Object.entries(D.comps).flatMap(([id, c]) => (c.canDoLines || []).filter(l => has(l.text)).map(l => ({href: children(id).length ? mapHref(id) : partHref(id), title: l.text.split(/\s+[—–]\s+/)[0], sub: `${c.title}${l.text.includes('—') ? ' · ' + l.text.split(/\s+[—–]\s+/).slice(1).join(' — ') : ''}`})))],
    ['Files', files],
    ['Check steps', allReqs().flatMap(r => (r.check || []).filter(x => has(x)).map(x => ({href:`#/features/${r.feature.slug}/req/${r.id}`, id:r.id, title:x, sub:`${r.feature.title} · how to check ${r.id}`})))],
    ['Flows', systemFlows().flatMap(fl => {
      if (has(fl.title)) return [{href:flowHref(fl), title:fl.title, sub:fl.kind}];
      const rec = recoveryMatch(fl, q);
      return rec ? [{href:recoveryAddress(fl, rec.key), title:rec.title, sub:fl.title}] : [];
    })],
    ['Workflows', [...WFS().filter(w => has(w.title, w.when)).map(w => ({href:`#/workflows/${w.id}`, title:w.title, sub:w.statusWords})),
      ...procedures().filter(fl => has(fl.title)).map(fl => ({href:`#/workflows/${fl.id}`, title:fl.title, sub:'Documented procedure'}))]]
  ].filter(([, a]) => a.length);
}
function vSearch(raw, kind){
  const q = decodeURIComponent(raw || ''), groups = q ? searchAll(q) : [], total = groups.reduce((n, [, a]) => n + a.length, 0);
  const one = kind && groups.find(([k]) => slugify(k) === kind), list = one ? [one] : groups, cap = one ? 50 : 5;
  const refine = `<form class="search-refine" id="search-refine" role="search" aria-label="Refine results"><label class="sr" for="results-q">Search this project</label><input id="results-q" type="search" placeholder="Search this project" autocomplete="off" enterkeyhint="search" value="${esc(q)}"><button class="btn icon" type="submit" aria-label="Search" title="Search">${icon('search')}</button></form>`;
  return `<div class="page search-page">${one ? `<a class="crumb" href="#/search/${encodeURIComponent(q)}">${icon('back')}All results</a>` : ''}<div class="head"><div><h1>Search</h1>${q ? `<p class="lede${total ? '' : ' search-empty-count'}">${plural(total,'result')}<span class="search-echo"> for “${esc(q)}”</span></p>` : '<p class="lede search-start">Use the sidebar search to find a feature, decision or file.</p>'}</div></div>${refine}
  ${list.length ? `<div class="panel sresults">${list.map(([k, a]) => `<section class="sgroup" aria-label="${k}"><h2>${k} ${countBadge(a.length, 'result')}</h2><ul class="list">${a.slice(0, cap).map(x => listRow({ href: x.href, id: x.id, title: rich(x.title), sub: rich(x.sub) })).join('')}</ul>
    ${!one && a.length > cap ? `<p class="smore">${action('Show all', { href: `#/search/${encodeURIComponent(q)}/${slugify(k)}` })}</p>` : one && a.length > cap ? `<p class="small soft smore">Showing the first ${cap}. Add words to narrow it down.</p>` : ''}</section>`).join('')}</div>` : q ? emptyCard(`Nothing matches. Try fewer or different words.`) : ''}</div>`;
}
function resetLimits(k){ if (k === 'activity') UI.actLimit = 20; if (k === 'history') UI.histLimit = 30; if (k === 'incidents') UI.incidentLimit = 20; if (k === 'reqs') UI.allLimit = 50; if (k === 'decisions') UI.decLimit = 30; if (k === 'flows') UI.flowLimit = FLOWS_PER_PAGE; }
// Search everything searches as you type (a usability review: it waited for Enter while the other boxes were live),
// a moment after the last key, keeping the box's focus; Enter still goes at once.
let searchTimer;
document.addEventListener('input', e => { if (e.target.id !== 'gq') return; clearTimeout(searchTimer);
  // A phone's search box lives inside the menu. Don't close the keyboard between two words.
  if (matchMedia(PHONE).matches) return;
  searchTimer = setTimeout(() => { if (!e.target.matches(':focus')) return; const v = e.target.value.trim(), to = v ? '#/search/' + encodeURIComponent(v) : null;
    if (to && location.hash !== to) { if (location.hash.startsWith('#/search/')) { history.replaceState(null, '', to); lastHash = to; render(true); } else location.hash = to; } }, 250); });
