// Features, a feature's page and its requirements.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

// One design for a feature's row everywhere: its title, its chip (or, where the group already says the state, how many
// requirements it has), its line, and its bar when it has more than one kind of progress to show.
function featRow(f, compact, count){
  if (badFeature(f)) return `<li>${errRow(f)}</li>`;
  return `<li><a class="rowlink" href="#/features/${f.slug}"><div class="feat-row"><span class="t">${rich(f.title)}</span>${count ? countBadge(f.reqs.length, 'requirement') : fchip(f)}${sameWords(f.summary, f.title) ? '' : `<p class="small soft full${compact ? ' clamp1' : ''}">${rich(f.summary)}</p>`}${compact || count ? '' : seg(f)}</div></a></li>`;
}
// A group of rows in a card, its count a badge (`count`: countBadge(n, unit)); a folded group opens from its heading.
const groupBox = (key, title, count, body, collapsed) => collapsed
  ? `<details class="panel group" data-keep="${key}" ${UI.openGroups[key] ? 'open' : ''}><summary class="panel-h"><h2>${title} ${count}</h2>${icon('chev','i chev')}</summary>${body}</details>`
  : `<section class="panel">${cardHead(`${title} ${count}`)}${body}</section>`;
const builtBefore = () => { const fs = D.features.filter(f => f.status === 'built' && f.learned && !f.draftChanges && !working(counts(f)) && !badFeature(f)); return fs.length > 1 ? fs : []; };
function builtBeforeBox(fs){
  const when = fs[0].learnedSince ? ` when LAE started (${fmtShort(fs[0].learnedSince)})` : '';
  return `<section class="panel" aria-labelledby="h-before">${cardHead(`Built before LAE · not checked yet ${countBadge(fs.length, 'feature')}`, '', 'h-before')}
    <p class="small soft" style="padding:0 20px 12px">These were already working${when}. Your agent described them from the code; nothing has been checked yet.</p>
    <ul class="list">${fs.map(f => featRow(f, false, true)).join('')}</ul></section>`;
}
// A client note nothing came from yet: no requirement cites it, and none of its quotes became one.
const newFromClient = () => { const cited = new Set(allReqs().map(r => r.src.note).filter(Boolean)); return D.sources.filter(x => !cited.has(x.id) && !x.quotes.some(q => findReq(q.r))); };
const noteMeta = x => `${esc(x.type)} · ${esc(x.date)}${x.people ? ' · ' + esc(x.people) : ''}`;
function vFeatures(sub){
  const view = sub === 'all' ? 'all' : 'list';
  const before = builtBefore(), rest = D.features.filter(f => !before.includes(f)), fresh = newFromClient();
  const notes = fresh.length ? `<section class="panel" aria-labelledby="h-fromclient">${cardHead(`${(h => h === 'Your requests' ? 'Your new requests' : h.startsWith('From ') ? 'New f' + h.slice(1) : 'New notes')(notesHeading(fresh))} ${countBadge(fresh.length, 'note')}`, '', 'h-fromclient')}
    <p class="small soft" style="padding:0 20px 10px;margin-top:-4px">Your agent turns these into features.</p>
    <ul class="list">${fresh.map(x => `<li><a class="rowlink" href="#/notes/${x.id}"><span class="t">${rich(x.title)}</span><p class="small soft">${noteMeta(x)}</p>${x.summary ? `<p class="small soft">${rich(x.summary)}</p>` : ''}</a></li>`).join('')}</ul></section>` : '';
  let list;
  if (!D.features.length) list = `${emptyCard(`No features yet. Tell your agent what you want to build, or add an idea.`)}`;
  else if (!rest.length) list = '';
  else if (rest.length <= 8) {
    // A short list stays one list; what's paused or dropped folds away under it.
    const off = rest.filter(f => ['paused', 'dropped'].includes(f.status)), on = rest.filter(f => !off.includes(f));
    list = `${on.length ? `<section class="panel"><ul class="list">${on.map(f => featRow(f)).join('')}</ul></section>` : ''}${off.length ? groupBox('feat:paused', 'Paused and dropped', countBadge(off.length, 'feature'), `<ul class="list">${off.map(f => featRow(f, true)).join('')}</ul>`, true) : ''}`; }
  else { const used = new Set();
    list = `<div class="stack">${[['attention','Needs attention', f => badFeature(f) || counts(f).problem > 0, false, false],['building','Being built', f => f.status === 'building', false, false],['agreeing','Agreeing and planned', f => ['defining','agreed','planned','partly'].includes(f.status), false, true],['built','Built', f => f.status === 'built', false, true],
      ['ideas','Ideas', f => f.status === 'idea', true, true],['done','Done', f => f.status === 'done', true, true],['paused','Paused and dropped', f => ['paused','dropped'].includes(f.status), true, true]]
      .map(([k, title, test, collapsed, compact]) => { const fs = rest.filter(f => !used.has(f) && test(f)); fs.forEach(f => used.add(f)); return fs.length ? groupBox('feat:' + k, title, countBadge(fs.length, 'feature'), `<ul class="list">${fs.map(f => featRow(f, compact)).join('')}</ul>`, collapsed) : ''; }).join('')}</div>`; }
  return `<div class="page">
  <div class="head"><h1>Features</h1>${sub === 'new' ? '' : `<a class="btn" href="#/features/new">Add idea</a>`}</div>
  ${sub === 'new' ? `<form class="panel" style="padding:18px 20px;margin-bottom:22px" id="idea-form" novalidate><label class="lbl" for="idea">Your idea</label><textarea id="idea" rows="3"${UI.ideaUncertain || UI.savingIdea ? ' readonly' : ''} placeholder="e.g. Send people a text message an hour before class"></textarea>
    <div class="actions" style="margin-top:12px"><button class="btn primary" type="submit">${UI.ideaUncertain ? 'Retry save' : 'Save idea'}</button>${UI.ideaUncertain ? '<a class="btn quiet" href="#/features" data-check-idea>Check Features</a><span class="small muted" role="status">Save not confirmed. Retrying won’t add a second idea.</span>' : '<a class="btn quiet" href="#/features" data-discard>Cancel</a>'}</div></form>` : ''}
  ${tabBar('Feature views', [['list', '#/features', 'By feature'], ['all', '#/features/all', 'All requirements']], view)}
  ${view === 'all' ? reqTable() : `<div class="stack">${notes}${list}${before.length ? builtBeforeBox(before) : ''}</div>`}
</div>`;
}
function reqTable(){
  const items = collApply('reqs', allReqs(), {text:r => r.id + ' ' + r.text, status:delivery, feature:r => r.feature.slug, agreement:r => r.agreement,
    sortKey:{id:r => r.feature.key + String(r.id.split('-')[1]).padStart(3,'0'), status:r => ORDER.indexOf(delivery(r)), feature:r => r.feature.title + r.id}});
  const shown = items.slice(0, UI.allLimit), n = {};
  shown.forEach(r => { const k = delivery(r); n[k] = (n[k] || 0) + 1; });
  // A status two in three rows share is said once, above the table; only the others show theirs.
  const [most, k] = Object.entries(n).sort((a, b) => b[1] - a[1])[0] || [], quiet = shown.length > 5 && k >= shown.length * 2 / 3 ? most : '';
  return `${collBar('reqs', items.length, allReqs().length)}<section class="panel" style="overflow:hidden">${quiet ? `<p class="small soft ldnote">${k === shown.length ? 'All' : `${k} of ${shown.length}`}: ${lc(ST[quiet].label)}${k === shown.length ? '' : '. The others show their status.'}</p>` : ''}${items.length ? `<table class="reqs allreqs"><thead><tr><th>ID</th><th>What it should do</th><th>Feature</th><th>Status</th><th>Came from</th></tr></thead><tbody>
  ${shown.map(r => `<tr data-href="#/features/${r.feature.slug}/req/${r.id}"><td><span class="id">${r.id}</span></td><td><a href="#/features/${r.feature.slug}/req/${r.id}">${rich(r.text)}</a>${proposal(r) ? ' ' + agreeChip(r) : ''}</td><td>${rich(r.feature.title)}</td><td>${delivery(r) === quiet ? '' : status(delivery(r))}</td>${(src => `<td class="small soft"${/^(Read|From|Said|Agent)\b/.test(src) ? '' : ' data-label="Came from"'}>${esc(src)}</td>`)(r.src.agent ? 'Agent assumption' : r.src.chat || r.src.who)}</tr>`).join('')}</tbody></table>` : noResults()}</section>${moreRow('all', shown.length, items.length, 50)}`;
}
// The chips split the requirements without overlap: "Ready to try" holds what works but nobody has tried yet.
const BUCKET = {attention:k => ['failing','problem','recheck','stale','unsaved','built'].includes(k), try:k => ['evidence','reported'].includes(k), confirmed:k => ['confirmed','stillpassing'].includes(k), progress:k => ['building','planned'].includes(k), notstarted:k => ['notstarted','undone'].includes(k)};
function reqList(f, sub){
  const sl = f.slug, big = f.reqs.length > 12;
  if (sub && BUCKET[sub]) UI.reqFilter[sl] = sub;
  const cur = big ? (UI.reqFilter[sl] || 'all') : 'all', rs = cur === 'all' ? f.reqs : f.reqs.filter(r => BUCKET[cur](delivery(r)));
  const shown = rs.slice(0, UI.reqLimit[sl] || 25);
  const chips = big ? `<div class="chips" role="group" aria-label="Show requirements">${[['all','All'],['attention','Needs attention'],['try','Ready to try'],['confirmed','Confirmed'],['progress','Being built or planned'],['notstarted','Not started']]
    .map(([k, l]) => [k, l, k === 'all' ? f.reqs.length : f.reqs.filter(r => BUCKET[k](delivery(r))).length]).filter(([k,, n]) => k === 'all' || n)
    .map(([k, l, n]) => `<button type="button" class="chipbtn" data-reqfilter="${sl}:${k}" aria-pressed="${cur === k}">${l}${countBadge(n, 'requirement')}</button>`).join('')}</div>` : '';
  // The header's status stands for the rows only when all of them have it (Gate B m5: the one row with the problem
  // was the one without a chip).
  const head = plainOf(fchip(f)), same = f.reqs.every(r => ST[delivery(r)]?.label === head) ? head : null;
  return `${chips}<section class="panel">${shown.map(r => reqItem(r, same)).join('') || emptyLine(`No requirements match.`)}</section>${moreRow('req:' + sl, shown.length, rs.length, 25)}${f.notIncluded.length ? `<div class="small soft notincl" style="margin-top:14px"><strong>Not included</strong>${f.notIncluded.length > 1 ? `<ul>${f.notIncluded.map(x => `<li>${rich(x)}</li>`).join('')}</ul>` : `<p>${rich(f.notIncluded[0])}</p>`}</div>` : ''}`;
}
// What a client said, quote by quote, and the requirement each became.
const quoteRow = q => { const r = findReq(q.r);
  return `<li><p class="quote">“${rich(q.q)}”</p><p class="small quote-result">${r ? `<span><a href="#/features/${r.feature.slug}/req/${r.id}">${rich(r.text)}</a> <span class="muted">${r.id}</span></span>${status(delivery(r))}` : `<span class="muted">${q.r ? esc(q.r) : 'Not a requirement yet'}</span>`}</p></li>`; };
// The client notes behind a feature's requirements, each with the quotes that became one of them.
function notesOf(f){
  const ids = new Set(f.reqs.map(r => r.id));
  return D.sources.map(x => { const quotes = x.quotes.filter(q => ids.has(q.r));
    f.reqs.filter(r => r.src.note === x.id && r.src.quote && !quotes.some(q => q.r === r.id)).forEach(r => quotes.push({q:r.src.quote, r:r.id}));
    return {x, quotes}; }).filter(n => n.quotes.length);
}
// The old tabs' addresses land on the tab that now holds what they showed.
const FEATURE_TAB = {client:'reqs', questions:'reqs', activity:'history', decisions:'history', versions:'history', studies:'research'};
function vFeature(slug, tab, focus, vnum, sub){
  const f = feat(slug); if (!f) return notFound();
  if (badFeature(f)) return `<div class="page"><a class="crumb" href="#/features">${icon('back')}Features</a><div class="head"><h1>${rich(f.title)}</h1></div><section class="panel detail">${errRow(f)}</section></div>`;
  if (focus) {
    const r = f.reqs.find(r => r.id === focus);
    if (!r) return notFound();
    return `<div class="page"><a class="crumb" href="#/features/${f.slug}/reqs">${icon('back')}${rich(f.title)}</a>
      <div class="head"><div><h1>${rich(r.text)}</h1><p class="meta"><span class="id">${r.id}</span>${status(delivery(r))}${untried(delivery(r), r)}${r.src.agent ? chip('Agent assumption', 'warn') : ''}</p></div></div>
      <section class="panel req-focus">${reqItem(r, '', true)}</section></div>`;
  }
  const plan = D.plans.find(p => p.key === f.key), qs = (f.questions||[]).map(q => ({q, f}));
  const logs = D.log.filter(l => l.feature === slug), decs = D.decisions.filter(d => d.feature === slug), sts = (D.studies || []).filter(st => st.feature === slug);
  const events = (D.historyEvents || []).filter(e => e.kind !== 'spec-agreed' && String(e.ref || '').startsWith(f.key + ' ')), notes = notesOf(f);
  // At most four tabs (owner review): what it should do, with what the client said and the questions in place; the
  // plan; its history (work, decisions, versions, your approvals) in one dated list; research, when there is any. A tab
  // with nothing in it is left out, and an old tab's address lands on the one that holds it now.
  const tabs = [['reqs', 'Requirements', true], ['plan', 'Plan', plan], ['history', 'History', logs.length || decs.length || f.versions.length || events.length], ['research', 'Research', sts.length]].filter(t => t[2]);
  if (vnum) tab = 'history';
  tab = FEATURE_TAB[tab] || tab;
  tab = tabs.some(([k]) => k === tab) ? tab : 'reqs';
  let body = '';
  if (tab === 'reqs') body = featureReqs(f, qs, notes, sub);
  if (tab === 'plan') body = planBody(plan, false, f);
  if (tab === 'history') body = vnum ? versionView(f, vnum) : featureHistory(f, logs, decs, events);
  if (tab === 'research') body = `<section class="panel"><ul class="list">${sts.map(st => studyRow(st)).join('')}</ul></section>`;
  // One meta line: where it stands, what was agreed and the plan.
  const agreed = f.versions.length ? `Version ${f.versions[0].v} agreed with ${esc(f.versions[0].by)} on ${f.versions[0].date}` : f.learned && !f.draftChanges ? `Built before LAE${f.learnedSince ? ` (${fmtShort(f.learnedSince)})` : ''} · described by your agent` : 'Not agreed yet';
  const planned = !plan || tab === 'plan' ? '' : plan.status === 'approved' ? 'plan approved' : plan.status === 'drafting' ? (plan.changedSince ? `Plan approved ${esc(plan.approved)}, being changed` : 'Plan being written') : 'Plan waiting for you';
  return `<div class="page">
  <a class="crumb" href="#/features">${icon('back')}Features</a>
  <div class="head"><div><h1>${rich(f.title)}</h1>${sameWords(f.summary, f.title) ? '' : `<p class="lede">${rich(f.summary)}</p>`}
    <div class="meta" style="margin-top:12px">${fchip(f)}<span>${agreed}${planned ? ` · ${planned}` : ''}${f.draftChanges ? ` · <a href="#/features/${f.slug}/reqs">draft waiting for agreement</a>` : ''}</span></div></div>
    <div class="actions">${featureMenuButton(f)}</div></div>
  ${UI.fmenu === f.slug ? featureMenu(f) : ''}
  ${tabs.length > 1 ? tabBar(esc(bare(f.title)), tabs.map(([k, l]) => [k, `#/features/${slug}/${k}`, l]), tab) : ''}
  ${body}</div>`;
}
// An idea saved in the app is its own title and summary: said once.
const sameWords = (a, b) => String(a || '').replace(/\W+/g, ' ').trim().toLowerCase() === String(b || '').replace(/\W+/g, ' ').trim().toLowerCase();
// The feature menu (web-app.md, Feature menu): pause or drop a feature, delete an idea, or bring a paused or dropped
// one back, each with a short reason. The feature keeps its history; your agent is told.
const featureChoices = f => ['paused', 'dropped'].includes(f.status) ? [['bring-back', 'Bring it back']]
  : f.status === 'idea' ? [['drop', 'Delete this idea']] : [['pause', 'Pause it'], ['drop', 'Drop it']];
const featureMenuButton = f => `<button class="btn" type="button" data-fmenu="${f.slug}" aria-expanded="${UI.fmenu === f.slug}" aria-controls="fm-${f.slug}">${f.status === 'idea' ? 'Delete idea' : ['paused', 'dropped'].includes(f.status) ? 'Bring back' : 'Set aside'}</button>`;
function featureMenu(f){
  const opts = featureChoices(f), one = opts.length === 1;
  return `<section class="panel fmenu" id="fm-${f.slug}" aria-label="${esc(opts.map(o => o[1]).join(' or '))}"><form data-fstage="${f.key}">
    ${one ? `<input type="hidden" name="to" value="${opts[0][0]}">` : `<fieldset class="opts" style="border:0;padding:0;margin:0"><legend class="sr">What to do</legend>${opts.map(([v, l], i) => `<label class="opt"><input type="radio" name="to" value="${v}"${i ? '' : ' checked'}><span><b>${l}</b></span></label>`).join('')}</fieldset>`}
    <label class="lbl" for="fm-why-${f.slug}" style="margin-top:${one ? 0 : 12}px">${one && opts[0][0] === 'bring-back' ? 'Why now? (optional)' : 'Why? A few words for the history'}</label>
    <input type="text" id="fm-why-${f.slug}" autocomplete="off">
    <div class="actions" style="margin-top:12px"><button class="btn${opts.some(o => o[0] === 'bring-back') ? ' primary' : ''}" type="submit">${one ? opts[0][1] : 'Save'}</button><button class="btn quiet" type="button" data-fmenu="${f.slug}">Cancel</button></div>
  </form></section>`;
}
// Requirements: the questions waiting for an answer first, then where it stands (its bar and line) and what it should
// do; a draft to agree, what the client said (or you asked) behind it, the answered questions and why it's wanted.
function featureReqs(f, qs, notes, sub){
  const open = qs.filter(x => x.q.status === 'open'), answered = qs.filter(x => x.q.status !== 'open');
  const stand = Object.values(counts(f)).filter(Boolean).length > 1 ? `<div style="margin:0 0 18px">${seg(f)}<p class="small soft" style="margin-top:6px">${standLine(f)}</p></div>` : '';
  const said = notes.length ? `<section class="panel" style="margin-top:22px" aria-labelledby="h-said-${f.slug}">${cardHead(notesHeading(notes.map(n => n.x)), '', `h-said-${f.slug}`)}<ul class="list">${notes.map(({x, quotes}) => `<li><p class="meta">${icon('note', 'i')}<span><a href="#/notes/${x.id}">${rich(x.title)}</a> · ${noteMeta(x)}</span></p><ul class="list flat">${quotes.map(quoteRow).join('')}</ul></li>`).join('')}</ul></section>` : '';
  const why = f.why || f.usage.length ? `<div class="feature-purpose">${disclosure('Why and how people will use it', `${f.why ? `<p>${rich(f.why)}</p>` : ''}${f.usage.length ? `<ul>${f.usage.map(u => `<li>${rich(u)}</li>`).join('')}</ul>` : ''}`)}</div>` : '';
  return `${open.length ? `<div class="stack" style="margin-bottom:22px">${open.map(x => qCard(x, false, false, false, true)).join('')}</div>` : ''}
    ${stand}${f.draftChanges ? `<section class="panel" style="margin-bottom:18px">${agreeRow(f)}</section>` : ''}
    ${f.reqs.length ? reqList(f, sub) : emptyCard(['paused', 'dropped'].includes(f.status) ? `${f.status === 'paused' ? 'Paused' : 'Dropped'}: nothing is being drafted for it.` : 'Waiting for agent: requirements and questions will appear here.')}
    ${said}${answered.length ? `<div class="stack" style="margin-top:22px">${answered.map(x => qCard(x, false, false, false, true)).join('')}</div>` : ''}${why}`;
}
// A feature's history: its work, decisions, agreed versions and your approvals, newest first, as on the History page.
function featureHistory(f, logs, decs, events){
  const items = [...logs.map(l => ({at: l.date, html: entry(l, false, true, true)})), ...decs.map(d => ({at: d.at, html: decisionEntry(d, true)})),
    ...f.versions.map(v => ({at: v.iso, html: versionEntry(f, v)})), ...events.map(e => ({at: e.at, html: eventEntry(e, true)}))].sort((a, b) => String(b.at).localeCompare(String(a.at)));
  return `${f.draftChanges ? `<section class="panel" style="margin-bottom:18px">${agreeRow(f)}</section>` : ''}<section class="panel">${items.slice(0, 40).map(x => x.html).join('')}</section>${items.length > 40 ? `<div class="morerow"><button class="btn small" type="button" data-act-feature="${f.slug}" aria-label="See all ${items.length} in History">See all</button></div>` : ''}`;
}
// An agreed version, as a dated row: who agreed it, what changed, and its actions.
function versionEntry(f, v){
  return `<article class="entry" id="ver-${f.slug}-${v.v}"><time datetime="${v.iso || ''}">${v.iso ? fmtAt(v.iso, true) : esc(v.date)}</time><div>
    <p class="t"><a href="#/features/${f.slug}/versions/${v.v}">Version ${v.v} agreed</a></p>
    <div class="proof"><span class="kind">Agreed by ${esc(v.by)}${v === f.versions[0] ? ' · the current version' : ''}</span></div>
    ${v.note ? `<p class="why">${rich(v.note)}</p>` : ''}
    <div class="actions" style="margin-top:6px">${D.project.client ? iconButton('download', `Export for ${esc(D.project.client)}`, `data-export-version="${f.slug}:${v.v}"`) : ''}${f.justAgreed === v.v ? `<button class="btn small" type="button" data-withdraw-agree="${f.slug}" data-v="${v.v}">Withdraw</button>` : ''}</div>
  </div></article>`;
}
// What a group of notes is, in the notes' own words: "Your requests", "From the client", or "Notes" when they differ.
function notesHeading(xs){
  const labels = [...new Set(xs.map(x => x.label || 'From the client'))];
  return labels.length > 1 ? 'Notes' : labels[0] === 'Your request' ? 'Your requests' : labels[0] === 'Note' ? 'Notes' : labels[0];
}
function agreeRow(f){
  if (!f.draftChanges && !f.learned) return '';
  const n = f.nextVersion;
  if (!f.draftChanges) return `<div class="verrow"><span class="soft">Built before LAE${f.learnedSince ? ` (${fmtShort(f.learnedSince)})` : ''}. Nothing has been agreed or changed since.</span></div>`;
  const what = `<strong>Draft version ${n}</strong> <span class="soft">· not agreed yet · ${rich(f.draftChanges)}</span>`;
  return `<div class="verrow"><span>${what}</span>
    <form class="actions" data-agree="${f.slug}"><label class="sr" for="agree-${f.slug}">Who agreed, and how</label><select id="agree-${f.slug}" name="how"><option value="">Who agreed, and how?</option>${D.project.client ? `<option value="client · email">${esc(D.project.client)}, by email</option><option value="client · call">${esc(D.project.client)}, on a call</option><option value="client · in-person">${esc(D.project.client)}, in person</option>` : ''}<option value="you">I agreed it myself</option></select><button class="btn primary" type="submit" aria-label="Agree version ${n}">Agree</button></form></div>`;
}
function versionsBody(f){
  const row = v => `<div class="verrow"><span><strong>Version ${v.v}</strong> <span class="soft">· agreed ${esc(v.date)} by ${esc(v.by)} · ${rich(v.note)}</span></span><span class="actions">${v === f.versions[0] ? '<span class="small muted">Current</span>' : ''}<a class="btn small" href="#/features/${f.slug}/versions/${v.v}">View</a>${iconButton('download', `Export for ${esc(D.project.client)}`, `data-export-version="${f.slug}:${v.v}"`)}${f.justAgreed === v.v ? `<button class="btn small" type="button" data-withdraw-agree="${f.slug}" data-v="${v.v}">Withdraw</button>` : ''}</span></div>
    ${v.changes && v.changes.length ? `<div style="padding:14px 20px" class="diff"><h3 style="font-size:13px;color:var(--ink3);margin-bottom:8px">Changes from version ${v.v - 1}</h3>${v.changes.map(c => `<p style="margin-top:8px"><span class="id">${c.id}</span> <del>${rich(c.from)}</del> <ins>${rich(c.to)}</ins></p>${c.src || c.srcText ? `<p class="small soft" style="margin-top:4px">From ${c.src ? `<a href="#/notes/${c.src}">${rich(D.sources.find(s => s.id === c.src).title)}</a>` : rich(c.srcText)}</p>` : ''}`).join('')}</div>` : ''}`;
  const older = f.versions.slice(3), key = 'ver:' + f.slug;
  const rows = f.versions.slice(0, 3).map(row).join('') + (older.length ? `<details class="group" data-keep="${key}" ${UI.openGroups[key] ? 'open' : ''}><summary class="panel-h"><span>Older versions ${countBadge(older.length, 'version')}</span>${icon('chev','i chev')}</summary>${older.map(row).join('')}</details>` : '');
  return `<section class="panel">${agreeRow(f)}${rows || (agreeRow(f) ? '' : emptyLine(`Nothing agreed yet.`))}</section>`;
}
function versionView(f, n){
  const v = f.versions.find(x => x.v === +n); if (!v) return `${emptyCard(`There is no version ${esc(n)}.`)}`;
  const later = f.versions.filter(x => x.v > v.v);
  const textAt = r => later.reduce((t, x) => { const c = (x.changes||[]).find(c => c.id === r.id); return c ? c.from : t; }, r.text);
  return `<section class="panel"><div class="verrow"><span><strong>Version ${v.v}</strong> <span class="soft">· agreed ${esc(v.date)} by ${esc(v.by)} · ${v === f.versions[0] ? 'the current version' : 'an older version, as it was agreed'}</span></span><span class="actions">${action('See all', { aria: 'See all versions', href: `#/features/${f.slug}/history` })}${iconButton('download', `Export for ${esc(D.project.client)}`, `data-export-version="${f.slug}:${v.v}"`)}</span></div>
    <ul class="list">${f.reqs.filter(r => r.agreement !== 'draft').map(r => `<li><span class="id">${r.id}</span> ${rich(textAt(r))}</li>`).join('')}</ul></section>`;
}
function liveText(r){ const ls = D.log.filter(l => l.checkpoint && l.delivers.includes(r.id)).sort(byDate); if (!ls.length) return 'Not built yet'; return ls[0].date <= D.live.since ? `Live since version ${esc(D.live.version)}` : '<span class="t-warn">Not live yet</span> · in the next release'; }
/* Your "it works" that your agent recorded from a chat and you haven't checked yet: it doesn't count until you do
   (a client's counts at once, model.md §16), but it is what Take back takes back, so the proof always shows it. */
const pendingSaid = r => { const c = r.confirmed; return c && !c.problem && !c.seen && c.by === 'you' ? `You said it works, in a chat, ${fmtShort(c.date)}: your agent wrote this down${c.quote ? ` (“${rich(c.quote)}”)` : ''}. It counts as confirmed once you check it in Needs you.` : ''; };
// Whether the proof shows the standing confirmation, which is what Take back takes back.
const showsConfirmation = (r, k) => !!r.confirmed && !r.confirmed.problem && (['confirmed','stillpassing'].includes(k) || (k === 'stale' && r.basis === 'person') || !!pendingSaid(r));
function proofText(r, k){
  const said = pendingSaid(r), words = proofWords(r, k);
  return said && !['confirmed','stillpassing','reported'].includes(k) && !(k === 'stale' && r.basis === 'person') ? `${words}<p class="small soft" style="margin-top:6px">${said}</p>` : words;
}
function proofWords(r, k){
  // The status and its proof come from the server's engine (model.md §6.2); this only words them.
  const c = r.confirmed, L = lastCheckLog(r.id), P = r.proof, who = x => esc(x);
  const evBox = e => e ? `${disclosure('Evidence', `<pre><span class="cmd">${esc(e.command)}</span>\n${e.out ? esc(e.out) : '(output not on this computer)'}\nexit ${e.exit} · receipt ${esc(e.id)}${L && L.checkpoint ? ` · checkpoint ${esc(L.checkpoint)}` : ''}</pre>`)}` : '';
  const changes = () => (r.later || []).map(x => `${rich(x.subject)} (${fmtShort(x.date)})`).join(', ');
  const where = e => !e || !e.on ? '' : e.on === 'live' ? ' · on the live version' : e.on.startsWith('local:') ? ` · on ${esc(e.on.slice(6))}’s computer` : ` · on ${esc(e.on)}`;
  const rec = c && c.recorded && !c.problem ? `<br><span class="small soft">Recorded by your agent from a conversation: “${rich(c.quote)}”${c.seen ? '' : ' · check it’s what you said, in Needs you'}</span>` : '';
  const steps = e => e && e.steps && e.steps.length ? `<br><span class="small soft">The tests cover check step${e.steps.length > 1 ? 's' : ''} ${e.steps.join(', ')}${r.check.length > e.steps.length ? `; step ${r.check.map((_, i) => i + 1).filter(i => !e.steps.includes(i)).join(', ')} wasn’t checked automatically` : ''}.</span>` : '';
  const fixed = fixedAfterProblem(r) ? ` You reported a problem on ${fmtShort(c.date)}; it was fixed.` : '';
  if (k === 'confirmed') return `Confirmed by ${who(c.by)} · ${when(c.date)}${onText(c.on)}.${rec}`;
  if (k === 'failing') return `The automated check failed · ${when(P.date)}: ${rich(P.plain)}. Waiting for agent to fix it.${evBox(P)}`;
  if (k === 'stillpassing') return `Confirmed by ${who(c.by)} · ${when(c.date)}${onText(c.on)}. Later changed by ${changes()}; re-checked ${when(P.date)}: ${rich(P.plain)}.${rec}${evBox(P)}`;
  if (k === 'evidence') {
    if (P && P.recheck && L) return `Checked on ${fmtShort(L.date)}; re-checked after later changes ${when(P.date)}: ${rich(P.plain)}.${steps(P)}${evBox(P)}`;
    return `${rich(P.plain)} · ${when(P.date)}${where(P)}${P.out ? '' : ' · output not on this computer'}.${steps(P)}${fixed}${evBox(P)}`; }
  if (k === 'reported' && pendingSaid(r)) return pendingSaid(r);
  if (k === 'reported') return `Reported by the agent on ${fmtShort(L ? L.date : r.checkedAt)}${L && L.how ? `: “${rich(L.how)}”` : ''}. No test output was captured.${fixed}`;
  if (k === 'stale') { const base = r.basis === 'person' ? `Confirmed by ${who(c.by)} on ${fmtShort(c.date)}` : P ? `${rich(P.plain)} on ${fmtShort(P.date)}` : `Reported working by the agent${L ? ` on ${fmtShort(L.date)}` : ''}`;
    return `${base}. Later changes touched the files behind it: ${changes()}. It hasn’t been checked since. Ask your agent to re-check it.`; }
  if (k === 'unsaved') { const U = unsavedCheck(r.id); return `Checked${U ? ` on ${fmtShort(U.date)}` : ''}, but not saved as a checkpoint yet. Your agent asks you in the chat before saving.`; }
  if (k === 'recheck') return `The requirement changed${r.changed ? ` on ${fmtShort(r.changed)}` : ''}, after its last check${L ? ` on ${fmtShort(L.date)}` : ''}. Waiting for agent to check it again.`;
  if (k === 'built') return `None yet: nobody has run its checks. ${rich(r.blockedBy || '')}`;
  if (k === 'problem') return `${c.by === 'you' ? 'You' : who(c.by)} reported on ${fmtShort(c.date)}: “${rich(c.problem)}”${c.image ? `<br><a class="small" href="/api/attachment/${encodeURIComponent(c.image)}" target="_blank" rel="noopener">Screenshot</a>` : ''}<br><span class="small soft">Waiting for agent to fix it.</span>`;
  if (k === 'undone') return 'The change that built this was undone. Its records are kept in History.';
  return 'Nothing to check yet.';
}
// `same`: the feature's own status; a row shows its status only where it differs (the header already says it).
function reqItem(r, same, standalone = false){
  const open = standalone || UI.openReqs.has(r.id);
  const k = delivery(r), trail = [];
  D.plans.forEach(p => p.steps.forEach(s => { if (s.covers.includes(r.id)) trail.push(`<a class="btn small" href="#/plans/${p.key}">Plan step: ${rich(s.title)}</a>`); }));
  D.log.filter(l => l.delivers.includes(r.id)).forEach(l => trail.push(`<a class="btn small" href="#/activity/${l.id}">Work: ${l.origin || (r.agreement === 'learned' && !l.checked.length) ? 'built before LAE' : `${l.checked.includes(r.id) ? 'checked' : 'built'} ${fmtShort(l.date)}`}</a>`));
  // The parts that implement it, most specific first; without them, the areas its feature belongs to.
  (r.inParts?.length ? r.inParts.filter(id => D.comps[id]).slice(0, 3) : Object.entries(D.comps).filter(([id,c]) => !c.parent && c.features.includes(r.feature.slug)).slice(0,2).map(([id]) => id))
    .forEach(id => trail.push(`<a class="btn small" href="${partHref(id)}">Part: ${rich(D.comps[id].title)}</a>`));
  // A feature nothing was agreed for yet says so once, in its header; a row says it only beside agreed ones.
  const sub = [proposal(r) && r.feature.versions.length ? agreeChip(r) : '', r.changed ? `<span>Changed ${fmtShort(r.changed)}, agreed again</span>` : '', r.src.agent ? chip('Agent assumption', 'warn') : ''].join('');
  return `<div class="req ${open ? 'open' : ''}" id="req-${r.id}">
    ${standalone ? '' : `<button type="button" aria-expanded="${open}" aria-controls="rb-${r.id}" data-toggle-req="${r.id}">
      <span class="id-col"><span class="id">${r.id}</span></span>
      <span class="txt-col"><span class="rt">${rich(r.text)}</span>${sub ? `<span class="sub">${sub}</span>` : ''}</span>
      <span class="st-col">${same && ST[k].label === same ? '' : `${status(k)}${untried(k, r)}`}</span>${icon('chev','i chev')}
    </button>`}
    <div class="body" id="rb-${r.id}">
      <dl class="kv">
        ${r.agreement === 'learned' ? '' : `<dt>Agreed?</dt><dd>${r.agreement === 'agreed' ? `Yes, in version ${r.feature.versions[0]?.v ?? 1}` : agreeChip(r)}${r.changed ? ` · changed ${fmtShort(r.changed)} (<a href="#/features/${r.feature.slug}/versions">see versions</a>)` : ''}</dd>`}
        <dt>How to check</dt><dd><ol>${r.check.map(s => `<li>${rich(s)}</li>`).join('')}</ol>
      ${['evidence','reported','built','recheck','stale','unsaved'].includes(k) ? `<div class="actions" style="margin-top:12px"><button class="btn primary small" type="button" data-works="${r.id}" aria-expanded="false">It works</button><button class="btn small" type="button" data-wrong="${r.id}">Something’s wrong</button></div>
      <form data-works-form="${r.id}" hidden novalidate class="actions" style="margin-top:12px;gap:10px 12px">${D.project.client ? `<label class="lbl" for="ww-${r.id}" style="margin:0">Who tried it?</label><select id="ww-${r.id}" name="who"><option value="you">I did</option><option value="client · email">${esc(D.project.client)}, by email</option><option value="client · call">${esc(D.project.client)}, on a call</option><option value="client · message">${esc(D.project.client)}, by message</option><option value="client · in-person">${esc(D.project.client)}, in person</option></select>` : '<input type="hidden" name="who" value="you">'}
        <span class="lbl" id="wo-${r.id}" style="margin:0">Where?</span>${segc('on', D.live ? 'live' : 'local', [['live', 'On the live version'], ['local', 'On my computer']], 'wo-' + r.id)}<button class="btn primary" type="submit">Save</button></form>
      <form data-problem="${r.id}" hidden novalidate style="margin-top:12px;max-width:640px"><label class="lbl" for="p-${r.id}">What happened?</label>${shotBox('p:' + r.id, 'p-' + r.id, 'e.g. I pressed Cancel but the booking is still there')}${hasLive() ? `<div class="problem-field"><span class="lbl" id="pw-${r.id}">Where?</span>${segc('where', 'unsure', [['unsure', 'Not sure'], ['live', 'Live version'], ['local', 'My computer']], 'pw-' + r.id)}</div>` : ''}<div class="actions" style="margin-top:12px"><button class="btn primary" type="submit">Report problem</button></div></form>` : ''}</dd>
        <dt>Came from</dt><dd>${r.src.quote ? `<p class="quote">“${rich(r.src.quote)}”</p><p class="small soft" style="margin-top:4px">${sourceText(r.src)}</p>` : sourceText(r.src)}</dd>
        <dt>Proof</dt><dd>${proofText(r, k)}${showsConfirmation(r, k) ? `<div class="actions" style="margin-top:8px"><button class="btn small quiet" type="button" data-takeback="${r.id}">Take back</button></div>` : ''}</dd>
        ${D.live ? `<dt>Live</dt><dd>${liveText(r)}</dd>` : ''}
        ${trail.length ? `<dt>Linked</dt><dd><div class="trail">${trail.join('')}</div></dd>` : ''}
      </dl>
    </div></div>`;
}
/* Whether the project is live somewhere (a release, a place, or the guide's Going live): then a problem report asks
   where it was seen, because one on the live version is an incident for the agent (S14). */
function hasLive(){ return !!(D.live || (D.settings.places || []).length || D.guide?.live); }
