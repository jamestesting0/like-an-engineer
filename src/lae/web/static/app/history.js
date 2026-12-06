// History: work, decisions, preferences and house rules.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

function entry(l, solo, dated, inFeature){
  if (solo) return entryFull(l);
  const f = l.feature ? feat(l.feature) : null, ev = l.evidence[0], bits = [];
  if (l.status === 'in-progress') bits.push(chip('In progress', 'info'));
  if (l.release) bits.push(`<span><span class="t-ok">${icon('live')}</span>${releaseWhere(l)}</span>`);
  // Work checked in several runs says what every run showed ("3 test runs passed: 22, 4 and 18 automated tests").
  if (ev) bits.push(`<span><span class="t-ok">${glyph('evidence')}</span>${rich(l.evidencePlain || ev.plain)}</span>`);
  // `checked` is what someone tried by hand: only that is "Reported working".
  if (l.checked.length) bits.push(`<span><span class="t-ok">${glyph('reported')}</span>Reported working</span>`);
  if (l.recheck) bits.push(`<span><span class="${l.recheck.exit ? 't-bad' : 't-ok'}">${glyph(l.recheck.exit ? 'failing' : 'evidence')}</span>Earlier work re-checked</span>`);
  // A row says that something wasn't checked, with its first clause when that is short; the whole note is on the
  // entry's page, one click away.
  if (l.notChecked) { const what = shortClause(l.notCheckedWhat || ''); bits.push(`<span class="nc"><span class="t-warn">${icon('alert')}</span><span>Not checked${what ? ': ' + rich(what) : ''}</span></span>`); }
  if (l.stamped && !l.checkpoint) bits.push(`<span><span class="t-warn">${icon('alert')}</span>Not saved yet</span>`);
  if (l.undoRequested) bits.push('<span>Undo requested · waiting for agent</span>');
  return `<article class="entry" id="${l.id}"><time datetime="${l.date}">${dated ? fmtAt(l.date, true) : fmtTime(l.date)}</time><div>
    <p class="t"><a href="#/activity/${l.id}">${rich(l.title)}</a></p>
    <div class="proof"><span class="kind">${esc(l.type)}${l.origin ? ' · before LAE' : ''}${f && !inFeature ? ` · ${rich(f.title)}` : ''}</span>${bits.join('')}</div>
  </div></article>`;
}
function entryFull(l){
  const f = l.feature ? feat(l.feature) : null, ev = l.evidence[0], rc = l.recheck, hist = !!l.origin, wf = l.workflow && wfOf(l.workflow.id);
  const evLine = (e, label) => `<div class="proofline"><span class="t-ok">${glyph('evidence')}</span><span><strong>${label}</strong> ${rich(e.plain)}${e.out ? '' : ' · output not on this computer'}${disclosure('Evidence', `<pre><span class="cmd">${esc(e.command)}</span>\n${e.out ? esc(e.out) : '(output not on this computer)'}\nexit ${e.exit} · receipt ${esc(e.id)}${l.checkpoint ? ` · checkpoint ${esc(l.checkpoint)}` : ''}</pre>`)}</span></div>`;
  let undo = '';
  if (UI.undoOpen === l.id) {
    const later = D.log.filter(x => x.checkpoint && x.date > l.date && (x.files||[]).some(p => (l.files||[]).includes(p)));
    const live = D.live && l.date <= D.live.since, fs = l.files || [];
    const cant = [fs.some(p => /email/.test(p)) ? 'emails already sent can’t be unsent' : '', fs.some(p => /bookings|db/.test(p)) ? 'what was already saved stays in the database' : ''].filter(Boolean);
    undo = `<div class="undo-panel" id="undo-${l.id}" role="region" aria-label="Undo this change">
      <p><strong>Undoing puts the code back as it was before “${rich(l.title)}”.</strong> The records stay, and what it built shows as undone.</p>
      ${later.length ? `<p class="small">Later work changed the same files (${later.map(x => `“${rich(x.title)}”`).join(', ')}). Your agent may need to undo that too, and will ask you first.</p>` : ''}
      ${live ? `<p class="small">This change is live at ${esc(D.live.where)}. Undoing it here doesn’t change the live version until the next release.</p>` : ''}
      ${cant.length ? `<p class="small">Not undone by this: ${cant.join('; ')}.</p>` : ''}
      ${disclosure('Files', `<p class="mono" style="margin-top:6px">${fs.map(esc).join(', ')}</p>`)}
      <div class="actions" style="margin-top:10px"><button class="btn primary small" type="button" data-undo-ask="${l.id}" aria-label="Ask agent to undo this">Ask agent</button><button class="btn quiet small" type="button" data-undo-cancel="1">Cancel</button></div></div>`;
  }
  const checkpoint = l.checkpoint && !hist ? `<div class="actions" style="margin-top:10px"><span class="cp">${icon('flag')}Checkpoint saved</span>${l.undoRequested ? '' : iconButton('undo', 'Undo this change', `data-undo="${l.id}" aria-expanded="${UI.undoOpen === l.id}"`)}${undo}</div>` : '';
  if (l.incident) return incidentDetail(l, checkpoint);
  return `<article class="work-record" id="${l.id}">
    <header class="record-header"><h1>${rich(l.title)}</h1>
      <div class="meta"><time datetime="${l.date}">${fmtAt(l.date)}</time><span class="kind">${esc(l.type)}</span>${hist ? chip(esc(l.origin), 'accent') : ''}${l.status==='in-progress' ? chip('In progress', 'info') : ''}${l.undoRequested ? chip('Undo requested · waiting for agent') : ''}${f ? `<a href="#/features/${f.slug}">${rich(f.title)}</a>` : ''}</div>
    </header>
    ${l.release && /^Version \S+ is live \(.*\)\.$/.test(l.summary) ? '' /* `lae release` writes this summary; it repeats the title */ : `<p class="sum">${ownerRich(l.summary, {commands:true})}</p>`}
    ${l.workflow ? `<p class="proofline"><span class="t-muted">${icon('workflow')}</span><span>Followed the workflow <a href="#/workflows/${l.workflow.id}/versions/${l.workflow.version}">${wf ? rich(wf.title) : esc(l.workflow.id)}, version ${l.workflow.version}</a></span></p>` : ''}
    ${l.image ? `<a class="attachment" href="/api/attachment/${encodeURIComponent(l.image)}" target="_blank" rel="noopener"><img class="shot" src="/api/attachment/${encodeURIComponent(l.image)}" alt="Screenshot you attached"></a>` : ''}
    ${l.release ? `<p class="proofline"><span class="t-ok">${icon('live')}</span><span>${releaseWhere(l)} ${D.live && D.live.log === l.id ? 'since' : 'on'} ${fmtShort(l.date)}</span></p>` : ''}
    ${ev ? evLine(ev, 'Evidence attached:') : ''}
    ${l.how ? `<p class="proofline"><span class="t-ok">${glyph('reported')}</span><span><strong>Reported:</strong> ${ownerRich(l.how, {commands:true})}</span></p>` : ''}
    ${rc ? evLine(rc, `Earlier work re-checked (${rc.covers.join(', ')}):`) : ''}
    ${hist ? '<p class="work-history-note small soft">Nothing was checked at the time.</p>' : ''}
    ${l.notChecked ? `<p class="proofline"><span class="t-warn">${icon('alert')}</span><span>${l.notCheckedWhat ? `<strong>Not checked:</strong> ${rich(l.notCheckedWhat)}.` : rich(l.notChecked)}</span></p>` : ''}
    ${l.stamped && !l.checkpoint ? `<p class="proofline"><span class="t-warn">${icon('alert')}</span><span>Not saved as a checkpoint yet. Your agent asks you in the chat before saving (Settings: Ask me first).</span></p>` : ''}
    ${checkpoint}
  </article>`;
}
/* ----- History: what happened and why (web-app.md §3, History) ----- */
const HISTORY = [['all', 'All'], ['work', 'Work'], ['incidents', 'Incidents'], ['decisions', 'Decisions']];
const historyHref = k => k === 'all' ? '#/history' : `#/history/${k}`;
// A piece of work or a decision opened from History goes back to the view it was opened from.
const historyCrumb = fallback => `<a class="crumb" href="${historyHref(UI.historyFilter || fallback)}">${icon('back')}History</a>`;
function historyHead(cur){
  const miss = missingReasons().length;
  const control = cur === 'incidents' ? '<a class="btn primary" href="#/problem/incidents">Report problem</a>'
    : cur === 'decisions' && miss ? `<a class="btn small" href="#/decisions/review" aria-label="Add reasons: ${plural(miss, 'decision')} without one">${miss === 1 ? 'Add reason' : 'Add reasons'}</a>` : '';
  return `<div class="head${control ? ' history-head' : ''}"><h1>History</h1>${control}</div>
    ${tabBar('History', HISTORY.map(([k, l]) => [k, historyHref(k), l]), cur)}`;
}
// Grouped by day, newest first.
const byDay = (items, dateOf, row) => { const days = [];
  items.forEach(x => { const d = dateOf(x).slice(0, 10); if (!days.length || days.at(-1)[0] !== d) days.push([d, []]); days.at(-1)[1].push(x); });
  // One list, its days quiet labels inside it: a day with one entry is a row like any other, not a box of its own.
  return `<section class="panel elist">${days.map(([d, xs]) => `<h2 class="day">${fmtDay(d)}</h2>${xs.map(row).join('')}`).join('')}</section>`; };
function vHistory(filter){
  filter = HISTORY.some(([k]) => k === filter) ? filter : 'all';
  UI.historyFilter = filter;
  if (filter === 'decisions') return vDecisions();
  if (filter === 'incidents') return `<div class="page">${historyHead(filter)}${incidentList()}</div>`;
  if (!D.log.length && (filter === 'work' || !D.decisions.length)) return `<div class="page">${historyHead(filter)}${emptyCard(`Nothing recorded yet. Your agent adds each piece of work here when it finishes it, and each decision with why it was made.`)}</div>`;
  const unrecorded = D.unrecorded.length ? `<p class="small soft ico" style="margin:-8px 0 16px"><span class="t-warn">${icon('alert')}</span><span>Not written up yet: ${plural(D.unrecorded.length,'earlier conversation')}${D.outside ? `, ${D.outside.n} changes ${esc(D.outside.who)} made outside LAE` : ''}. Waiting for agent.</span></p>` : '';
  return `<div class="page">${historyHead(filter)}${unrecorded}${filter === 'work' ? workList() : timeline()}</div>`;
}
function incidentFlow(l){
  const [id, v] = l.incident.affectedFlow.split('@');
  const flow = D.flows.find(f => f.id === id && f.kind === 'System flow');
  return {flow, v, available:flow && (!v || flow.versions.some(x => `v${x.v}` === v))};
}
function incidentText(l){
  const i = l.incident;
  return [l.id, l.title, wordCut(i.report, 240), wordCut(i.impact, 240), wordCut(i.cause, 240), incidentFlow(l).flow?.title, i.affectedFlow].filter(Boolean).join('\n');
}
function incidentList(){
  const all = D.log.filter(l => l.incident);
  if (!all.length) return emptyCard('No incidents recorded.');
  const hits = collApply('incidents', all, {text:incidentText, status:l => l.incident.closed ? 'closed' : 'open', sortKey:{date:l => l.at || '', title:l => bare(l.title).toLowerCase()}});
  const rows = hits.slice(0, UI.incidentLimit).map(l => {
    const report = l.incident.report;
    const extra = report && report !== l.title && !report.startsWith(l.title) ? `<p class="why">${rich(wordCut(report, 140))}</p>` : '';
    const time = l.date ? `<time datetime="${esc(l.at)}">${fmtAt(l.date)}</time>` : '';
    return `<article class="entry">${time}<div><p class="t"><a href="#/activity/${l.id}">${rich(l.title)}</a></p><div class="proof">${chip(l.incident.closed ? 'Closed' : 'Open', l.incident.closed ? '' : 'info')}</div>${extra}</div></article>`;
  });
  return `${collBar('incidents', hits.length, all.length)}<section class="panel">${rows.join('') || noResults()}</section>${moreRow('incidents', rows.length, hits.length, 20)}`;
}
function incidentDetail(l, checkpoint){
  const i = l.incident, {flow, v, available} = incidentFlow(l);
  const place = {live:'Live version', local:'On my computer', unsure:'Place unknown'};
  const reporter = i.by === 'owner' ? 'you' : i.by === D.project.clientSlug ? D.project.client : i.by;
  const outcome = {'partial':'Partial response', 'inconclusive':'Inconclusive', 'abandoned':'Stopped', 'no-code-change':'No code change'}[l.status];
  const diagnosis = {unknown:'Cause unknown', suspected:'Suspected cause', supported:'Supported by recorded evidence'}[i.diagnosis];
  const section = (name, body) => `<section class="incident-section"><h2>${name}</h2><div class="incident-body">${body}</div></section>`;
  const picture = `/api/attachment/${encodeURIComponent(l.image)}`;
  const affected = i.requirements.map(id => { const r = findReq(id); return r ? `<a href="#/features/${r.feature.slug}/req/${r.id}">${rich(r.text)}</a>` : esc(id); });
  if (available) {
    const dated = v && flow.versions.find(x => `v${x.v}` === v);
    const rec = (dated || flow).recovery?.find(x => x.key === i.recoveryCase);
    const href = rec ? recoveryAddress(flow, rec.key, dated?.v) : flowHref(flow) + (v ? '/' + v : '');
    affected.unshift(`<a href="${href}">${rich(rec ? rec.title : flow.title)} · ${v ? 'Version ' + esc(v.slice(1)) : 'Current flow'}</a>`);
  }
  else if (i.affectedFlow) affected.unshift(`Flow ${esc(flow?.title || i.affectedFlow)} · ${v ? 'version unavailable' : 'unavailable'}`);
  const followUp = i.followUp.map(id => {
    const work = D.log.find(x => x.id === id), decision = D.decisions.find(x => x.id === id);
    if (work) return `<a href="#/activity/${encodeURIComponent(id)}">${rich(work.title)}</a>`;
    if (decision) return `<a href="#/decisions/${encodeURIComponent(id)}">${rich(decision.title)}</a>`;
    return esc(id);
  });
  const checks = [...l.evidence, ...(l.recheck ? [l.recheck] : [])].map(e => disclosure(
    `${e.exit === 0 ? 'Check passed' : 'Check failed'}${e.on ? ' · ' + esc(e.on) : ''}`,
    `${e.plain ? richBlock(e.plain) : ''}<p class="small soft">Receipt ${esc(e.id)} · Exit ${esc(e.exit)}</p><a href="/api/evidence-output/${encodeURIComponent(e.id)}" target="_blank" rel="noopener">Open check output</a>`)).join('');
  const response = [i.response, l.how, l.notChecked].filter(Boolean).map(richBlock).join('') + checks + checkpoint;
  const prevention = [i.prevention, i.closed && l.followUps].filter(Boolean).map(richBlock).join('')
    + (followUp.length ? `<ul class="blocklist">${followUp.map(link => `<li>${link}</li>`).join('')}</ul>` : '');
  return `<article class="incident-record">
    <header class="record-header"><h1>${rich(l.title)}</h1>
    <p class="meta">${chip(i.closed ? 'Closed' : 'Open', i.closed ? '' : 'info')}${outcome ? `<span>${outcome}</span>` : ''}<span>${esc(place[i.on] || i.on || 'Place unknown')}</span>${l.date ? `<span>Reported ${fmtAt(l.date)}${reporter ? ' by ' + esc(reporter) : ''}</span>` : ''}${i.began ? `<span>Began ${fmtAt(i.began)}</span>` : ''}</p></header>
    ${!i.closed && l.followUps ? `<aside class="incident-next" aria-label="Next check"><h2>Next check</h2>${richBlock(l.followUps)}</aside>` : ''}
    <div class="panel">
    ${section('What happened', `<p class="incident-quote">${esc(i.report || 'No original report recorded.')}</p>${i.hasImage ? `<a href="${picture}" target="_blank" rel="noopener"><img loading="lazy" src="${picture}" alt="Screenshot attached to the report"></a>` : l.image ? '<p class="soft">Screenshot unavailable.</p>' : ''}`)}
    ${section('Impact', i.impact ? richBlock(i.impact) : '<p class="soft">Unknown</p>')}
    <section class="incident-section"><div class="incident-section-head"><h2>Cause and evidence</h2>${chip(diagnosis, i.diagnosis === 'suspected' ? 'warn' : '')}</div>
      ${i.cause || i.source ? `<div class="incident-body">${i.cause ? richBlock(i.cause) : ''}${i.source ? disclosure('Evidence for the cause', richBlock(i.source)) : ''}</div>` : ''}</section>
    ${response ? section('Response and verification', response) : ''}
    ${prevention ? section('Prevention', prevention) : ''}
    ${affected.length ? section('Affected records', `<ul class="blocklist">${affected.map(link => `<li>${link}</li>`).join('')}</ul>`) : ''}
    </div>
  </article>`;
}
function workList(){
  const items = collApply('activity', D.log, {text:l => l.title + ' ' + l.summary, type:l => l.type, month:l => l.date.slice(0, 7), feature:l => l.feature || '', sortKey:{date:l => l.date, type:l => l.type + l.date, title:l => l.title}});
  const s = UI.coll.activity, dated = s.sort === 'date', shown = items.slice(0, UI.actLimit), filtered = s.q || COLL.activity.filters.some(([k]) => s[k] !== 'all');
  const list = !items.length ? `<section class="panel">${noResults()}</section>` : dated ? byDay(shown, l => l.date, l => entry(l)) : `<section class="panel">${shown.map(l => entry(l)).join('')}</section>`;
  let months = '';
  if (dated && !filtered && items.length > shown.length) { const ks = [...new Set(items.slice(shown.length).map(l => l.date.slice(0, 7)))];
    months = `<section class="panel" style="margin-top:22px" aria-labelledby="h-earlier">${cardHead('Earlier, by month', '', 'h-earlier')}<ul class="list">${ks.map(k => { const ls = items.filter(l => l.date.startsWith(k)), rel = ls.filter(l => l.type === 'Release').length, fix = ls.filter(l => l.type === 'Bug fix').length;
      return `<li><button type="button" class="rowlink rowbtn" data-month="${k}"><span class="t">${monthName(k)}</span> <span class="small soft">· ${plural(ls.length,'piece of work','pieces of work')}${rel ? ' · ' + plural(rel,'release') : ''}${fix ? ' · ' + plural(fix,'bug fix','bug fixes') : ''}</span></li>`; }).join('')}</ul></section>`; }
  return `${collBar('activity', items.length, D.log.length)}${list}${moreRow('act', shown.length, items.length, 20)}${months}`;
}
/* Work, with the decisions made along the way at their time. A decision only proposed isn't history yet: it waits
   in Needs you, and under Decisions. */
function timeline(){
  // Work, decisions, and what you (or your client) did: agreements, approvals, answers; and each change to a risk.
  const all = [...D.log.map(l => ({l, at:l.date})), ...D.decisions.filter(d => d.status !== 'proposed' && d.at).map(d => ({d, at:d.at})), ...(D.historyEvents || []).map(e => ({e, at:e.at}))];
  const items = collApply('history', all, {text:x => x.l ? x.l.title + ' ' + x.l.summary : x.d ? `${x.d.title} ${x.d.summary} ${x.d.why || ''}` : `${x.e.title} ${x.e.detail}`, sortKey:{date:x => x.at, title:x => (x.l || x.d || x.e).title}});
  const entries = togetherDecisions(items), shown = entries.slice(0, UI.histLimit), row = x => x.l ? entry(x.l) : x.ds ? decisionGroup(x.ds) : x.d ? decisionEntry(x.d) : eventEntry(x.e);
  const list = !items.length ? `<section class="panel">${noResults()}</section>` : UI.coll.history.sort === 'date' ? byDay(shown, x => x.at, row) : `<section class="panel">${shown.map(row).join('')}</section>`;
  return `${collBar('history', items.length, all.length)}${list}${moreRow('hist', shown.length, entries.length, 30)}`;
}
/* What every decision in a list shares is said once, above it: who decided and when, when all share it, and a reason
   label two in three share ("13 of 15: original reason unknown"). Rows then show only what sets them apart, so amber
   marks an exception, never the rule. */
function sharedOnce(ds){
  if (ds.length < 4) return {};
  const by = ds.every(d => d.decided === ds[0].decided && d.date === ds[0].date) ? `${ds[0].decided} · ${ds[0].date}` : '';
  const n = {}; ds.forEach(d => { n[d.reason] = (n[d.reason] || 0) + 1; });
  const [reason, k] = Object.entries(n).sort((a, b) => b[1] - a[1])[0];
  const quiet = k >= ds.length * 2 / 3 && reason !== 'study' ? reason : '';
  const said = quiet && `${k === ds.length ? 'All' : `${k} of ${ds.length}`}: ${lc(REASON[quiet][0])}`;
  return { by, reason: quiet, said, line: [esc(by), said].filter(Boolean).join(' · ') };
}
// Decisions LAE found in the code while it learned the project, with no reason recorded, are one entry per day: the
// adoption marks them (decided by the agent before LAE's own records begin: `by: found`), never their times. One with
// a reason, or made later, keeps its own row. Fewer than three stay rows too.
const foundTogether = d => d.by === 'found' && d.reason === 'unknown';
function togetherDecisions(xs){
  const days = new Map(), out = [];
  for (const x of xs) { if (!x.d || !foundTogether(x.d)) { out.push(x); continue; }
    const k = x.at.slice(0, 10); let g = days.get(k); if (!g) { g = { ds: [], at: x.at }; days.set(k, g); out.push(g); } g.ds.push(x.d); }
  return out.flatMap(x => x.ds && x.ds.length < 3 ? x.ds.map(d => ({ d, at: d.at })) : [x]);
}
function decisionGroup(ds){
  return `<details class="entry whole" data-kind="decisions" data-keep="dg:${ds[0].id}" ${UI.openGroups['dg:' + ds[0].id] || ds.some(d => location.hash.split('/').includes(d.id)) ? 'open' : ''}>
    <summary><span class="t">${plural(ds.length, 'decision')} ${lc(ds[0].decided)}</span>
      <time datetime="${ds[0].at}">${fmtTime(ds[0].at)}</time>
      <span class="proof"><span class="kind">Original reasons unknown</span></span></summary>
    <ul class="dgroup">${ds.map(d => `<li id="${d.id}"><a href="#/decisions/${d.id}">${rich(d.title)}</a></li>`).join('')}</ul>
  </details>`;
}
// A reason written before decisions linked their study names it by ID ("Adopted from the study STU-261121-R3SN"):
// the page shows the study's question instead, linked.
const studyRefs = html => html.replace(/\bSTU-\d{6}-[A-Z0-9]{4}\b/g, id => { const st = (D.studies || []).find(x => x.id === id); return st ? `<a href="#/studies/${st.slug}">${rich(st.question)}</a>` : id; });
// A decision in a timeline: who decided, its reason's label (a chip when the reason is missing or a draft, said once,
// never followed by a sentence saying the same) and the reason. `inFeature`: on its feature's page, which names it.
function decisionEntry(d, inFeature){
  const tone = REASON[d.reason][1], why = d.reason === 'unknown' ? '' : d.why;
  return `<article class="entry" data-kind="decision" id="${d.id}"><time datetime="${d.at}">${inFeature ? fmtAt(d.at, true) : fmtTime(d.at)}</time><div>
    <p class="t"><a href="#/decisions/${d.id}">${rich(d.title)}</a></p>
    <div class="proof"><span class="kind">Decision · ${esc(d.decided)}${d.feature && !inFeature ? ` · ${rich(feat(d.feature).title)}` : ''}</span>${decStateChip(d)}${tone === 'muted' ? '' : chip(reasonLabel(d), tone)}</div>
    ${tone === 'muted' || why ? `<p class="why">${tone === 'muted' ? `<span class="soft">${reasonLabel(d)}${d.whyFrom ? `, ${rich(fileCode(d.whyFrom[0].toLowerCase() + d.whyFrom.slice(1)))}` : ''}</span>${why ? ' · ' : ''}` : ''}${why ? studyRefs(rich(fileCode(wordCut(why, 130)))) : ''}</p>` : ''}
  </div></article>`;
}
// What you (or your client) did, as History lists it: an agreement, an approval, an answer; and a risk that changed.
const EVENT = {'spec-agreed':'Agreed', 'plan-approved':'Plan approved', 'flow-approved':'Steps approved', answer:'Answered', health:'Risk'};
function eventHref(e){
  const [key, , v] = String(e.ref || '').split(' ');
  if (e.kind === 'spec-agreed') { const f = D.features.find(x => x.key === key); return f ? `#/features/${f.slug}/versions/${String(v).replace(/^v/, '')}` : null; }
  if (e.kind === 'plan-approved') return D.plans.some(p => p.key === key) ? `#/plans/${key}` : null;
  if (e.kind === 'flow-approved') return `#/map/flows/${encodeURIComponent(e.ref)}`;
  if (e.kind === 'answer') { const f = D.features.find(x => (x.questions || []).some(q => q.id === e.ref)); return f ? `#/features/${f.slug}/reqs` : null; }
  return e.kind === 'health' ? '#/guide/g-health' : null;
}
function eventEntry(e, dated){
  const href = eventHref(e), who = e.who === 'you' ? 'You' : e.who === 'client' ? esc(D.project.client || 'Your client') : e.who ? esc(e.who) : '';
  return `<article class="entry" data-kind="event" data-event="${esc(e.kind)}"><time datetime="${e.at}">${dated ? fmtAt(e.at, true) : fmtTime(e.at)}</time><div>
    <p class="t">${href ? `<a href="${href}">${rich(e.title)}</a>` : rich(e.title)}</p>
    <div class="proof"><span class="kind">${EVENT[e.kind] || 'Event'}${who ? ` · ${who}` : ''}</span>${e.detail === 'withdrawn' ? chip('Withdrawn') : ''}</div>
    ${e.detail && e.detail !== 'withdrawn' ? `<p class="why">${e.kind === 'answer' ? `“${rich(e.detail)}”` : rich(e.detail)}</p>` : ''}
  </div></article>`;
}
function vEntry(id){
  const l = D.log.find(x => x.id === id);
  if (!l && UI.savedIncident === id) return `<div class="page">${historyCrumb('incidents')}<div class="head"><h1>Report saved</h1></div>${UI.loadingSavedIncident ? emptyCard('Loading the report…') : `<section class="panel empty"><div class="actions"><span>Refresh to open the report.</span><button class="btn" type="button" data-incident-refresh="1">Refresh</button></div></section>`}</div>`;
  if (!l) return notFound();
  const back = l.incident ? `<a class="crumb" href="${historyHref(UI.incidentOrigin || 'incidents')}">${icon('back')}${UI.incidentOrigin ? 'History' : 'Incidents'}</a>` : historyCrumb('work');
  return `<div class="page">${back}${entryFull(l)}</div>`;
}
const PSTAT = {adopted:['Adopted','muted'], proposed:['Proposed','warn'], conflicting:['Proposed · conflicting','bad'], retired:['Retired','muted']};
function vPrefs(){
  // "House rule" is a kind, not a state: said in words, and only when the list holds both kinds.
  const mixed = D.prefs.some(p => p.rule) && D.prefs.some(p => !p.rule), many = D.prefs.length > 12, retired = D.prefs.filter(p => p.status === 'retired').length, ORDP = {conflicting:0, proposed:1, adopted:2, retired:3};
  const ps = (many ? D.prefs.filter(p => UI.showRetired || p.status !== 'retired').slice().sort((a, b) => ORDP[a.status] - ORDP[b.status]) : D.prefs).filter(p => p.status !== 'proposed' && p.status !== 'conflicting');
  const proposed = D.prefs.filter(p => p.status === 'proposed' || p.status === 'conflicting'), kind = p => p.rule ? 'house rule' : 'preference';
  const review = proposed.length ? focusReview({ key: 'prefs', label: `Adopt this ${proposed.length > 1 ? 'one' : kind(proposed[0])}?`, items: proposed, done: '',
    body: p => `<p class="meta"><span class="id">${esc(p.id)}</span><span class="kind">${cap(kind(p))}</span>${p.conflict ? chip(`Conflicts with ${esc(p.conflict)}`, 'bad') : ''}</p><p style="font-weight:600;margin-top:6px">${rich(p.plain || p.text)}</p>${p.plain ? technicalDetail(`<p>${rich(fileCode(p.text))}</p>`) : ''}<p class="small soft" style="margin-top:6px">${rich(fileCode(p.source))}</p>`,
    answers: [{ key: 'a', label: 'Adopt', icon: 'check', primary: true, attrs: p => `data-pref="${p.id}" data-to="adopted"` }, { key: 'n', label: 'Don’t adopt', icon: 'close', attrs: p => `data-pref="${p.id}" data-to="retired"` }] }) : '';
  return `<div class="page">${historyCrumb('decisions')}<div class="head"><h1>Preferences and house rules</h1></div>
  ${review ? `<div style="margin-bottom:22px">${review}</div>` : ''}
  <section class="panel"><table class="reqs"><thead><tr><th>ID</th><th>${mixed ? 'Preference or house rule' : D.prefs.every(p => p.rule) ? 'House rule' : 'Preference'}</th><th>Source</th><th>Status</th><th><span class="sr">Actions</span></th></tr></thead><tbody>
  ${ps.map(p => { const [l,tn] = PSTAT[p.status]; return `<tr><td><span class="id">${esc(p.id)}</span></td><td>${p.plain ? `${rich(p.plain)}${technicalDetail(`<p>${rich(fileCode(p.text))}</p>`)}` : rich(fileCode(p.text))}${mixed && p.rule ? '<span class="small muted kindline">House rule</span>' : ''}${p.conflict ? `<br><span class="small t-bad">Conflicts with ${p.conflict}</span>` : ''}</td><td class="small soft srccol" data-label="Source">${rich(fileCode(p.source))}</td><td data-label="Status">${chip(l, tn === 'muted' ? '' : tn)}</td><td>${p.status === 'adopted' ? `<button class="btn quiet small" type="button" data-pref="${p.id}" data-to="retired" aria-label="Retire ${esc(p.id)}">Retire</button>` : p.status !== 'retired' ? `<button class="btn small" type="button" data-pref="${p.id}" data-to="adopted" aria-label="Adopt ${esc(p.id)}">Adopt</button>` : `<button class="btn quiet small" type="button" data-pref="${p.id}" data-to="adopted" aria-label="Adopt ${esc(p.id)} again">Adopt again</button>`}</td></tr>`; }).join('')}
  </tbody></table>${many && retired ? `<p style="padding:12px 18px">${action(`${UI.showRetired ? 'Hide' : 'Show'} retired`, { aria: `${UI.showRetired ? 'Hide' : 'Show'} retired (${retired})`, attrs: 'data-retired="1"' })}</p>` : ''}</section></div>`;
}
/* History's Decisions: the ledger, an index beside the decision selected. `#/decisions/<id>` opens it selected. */
function vDecisions(id, sub){
  if (id === 'review') return vReview(sub);
  if (id === 'preferences') return vPrefs();
  const prefs = `<p class="ldfoot">${action('See preferences', { aria: `See preferences: ${plural(D.prefs.length, 'preference or house rule', 'preferences and house rules')}`, href: '#/decisions/preferences' })}</p>`;
  if (!D.decisions.length) return `<div class="page">${historyHead('decisions')}<section class="panel">${emptyLine(`No decisions recorded yet. Your agent records important choices here, with the reason and what they mean for you.`)}${prefs}</section></div>`;
  // A decision opens as its own page, with a crumb back to the list, as every other record does (a piece of work, a
  // client note, a plan).
  const alone = id && D.decisions.find(x => x.id === id);
  if (alone) return `<div class="page">${historyCrumb('decisions')}${decisionDetail(alone, true)}</div>`;
  const replaced = D.decisions.filter(x => x.status === 'replaced').length, pool = D.decisions.filter(x => UI.showReplaced || x.status !== 'replaced' || x.id === id);
  const items = collApply('decisions', pool, {text:d => d.title + ' ' + d.summary, reason:d => d.reason, by:d => d.by, feature:d => d.feature || '', sortKey:{date:d => d.iso, title:d => d.title}});
  const shown = items.slice(0, UI.decLimit), shared = sharedOnce(shown);
  return `<div class="page">${historyHead('decisions')}${collBar('decisions', items.length, pool.length)}
  <div class="ld">
    <section class="panel">${items.length ? `${shared.line ? `<p class="small soft ldnote">${shared.line}</p>` : ''}<ul class="list">${shown.map(x => { const meta = [shared.by ? '' : `<span>${esc(x.decided)} · ${esc(x.date)}</span>`, x.reason === shared.reason ? '' : REASON[x.reason][1] === 'muted' ? `<span>${reasonLabel(x)}</span>` : chip(reasonLabel(x), REASON[x.reason][1]), decStateChip(x)].join('');
      return `<li><a href="#/decisions/${x.id}"><span class="t">${rich(x.title)}</span>${meta ? `<span class="meta" style="margin-top:4px">${meta}</span>` : ''}</a></li>`; }).join('')}</ul>` : noResults()}
      ${items.length > shown.length ? `<div class="morerow" style="padding:0 18px 14px"><button class="btn small" type="button" data-more="dec" aria-label="Show ${Math.min(30, items.length - shown.length)} more">Show more</button><span class="small muted">${shown.length} of ${items.length}</span></div>` : ''}
      ${replaced ? `<p style="padding:0 18px 14px">${action(`${UI.showReplaced ? 'Hide' : 'Show'} replaced`, { aria: `${UI.showReplaced ? 'Hide' : 'Show'} replaced decisions (${replaced})`, attrs: 'data-replaced="1"' })}</p>` : ''}${prefs}</section>
  </div></div>`;
}
/* `alone`: the decision is the whole page (one column), so its title is the page's heading. */
// A field the agent filled with a placeholder ("Not recorded.") is an empty field.
const filled = xs => (xs || []).filter(x => !/^(?:not recorded|none|unknown|n\/a)\.?$/i.test(String(x).trim()));
function decisionDetail(d, alone){
  const options = filled(d.options), [, rt] = REASON[d.reason], rl = reasonLabel(d), comp = D.comps[d.comp], h = alone ? 'h1' : 'h2', st = d.study && (D.studies || []).find(x => x.id === d.study), w = d.withdrawn;
  const related = [d.feature && `<a class="btn small" href="#/features/${d.feature}/history">Feature: ${rich(feat(d.feature).title)}</a>`, st && `<a class="btn small" href="#/studies/${st.slug}">Study: ${rich(st.question)}</a>`,
    comp && `<a class="btn small" href="${partHref(d.comp)}">Part: ${rich(comp.title)}</a>`].filter(Boolean);
  return `<article class="panel detail" aria-labelledby="dt">
    <div class="meta"><span>${esc(d.decided)} · ${esc(d.date)}</span>${rt === 'muted' ? `<span>${rl}</span>` : `${chip(rl, rt)}`}${decStateChip(d)}</div>
    <${h} id="dt" tabindex="-1">${rich(d.title)}</${h}><p class="soft" style="font-size:16px">${rich(d.summary)}</p>
    ${d.status === 'proposed' ? decideRow(d) : ''}
    ${w ? `<p class="small soft" style="margin-top:6px">Withdrawn ${esc(w.date)} by ${w.by === 'you' ? 'you' : w.by === 'client' ? esc(D.project.client || 'your client') : esc(w.by)}${w.why ? `: ${rich(w.why)}` : ''}</p>` : ''}
    ${d.forYou ? `<section><h3>What this means for you</h3><p class="callout">${rich(d.forYou)}</p></section>` : ''}
    ${d.why && d.reason !== 'unknown' ? `<section><h3>Why</h3><p>${studyRefs(rich(fileCode(d.why)))}</p>${d.whyFrom ? `<p class="small soft" style="margin-top:4px">${rich(fileCode(d.whyFrom))}</p>` : ''}</section>` : `<section><a class="btn small" href="#/decisions/review/${d.id}">Add reason</a></section>`}
    ${options.length ? `<section><h3>Other options considered</h3><ul style="margin:0;padding-left:18px">${options.map(o => `<li>${rich(o)}</li>`).join('')}</ul></section>` : ''}
    ${filled(d.revisit).length ? `<section><h3>Revisit if</h3>${d.revisit.length > 1 ? `<ul style="margin:0;padding-left:18px">${d.revisit.map(x => `<li>${rich(x)}</li>`).join('')}</ul>` : `<p>${rich(d.revisit[0])}</p>`}</section>` : ''}
    ${d.technical ? technicalDetail(richBlock(d.technical)) : ''}
    ${related.length ? `<section><h3>Related</h3><div class="trail">${related.join('')}</div></section>` : ''}
  </article>`;
}
/* The owner's yes or no to a decision the agent recommends. "Not this" asks why and tells the agent; the decision stays
   proposed until the agent proposes another or drops it. */
function decideRow(d){
  if (d.notThis.length) return `<p class="small decided" id="dec-said" tabindex="-1">You said not this: “${rich(d.notThis.at(-1))}” <span class="soft">· Waiting for agent</span></p>`;
  const asking = UI.decNot === d.id;
  return `<section class="decide" aria-label="Your decision"><div class="actions"><span class="t-warn small decide-st">${icon('alert')}Waiting for your decision</span>
      <button class="btn primary" type="button" data-dec-accept="${d.id}">Accept</button><button class="btn quiet" type="button" data-dec-not="${d.id}" aria-expanded="${asking}">Not this</button></div>
    ${asking ? `<form id="dec-not" data-dec="${d.id}" class="note"><label class="lbl" for="dec-why">Why not?</label><textarea id="dec-why" rows="3"></textarea>
      <div class="actions" style="margin-top:10px"><button class="btn primary small" type="submit" aria-label="Ask agent to change it">Ask agent</button><button class="btn quiet small" type="button" data-dec-not-cancel="${d.id}">Cancel</button></div></form>` : ''}</section>`;
}
function vReview(focus){
  const all = D.decisions.filter(d => d.reason === 'unknown' || d.reviewDraft);
  // #/decisions/review/<id> opens the review at that decision (once: Skip then moves on from it).
  if (focus && UI.reviewFocus !== focus) { UI.reviewFocus = focus; const i = all.findIndex(d => d.id === focus); if (i >= 0) UI.review.reasons = i; }
  const body = d => `<p class="meta"><span>${esc(d.decided)} · ${esc(d.date)}</span>${chip(d.reviewDraft ? 'Agent draft · added later' : 'Original reason unknown', 'warn')}</p>
    <h2 style="margin:8px 0 4px"><a class="tl" href="#/decisions/${d.id}">${rich(d.title)}</a></h2><p class="small soft" style="margin-bottom:12px">${rich(d.summary)}</p>
    <form id="review-form" novalidate><label class="lbl" for="rv-${d.id}">Why was this decided?</label><textarea id="rv-${d.id}" data-reason="${d.id}" rows="3" placeholder="${esc(bare(d.hint || 'Leave it empty and skip if you don’t remember.'))}">${esc(d.reviewDraft || '')}</textarea></form>`;
  return `<div class="page">${historyCrumb('decisions')}<div class="head"><h1>Add reasons</h1></div>
  ${focusReview({ key: 'reasons', label: 'Why was this decided?', items: all, body, done: 'Every decision has a reason.',
    answers: [{ key: 's', label: 'Save reason', icon: 'check', primary: true, submit: true, attrs: () => 'form="review-form"' }, { key: 'k', label: 'Skip', icon: 'chev', attrs: () => 'data-review-go="1"' }] })}
  ${all.length ? `<div class="actions" style="margin-top:14px">${action('Ask agent', { aria: 'Ask agent to draft the empty ones', attrs: 'data-draft-rest="1"' })}</div>` : ''}</div>`;
}
