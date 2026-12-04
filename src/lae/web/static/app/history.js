// History: work, decisions, preferences and house rules.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

function entry(l, solo, dated){
  if (solo) return entryFull(l);
  const f = l.feature ? feat(l.feature) : null, ev = l.evidence[0], bits = [];
  if (l.status === 'in-progress') bits.push(chip('In progress', 'info'));
  if (l.release) bits.push(`<span><span class="t-ok">${icon('live')}</span>${releaseWhere(l)}</span>`);
  // Work checked in several runs says what every run showed ("3 test runs passed: 22, 4 and 18 automated tests").
  if (ev) bits.push(`<span><span class="t-ok">${glyph('evidence')}</span>${rich(l.evidencePlain || ev.plain)}</span>`);
  if (l.how && l.checked.length) bits.push(`<span><span class="t-ok">${glyph('reported')}</span>Reported working</span>`);
  if (l.recheck) bits.push(`<span><span class="${l.recheck.exit ? 't-bad' : 't-ok'}">${glyph(l.recheck.exit ? 'failing' : 'evidence')}</span>Earlier work re-checked</span>`);
  // A row says that something wasn't checked, with its first clause when that is short; the whole note is on the
  // entry's page, one click away.
  if (l.notChecked) { const what = shortClause(l.notCheckedWhat || ''); bits.push(`<span class="nc"><span class="t-warn">${icon('alert')}</span><span>Not checked${what ? ': ' + rich(what) : ''}</span></span>`); }
  if (l.stamped && !l.checkpoint) bits.push(`<span><span class="t-warn">${icon('alert')}</span>Not saved yet</span>`);
  if (l.undoRequested) bits.push('<span>Undo requested · waiting for agent</span>');
  return `<article class="entry" id="${l.id}"><time datetime="${l.date}">${dated && l.date.slice(0, 10) !== D.now.slice(0, 10) ? fmtShort(l.date) : fmtTime(l.date)}</time><div>
    <p class="t"><a href="#/activity/${l.id}">${rich(l.title)}</a></p>
    <div class="proof"><span class="kind">${esc(l.type)}${l.origin ? ' · before LAE' : ''}${f ? ` · ${rich(f.title)}` : ''}</span>${bits.join('')}</div>
  </div></article>`;
}
function entryFull(l){
  const f = l.feature ? feat(l.feature) : null, ev = l.evidence[0], rc = l.recheck, hist = !!l.origin, wf = l.workflow && wfOf(l.workflow.id);
  const evLine = (e, label) => `<div class="proofline"><span class="t-ok">${glyph('evidence')}</span><span><strong>${label}</strong> ${rich(e.plain)}${e.out ? '' : ' · output not on this computer'}${disclosure('Evidence', `<pre><span class="cmd">${esc(e.command)}</span>\n${e.out ? esc(e.out) : '(output not on this computer)'}\nexit ${e.exit} · receipt ${esc(e.id)}${l.checkpoint ? ` · checkpoint ${esc(l.checkpoint)}` : ''}</pre>`)}</span></div>`;
  let undo = '';
  if (UI.undoOpen === l.id) {
    const later = D.log.filter(x => x.checkpoint && x.date > l.date && (x.files||[]).some(p => (l.files||[]).includes(p)));
    const live = D.live && l.date <= D.live.since, fs = l.files || [];
    const cant = [fs.some(p => /email/.test(p)) ? 'emails already sent can’t be unsent' : '', fs.some(p => /bookings|db/.test(p)) ? 'bookings already saved stay in the database' : ''].filter(Boolean);
    undo = `<div class="undo-panel" id="undo-${l.id}" role="region" aria-label="Undo this change">
      <p><strong>Undoing puts the code back as it was before “${rich(l.title)}”.</strong> The records stay, and what it built shows as undone.</p>
      ${later.length ? `<p class="small">Later work changed the same files (${later.map(x => `“${rich(x.title)}”`).join(', ')}). Your agent may need to undo that too, and will ask you first.</p>` : ''}
      ${live ? `<p class="small">This change is live at ${esc(D.live.where)}. Undoing it here doesn’t change the live version until the next release.</p>` : ''}
      ${cant.length ? `<p class="small">Not undone by this: ${cant.join('; ')}.</p>` : ''}
      ${disclosure('Files', `<p class="mono" style="margin-top:6px">${fs.map(esc).join(', ')}</p>`)}
      <div class="actions" style="margin-top:10px"><button class="btn primary small" type="button" data-undo-ask="${l.id}">Ask your agent to undo this</button><button class="btn quiet small" type="button" data-undo-cancel="1">Cancel</button></div></div>`;
  }
  // The page's h1 is the entry's title, so the entry starts with what kind of work it was.
  return `<article class="entry solo" id="${l.id}"><time datetime="${l.date}">${fmtShort(l.date)}, ${fmtTime(l.date)}</time><div>
    <div class="meta" style="margin-bottom:4px"><span class="kind">${esc(l.type)}</span>${hist ? chip('From project history', 'accent') : ''}${l.status==='in-progress' ? chip('In progress', 'info') : ''}${l.undoRequested ? chip('Undo requested · waiting for agent') : ''}${f ? `<a href="#/features/${f.slug}">${rich(f.title)}</a>` : ''}</div>
    ${l.release && /^Version \S+ is live \(.*\)\.$/.test(l.summary) ? '' /* `lae release` writes this summary; it repeats the title */ : `<p class="sum">${ownerRich(l.summary, {commands:true})}</p>`}
    ${l.workflow ? `<p class="proofline"><span class="t-muted">${icon('workflow')}</span><span>Followed the workflow <a href="#/workflows/${l.workflow.id}/versions/${l.workflow.version}">${wf ? rich(wf.title) : esc(l.workflow.id)}, version ${l.workflow.version}</a></span></p>` : ''}
    ${l.image ? `<a href="/api/attachment/${encodeURIComponent(l.image)}" target="_blank" rel="noopener"><img class="shot" src="/api/attachment/${encodeURIComponent(l.image)}" alt="Screenshot you attached"></a>` : ''}
    ${l.release ? `<p class="proofline"><span class="t-ok">${icon('live')}</span><span>${releaseWhere(l)} ${D.live && D.live.log === l.id ? 'since' : 'on'} ${fmtShort(l.date)}</span></p>` : ''}
    ${ev ? evLine(ev, 'Evidence attached:') : ''}
    ${l.how ? `<p class="proofline"><span class="t-ok">${glyph('reported')}</span><span><strong>Reported:</strong> ${ownerRich(l.how, {commands:true})}</span></p>` : ''}
    ${rc ? evLine(rc, `Earlier work re-checked (${rc.covers.join(', ')}):`) : ''}
    ${hist ? `<p class="small soft" style="margin-top:6px">${esc(l.origin)}. Nothing was checked at the time.</p>` : ''}
    ${l.notChecked ? `<p class="proofline"><span class="t-warn">${icon('alert')}</span><span>${l.notCheckedWhat ? `<strong>Not checked:</strong> ${rich(l.notCheckedWhat)}.` : rich(l.notChecked)}</span></p>` : ''}
    ${l.stamped && !l.checkpoint ? `<p class="proofline"><span class="t-warn">${icon('alert')}</span><span>Not saved as a checkpoint yet. Your agent asks you in the chat before saving (Settings: Ask me first).</span></p>` : ''}
    ${l.checkpoint && !hist ? `<div class="actions" style="margin-top:10px"><span class="cp">${icon('flag')}Checkpoint saved</span>${l.undoRequested ? '' : `<button class="btn quiet small" type="button" data-undo="${l.id}" aria-expanded="${UI.undoOpen === l.id}">${icon('undo')}Undo this change</button>`}${undo}</div>` : ''}
  </div></article>`;
}
/* ----- History: what happened and why (web-app.md §3, History) ----- */
const HISTORY = [['all', 'All'], ['work', 'Work'], ['decisions', 'Decisions']];
const historyHref = k => k === 'all' ? '#/history' : `#/history/${k}`;
// A piece of work or a decision opened from History goes back to the view it was opened from.
const historyCrumb = fallback => `<a class="crumb" href="${historyHref(UI.historyFilter || fallback)}">${icon('back')}History</a>`;
function historyHead(cur){
  const miss = missingReasons().length;
  return `<div class="head"><h1>History</h1>${cur === 'decisions' && miss ? `<a class="btn primary" href="#/decisions/review">Add ${plural(miss, 'reason')}</a>` : ''}</div>
    ${tabBar('History', HISTORY.map(([k, l]) => [k, historyHref(k), l]), cur)}`;
}
// Grouped by day, newest first.
const byDay = (items, dateOf, row) => { const days = [];
  items.forEach(x => { const d = dateOf(x).slice(0, 10); if (!days.length || days.at(-1)[0] !== d) days.push([d, []]); days.at(-1)[1].push(x); });
  return days.map(([d, xs]) => `<h2 class="day">${fmtDay(d)}</h2><section class="panel">${xs.map(row).join('')}</section>`).join(''); };
function vHistory(filter){
  filter = HISTORY.some(([k]) => k === filter) ? filter : 'all';
  UI.historyFilter = filter;
  if (filter === 'decisions') return vDecisions();
  if (!D.log.length && (filter === 'work' || !D.decisions.length)) return `<div class="page">${historyHead(filter)}<section class="panel empty">Nothing recorded yet. Your agent adds each piece of work here when it finishes it, and each decision with why it was made.</section></div>`;
  const unrecorded = D.unrecorded.length ? `<p class="small soft ico" style="margin:-8px 0 16px"><span class="t-warn">${icon('alert')}</span><span>Not written up yet: ${plural(D.unrecorded.length,'earlier conversation')}${D.outside ? `, ${D.outside.n} changes ${esc(D.outside.who)} made outside LAE` : ''}. Waiting for agent.</span></p>` : '';
  return `<div class="page">${historyHead(filter)}${unrecorded}${filter === 'work' ? workList() : timeline()}</div>`;
}
function workList(){
  const items = collApply('activity', D.log, {text:l => l.title + ' ' + l.summary, type:l => l.type, month:l => l.date.slice(0, 7), feature:l => l.feature || '', sortKey:{date:l => l.date, type:l => l.type + l.date, title:l => l.title}});
  const s = UI.coll.activity, dated = s.sort === 'date', shown = items.slice(0, UI.actLimit), filtered = s.q || COLL.activity.filters.some(([k]) => s[k] !== 'all');
  const list = !items.length ? `<section class="panel">${noResults()}</section>` : dated ? byDay(shown, l => l.date, l => entry(l)) : `<section class="panel">${shown.map(l => entry(l)).join('')}</section>`;
  let months = '';
  if (dated && !filtered && items.length > shown.length) { const ks = [...new Set(items.slice(shown.length).map(l => l.date.slice(0, 7)))];
    months = `<section class="panel" style="margin-top:22px" aria-labelledby="h-earlier">${cardHead('Earlier, by month', '', 'h-earlier')}<ul class="list">${ks.map(k => { const ls = items.filter(l => l.date.startsWith(k)), rel = ls.filter(l => l.type === 'Release').length, fix = ls.filter(l => l.type === 'Bug fix').length;
      return `<li><button type="button" class="linkbtn" data-month="${k}">${monthName(k)}</button> <span class="small soft">· ${plural(ls.length,'piece of work','pieces of work')}${rel ? ' · ' + plural(rel,'release') : ''}${fix ? ' · ' + plural(fix,'bug fix','bug fixes') : ''}</span></li>`; }).join('')}</ul></section>`; }
  return `${collBar('activity', items.length, D.log.length)}${list}${moreRow('act', shown.length, items.length, 20)}${months}`;
}
/* Work, with the decisions made along the way at their time. A decision only proposed isn't history yet: it waits
   in Needs you, and under Decisions. */
function timeline(){
  const all = [...D.log.map(l => ({l, at:l.date})), ...D.decisions.filter(d => d.status !== 'proposed' && d.at).map(d => ({d, at:d.at}))];
  const items = collApply('history', all, {text:x => x.l ? x.l.title + ' ' + x.l.summary : `${x.d.title} ${x.d.summary} ${x.d.why || ''}`, sortKey:{date:x => x.at, title:x => (x.l || x.d).title}});
  const shown = items.slice(0, UI.histLimit), row = x => x.l ? entry(x.l) : decisionEntry(x.d);
  const list = !items.length ? `<section class="panel">${noResults()}</section>` : UI.coll.history.sort === 'date' ? byDay(shown, x => x.at, row) : `<section class="panel">${shown.map(row).join('')}</section>`;
  return `${collBar('history', items.length, all.length)}${list}${moreRow('hist', shown.length, items.length, 30)}`;
}
// A reason written before decisions linked their study names it by ID ("Adopted from the study STU-261121-R3SN"):
// the page shows the study's question instead, linked.
const studyRefs = html => html.replace(/\bSTU-\d{6}-[A-Z0-9]{4}\b/g, id => { const st = (D.studies || []).find(x => x.id === id); return st ? `<a href="#/studies/${st.slug}">${rich(st.question)}</a>` : id; });
function decisionEntry(d){
  const tone = REASON[d.reason][1];
  return `<article class="entry" data-kind="decision" id="${d.id}"><time datetime="${d.at}">${fmtTime(d.at)}</time><div>
    <p class="t"><a href="#/decisions/${d.id}">${rich(d.title)}</a></p>
    <div class="proof"><span class="kind">Decision${d.feature ? ` · ${rich(feat(d.feature).title)}` : ''}</span>${decStateChip(d)}</div>
    <p class="why"><span class="t-${tone}">${reasonLabel(d)}${d.whyFrom ? `, ${rich(fileCode(d.whyFrom[0].toLowerCase() + d.whyFrom.slice(1)))}` : ''}</span>${d.why ? ` · ${studyRefs(rich(fileCode(wordCut(d.why, 130))))}` : ''}</p>
  </div></article>`;
}
function vEntry(id){
  const l = D.log.find(x => x.id === id); if (!l) return notFound();
  return `<div class="page">${historyCrumb('work')}<div class="head"><h1>${rich(l.title)}</h1></div><section class="panel">${entryFull(l)}</section></div>`;
}
const PSTAT = {adopted:['Adopted','muted'], proposed:['Proposed','warn'], conflicting:['Proposed · conflicting','bad'], retired:['Retired','muted']};
function vPrefs(){
  // "House rule" is a kind, not a state: said in words, and only when the list holds both kinds.
  const mixed = D.prefs.some(p => p.rule) && D.prefs.some(p => !p.rule), many = D.prefs.length > 12, retired = D.prefs.filter(p => p.status === 'retired').length, ORDP = {conflicting:0, proposed:1, adopted:2, retired:3};
  const ps = many ? D.prefs.filter(p => UI.showRetired || p.status !== 'retired').slice().sort((a, b) => ORDP[a.status] - ORDP[b.status]) : D.prefs;
  return `<div class="page">${historyCrumb('decisions')}<div class="head"><h1>Preferences and house rules</h1></div>
  <section class="panel"><table class="reqs"><thead><tr><th>ID</th><th>${mixed ? 'Preference or house rule' : D.prefs.every(p => p.rule) ? 'House rule' : 'Preference'}</th><th>Source</th><th>Status</th><th><span class="sr">Actions</span></th></tr></thead><tbody>
  ${ps.map(p => { const [l,tn] = PSTAT[p.status]; return `<tr><td><span class="id">${esc(p.id)}</span></td><td>${p.plain ? `${rich(p.plain)}${disclosure('Technical detail', `<p>${rich(fileCode(p.text))}</p>`, 'more small')}` : rich(fileCode(p.text))}${mixed && p.rule ? '<span class="small muted kindline">House rule</span>' : ''}${p.conflict ? `<br><span class="small t-bad">Conflicts with ${p.conflict}</span>` : ''}</td><td class="small soft srccol">${rich(fileCode(p.source))}</td><td>${tn==='muted' ? `<span class="small soft">${l}</span>` : `${chip(l, tn)}`}</td><td>${p.status === 'adopted' ? `<button class="btn quiet small" type="button" data-pref="${p.id}" data-to="retired">Retire</button>` : p.status !== 'retired' ? `<button class="btn small" type="button" data-pref="${p.id}" data-to="adopted">Adopt</button>` : `<button class="btn quiet small" type="button" data-pref="${p.id}" data-to="adopted">Adopt again</button>`}</td></tr>`; }).join('')}
  </tbody></table>${many && retired ? `<p class="small" style="padding:12px 18px"><button class="linkbtn" type="button" data-retired="1">${UI.showRetired ? 'Hide' : 'Show'} retired (${retired})</button></p>` : ''}</section></div>`;
}
/* History's Decisions: the ledger, an index beside the decision selected. `#/decisions/<id>` opens it selected. */
function vDecisions(id){
  if (id === 'review') return vReview();
  if (id === 'preferences') return vPrefs();
  const prefs = `<p class="small ldfoot"><a href="#/decisions/preferences">Preferences and house rules</a> <span class="muted">${D.prefs.length}</span></p>`;
  if (!D.decisions.length) return `<div class="page">${historyHead('decisions')}<section class="panel"><p class="empty">No decisions recorded yet. Your agent records important choices here, with the reason and what they mean for you.</p>${prefs}</section></div>`;
  // In one column the list and a decision are separate views, so tapping one shows it instead of a page further down.
  const one = single(), alone = one && id && D.decisions.find(x => x.id === id);
  if (alone) return `<div class="page">${historyCrumb('decisions')}${decisionDetail(alone, true)}</div>`;
  const replaced = D.decisions.filter(x => x.status === 'replaced').length, pool = D.decisions.filter(x => UI.showReplaced || x.status !== 'replaced' || x.id === id);
  const items = collApply('decisions', pool, {text:d => d.title + ' ' + d.summary, reason:d => d.reason, by:d => d.by, feature:d => d.feature || '', sortKey:{date:d => d.iso, title:d => d.title}});
  const d = id ? items.find(x => x.id === id) : one ? null : items[0], shown = items.slice(0, Math.max(UI.decLimit, d ? items.indexOf(d) + 1 : 0));
  return `<div class="page">${historyHead('decisions')}${collBar('decisions', items.length, pool.length)}
  <div class="ld">
    <section class="panel">${items.length ? `<ul class="list">${shown.map(x => `<li><a href="#/decisions/${x.id}" ${d && x.id===d.id?'aria-current="true"':''}><span class="t">${rich(x.title)}</span><span class="meta" style="margin-top:4px"><span>${esc(x.decided)} · ${esc(x.date)}</span><span class="t-${REASON[x.reason][1]}">${reasonLabel(x)}</span>${decStateChip(x)}</span></a></li>`).join('')}</ul>` : noResults()}
      ${items.length > shown.length ? `<div class="morerow" style="padding:0 18px 14px"><button class="btn small" type="button" data-more="dec">Show ${Math.min(30, items.length - shown.length)} more</button><span class="small muted">${shown.length} of ${items.length}</span></div>` : ''}
      ${replaced ? `<p class="small" style="padding:0 18px 14px"><button class="linkbtn" type="button" data-replaced="1">${UI.showReplaced ? 'Hide' : 'Show'} replaced decisions (${replaced})</button></p>` : ''}${prefs}</section>
    ${d ? decisionDetail(d) : one ? '' : `<section class="panel empty">${items.length ? 'Select a decision.' : 'No decision selected.'}</section>`}
  </div></div>`;
}
/* `alone`: the decision is the whole page (one column), so its title is the page's heading. */
function decisionDetail(d, alone){
  const [, rt] = REASON[d.reason], rl = reasonLabel(d), comp = D.comps[d.comp], h = alone ? 'h1' : 'h2', st = d.study && (D.studies || []).find(x => x.id === d.study), w = d.withdrawn;
  const related = [d.feature && `<a href="#/features/${d.feature}/decisions">Feature: ${rich(feat(d.feature).title)}</a>`, st && `<a href="#/studies/${st.slug}">Study: ${rich(st.question)}</a>`,
    comp && `<a href="${partHref(d.comp)}">Part: ${rich(comp.title)}</a>`].filter(Boolean);
  return `<article class="panel detail" aria-labelledby="dt">
    <div class="meta"><span>${esc(d.decided)} · ${esc(d.date)}</span>${rt === 'muted' ? `<span>${rl}</span>` : `${chip(rl, rt)}`}${decStateChip(d)}</div>
    <${h} id="dt" tabindex="-1">${rich(d.title)}</${h}><p class="soft" style="font-size:16px">${rich(d.summary)}</p>
    ${d.status === 'proposed' ? decideRow(d) : ''}
    ${w ? `<p class="small soft" style="margin-top:6px">Withdrawn ${esc(w.date)} by ${w.by === 'you' ? 'you' : w.by === 'client' ? esc(D.project.client || 'your client') : esc(w.by)}${w.why ? `: ${rich(w.why)}` : ''}</p>` : ''}
    ${d.forYou ? `<section><h3>What this means for you</h3><p class="callout">${rich(d.forYou)}</p></section>` : ''}
    <section><h3>Why</h3>${d.why ? `<p>${studyRefs(rich(fileCode(d.why)))}</p>${d.whyFrom ? `<p class="small soft" style="margin-top:4px">${rich(fileCode(d.whyFrom))}</p>` : ''}` : `<p class="soft">The reason wasn’t recorded when this was decided.</p><div class="actions" style="margin-top:10px"><a class="btn small" href="#/decisions/review">Add reasons</a></div>`}</section>
    ${d.options.length ? `<section><h3>Other options considered</h3><ul style="margin:0;padding-left:18px">${d.options.map(o => `<li>${rich(o)}</li>`).join('')}</ul></section>` : ''}
    ${d.revisit.length ? `<section><h3>Revisit if</h3>${d.revisit.length > 1 ? `<ul style="margin:0;padding-left:18px">${d.revisit.map(x => `<li>${rich(x)}</li>`).join('')}</ul>` : `<p>${rich(d.revisit[0])}</p>`}</section>` : ''}
    ${d.technical ? `${disclosure('Technical detail', richBlock(d.technical))}` : ''}
    ${related.length ? `<section><h3>Related</h3><div class="trail">${related.join('')}</div></section>` : ''}
  </article>`;
}
/* The owner's yes or no to a decision the agent recommends. "Not this" asks why and tells the agent; the decision stays
   proposed until the agent proposes another or drops it. */
function decideRow(d){
  if (d.notThis.length) return `<p class="small decided" id="dec-said" tabindex="-1">You said not this: “${rich(d.notThis.at(-1))}” <span class="soft">· Waiting for agent</span></p>`;
  const asking = UI.decNot === d.id;
  return `<section class="decide" aria-label="Your decision"><div class="actions"><span class="t-warn small decide-st">${icon('alert')}Waiting for your decision</span>
      <button class="btn primary" type="button" data-dec-accept="${d.id}">${icon('check')}Accept</button><button class="btn quiet" type="button" data-dec-not="${d.id}" aria-expanded="${asking}">Not this</button></div>
    ${asking ? `<form id="dec-not" data-dec="${d.id}" class="note"><label class="lbl" for="dec-why">Why not?</label><textarea id="dec-why" rows="3"></textarea>
      <div class="actions" style="margin-top:10px"><button class="btn primary small" type="submit">Tell your agent</button><button class="btn quiet small" type="button" data-dec-not-cancel="${d.id}">Cancel</button></div></form>` : ''}</section>`;
}
function vReview(){
  const all = D.decisions.filter(d => d.reason === 'unknown' || d.reviewDraft), items = all.slice(0, 10);
  return `<div class="page">${historyCrumb('decisions')}<div class="head"><div><h1>Add reasons</h1>${all.length > 10 ? `<p class="lede">Showing 10 of ${all.length}. Save these and the next ones appear. Leave a field empty if you don’t remember.</p>` : ''}</div></div>
  ${items.length ? `<form class="panel" id="review-form" style="max-width:760px">
    ${items.map(d => `<div style="padding:18px 22px;border-bottom:1px solid var(--line2)"><p class="meta"><span>${esc(d.decided)} · ${esc(d.date)}</span>${chip(d.reviewDraft ? 'Agent draft · added later' : 'Original reason unknown', 'warn')}</p>
      <h2 style="margin:8px 0 4px">${rich(d.title)}</h2><p class="small soft" style="margin-bottom:10px">${rich(d.summary)}</p>
      <label class="lbl" for="rv-${d.id}">Reason</label><textarea id="rv-${d.id}" data-review="${d.id}" rows="2" placeholder="${esc(bare(d.hint || ''))}">${esc(d.reviewDraft || '')}</textarea></div>`).join('')}
    <div class="actions" style="padding:16px 22px"><button class="btn primary" type="submit">Save</button><a class="btn" href="#/history/decisions">Discard</a><button class="btn quiet" type="button" data-draft-rest="1">Ask agent to draft the empty ones</button></div>
  </form>` : `<section class="panel empty">Every decision has a reason.</section>`}</div>`;
}
