// The project guide, How your agent works, problems and reports.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

const ORIGIN = {'Read in the code':'muted','Said in a past session':'info','From git history':'muted','Agent assumption':'warn'};
// A branch's changes: the first 8, the rest folded under one line that opens in place (web-app.md §12); the server
// sends at most 50, so past that the count says the rest.
function branchList(side, xs, n){
  const li = x => `<li>${rich(x)}</li>`, ul = items => `<ul style="margin:4px 0 0;padding-left:18px">${items}</ul>`;
  const rest = xs.slice(8), key = 'guide:branch-' + side, unlisted = n - xs.length;
  return ul(xs.slice(0, 8).map(li).join('')) + (rest.length ? `<details class="more" data-keep="${key}" ${UI.openGroups[key] ? 'open' : ''}><summary>The other ${plural(n - 8, 'change')}</summary>${ul(rest.map(li).join('') + (unlisted ? `<li class="soft">and ${unlisted} more</li>` : ''))}</details>` : '');
}

function vGuide(sub){
  if (sub === 'learned') return vLearned();
  const A = D.adoption, G = D.guide;
  // In the map's lane order, top to bottom, then what sits behind the scenes.
  const ORDER = ['entry', 'logic', 'data', 'service', 'setup', 'support'], at = c => (i => i < 0 ? ORDER.length : i)(ORDER.indexOf(c.layer));
  const topParts = Object.entries(D.comps).filter(([,c]) => !c.parent).sort(([, a], [, b]) => at(a) - at(b));
  // Work from the project's history happened before LAE joined, though adoption wrote it up after; LAE's own work after.
  const tl = [...D.log].filter(l => l.status === 'done').sort(byDate), timeline = tl.filter(l => l.origin);
  tl.filter(l => !l.origin).forEach(l => { if (A && l.date >= (A.joinedIso || '') && !timeline.some(x => x.lae)) timeline.push({lae:true}); timeline.push(l); });
  if (A && !timeline.some(x => x.lae)) timeline.push({lae:true});
  const milestones = timeline.length > 15 ? timeline.filter(x => x.lae || x.release || x.origin) : timeline, earlier = milestones.slice(0, Math.max(0, milestones.length - 10)), recent = milestones.slice(-10);
  // The server says "not recorded on this computer" when it has no count of what adoption read; that isn't worth a line.
  const read = A && A.read !== 'not recorded on this computer' ? A.read : '', left = A ? A.steps.filter(s => !s[1]).map(s => s[0].toLowerCase()) : [];
  const tlItem = x => x.lae ? `<li><span><strong>LAE joined the project</strong><br><span class="small soft">${A.joined}${read ? ` · LAE read ${esc(read)}` : ''}</span></span></li>` : `<li><span><a class="tl" href="#/activity/${x.id}">${rich(x.title)}</a><br><span class="small soft">${fmtShort(x.date)}</span></span>${x.release ? '<span class="kind">Live</span>' : ''}</li>`;
  const openL = A ? A.learned.filter(l => l.state === 'open') : [];
  // Preferences and house rules the playbook lists under Always or Never aren't listed again under Things to know.
  const inPlaybook = new Set(D.playbook && D.playbook.exists ? [...D.playbook.always, ...D.playbook.never].map(([t]) => t) : []);
  const adoptedP = D.prefs.filter(p => p.status === 'adopted' && !inPlaybook.has(p.text));
  const done = A ? A.steps.filter(s => s[1]).length : 0;
  const confirmed = A ? A.learned.filter(l => ['right', 'adopted'].includes(l.state)).length : 0;
  const learned = A ? `<section class="panel" id="learned" aria-labelledby="g-learned">${cardHead('What LAE learned', `<span class="small muted">${A.joined}</span>`, 'g-learned')}
    <div class="gbody"><p>${openL.length ? `${openL.length} to check · ${confirmed} confirmed` : A.learned.length ? `All ${plural(A.learned.length, 'thing')} checked` : 'Nothing to check'}</p>
      ${left.length ? `<p class="small soft" style="margin-top:2px">Still learning: ${done} of ${A.steps.length} steps done</p>` : ''}
      ${A.learned.length ? `<div class="actions" style="margin-top:10px">${openL.length ? `<a class="btn primary small" href="#/guide/learned">Check them</a>` : action('See all', { aria: 'See all that LAE learned', href: '#/guide/learned' })}</div>` : ''}
      ${read || left.length ? disclosure('How LAE learned this project', `<p class="small soft">${[read && 'When it joined, it read the project’s files and its history of saved changes.', left.length && `Still to do: ${left.join(', ')}.`].filter(Boolean).join(' ')}</p>`) : ''}</div></section>` : '';
  // The guide reads as a document of cards; the status cards sit beside its start and the document takes the full
  // width once they end, so neither column runs on beside an empty one.
  const card = (id, title, body, extra = '') => `<section class="panel gsec"${id ? ` id="${id}"` : ''} aria-label="${title}">${cardHead(title, extra)}<div class="gbody">${body}</div></section>`;
  const noCost = G.accounts.every(a => !a[3]);
  // "No backup" said by LAE and again by the agent's own health note is one finding.
  const health = G.health.filter(([, text], i, all) => !(/^No backup off this computer/.test(text) && all.some(([, t], j) => j !== i && /backup/i.test(t))));
  const all = [
    G.needs && card('g-needs', 'What it needs to run', guideBlock(asGuide(envCode(G.needs)))),
    card('g-run', 'How to run it', G.run ? guideBlock(asGuide(G.run)) : '<p class="soft">Your agent fills this in once there’s something to run.</p>'),
    G.live && card('g-live', 'Going live', guideBlock(asGuide(G.live))),
    G.breaks && card('g-breaks', 'If something breaks', guideBlock(asGuide(G.breaks))),
    G.accounts.length && card('g-accounts', noCost ? 'Accounts' : 'Accounts and costs', `<ul class="list flat">${G.accounts.map(([svc, what, whose, cost, renew]) => `<li><p><strong>${rich(svc)}</strong></p>${what || whose || cost || renew ? `<p class="small soft" style="margin-top:2px">${[what && rich(what), whose && rich(whose), cost && rich(cost), renew && `<span class="${Date.parse(renew) - NOW < 30 * 864e5 ? 't-warn' : ''}">renews ${fmtShort(renew)}</span>`].filter(Boolean).join(' · ')}</p>` : ''}</li>`).join('')}</ul>${G.accountsNote ? `<p class="small soft">${rich(G.accountsNote)}</p>` : ''}`),
    topParts.length && card('', 'How it fits together', fitsLine(topParts)),
    D.features.length && card('', 'Features', featuresLine()),
    G.branch && card('', `This branch compared with ${esc(G.branch.base.split('/').pop())}`, `<p class="small soft">You’re working on <span class="mono">${esc(G.branch.name)}</span>.</p>
      ${G.branch.hereN ? `<p style="margin-top:8px">${plural(G.branch.hereN, 'change')} here that ${esc(G.branch.base.split('/').pop())} doesn’t have yet:</p>${branchList('here', G.branch.here, G.branch.hereN)}` : ''}
      ${G.branch.thereN ? `<p style="margin-top:8px">${plural(G.branch.thereN, 'change')} on ${esc(G.branch.base.split('/').pop())} that aren’t here yet:</p>${branchList('there', G.branch.there, G.branch.thereN)}` : ''}`),
    milestones.length && card('', 'How it got here', `${earlier.length ? `<details class="more" data-keep="guide:tl" ${UI.openGroups['guide:tl'] ? 'open' : ''}><summary>Earlier milestones ${countBadge(earlier.length, 'milestone')}</summary><ol class="steps" style="margin-top:8px">${earlier.map(tlItem).join('')}</ol></details>` : ''}<ol class="steps">${recent.map(tlItem).join('')}</ol>`),
    D.playbook && (D.playbook.exists || D.playbook.proposals.length) && card('g-play', 'How your agent works here', `${D.playbook.exists ? '' : '<p class="small soft">No playbook yet.</p>'}<div class="pbgroup">${[['Where things go', D.playbook.where],['Always', D.playbook.always],['Never', D.playbook.never],['Checks before saving', D.playbook.checks]].filter(([, xs]) => xs.length).map(([h, xs]) => `<h4>${h}</h4><ul>${xs.map(([t, w, note]) => `<li>${rich(t)} <span class="small muted">· ${h === 'Where things go' ? w.split(', ').map(x => codeHtml(esc(x))).join(' ') + (note ? ` · ${rich(note)}` : '') : esc(w)}</span></li>`).join('')}</ul>`).join('')}</div>${D.playbook.proposals.some(p => p.state === 'open') ? `<p style="margin-top:8px">${action('Review', { aria: `Review ${plural(D.playbook.proposals.filter(p => p.state === 'open').length, 'suggested change')}`, href: '#/guide/playbook' })}</p>` : ''}`),
    (D.decisions.length || D.prefs.length) && card('', 'Things to know', `<ul style="margin:0;padding-left:18px">${D.decisions.filter(d => d.status === 'accepted').slice(0,3).map(d => `<li><a class="tl" href="#/decisions/${d.id}">${rich(d.title)}</a></li>`).join('')}${adoptedP.slice(0, 6).map(p => `<li>${rich(p.plain || p.text)} <span class="small muted">(${p.rule ? 'house rule' : 'preference'})</span></li>`).join('')}</ul>${adoptedP.length > 6 ? `<p style="margin-top:6px">${action('See all', { aria: `See all ${adoptedP.length} preferences and house rules`, href: '#/decisions/preferences' })}</p>` : ''}`),
    G.words.length && card('', 'Words we use', `<dl class="kv words">${G.words.slice(0, 8).map(([w, m]) => `<dt>${esc(w)}</dt><dd>${rich(m)}</dd>`).join('')}</dl>${G.words.length > 8 ? `<details class="more" data-keep="guide:words" ${UI.openGroups['guide:words'] ? 'open' : ''}><summary>All words ${countBadge(G.words.length, 'word')}</summary><dl class="kv words" style="margin-top:8px">${G.words.slice(8).map(([w, m]) => `<dt>${esc(w)}</dt><dd>${rich(m)}</dd>`).join('')}</dl></details>` : ''}`)];
  const healthCard = `<section class="panel" id="g-health" aria-labelledby="g-health-h">${cardHead('Risks and safeguards', '', 'g-health-h')}${health.length ? `<ul class="list risks">${health.map(([tone, text, next, detail]) => { const mark = `<span class="t-${tone === 'ok' ? 'ok' : 'warn'}">${icon(tone === 'ok' ? 'check' : 'alert')}</span>`;
        return `<li>${detail ? `<details class="risk"${keepDisclosure(JSON.stringify(['guide-risk', next, text]))}><summary><span class="proofline">${mark}<span>${rich(text)}</span></span></summary><p class="small soft risk-d">${fileRefs(detail)}</p></details>` : `<p class="proofline" style="margin:0">${mark}<span>${rich(text)}</span></p>`}${next ? `<div class="risk-n">${healthNext(next).replace(/^<br>/, '')}</div>` : ''}</li>`; }).join('')}</ul>` : emptyLine(`Nothing to report yet.`)}</section>`;
  // One reading column, in the order the owner needs it: running it and getting it back first, then what could go
  // wrong and what it costs, then how it's made and how it got here. A section list beside it stays in view; on a
  // phone it is a row of pills above one section at a time.
  const [needsC, runC, liveC, breaksC, accountsC, fitsC, featuresC, branchC, historyC, playC, knowC, wordsC] = all;
  const secs = [['g-run', 'How to run it', runC], ['g-breaks', 'If something breaks', breaksC], ['g-live', 'Going live', liveC], ['g-needs', 'What it needs', needsC],
    ['g-health', 'Risks', healthCard], ['g-accounts', noCost ? 'Accounts' : 'Accounts and costs', accountsC], ['g-learned', 'What LAE learned', learned], ['g-covered', 'What LAE covered', coveragePanel()],
    ['g-quality', 'Code health', qualityPanel()], ['g-fits', 'How it fits together', fitsC], ['g-features', 'Features', featuresC], ['g-branch', 'This branch', branchC],
    ['g-history', 'How it got here', historyC], ['g-play', 'How your agent works', playC], ['g-know', 'Things to know', knowC], ['g-words', 'Words we use', wordsC]].filter(([, , html]) => html);
  // A link to one section (#/guide/g-health) opens it.
  if (secs.some(([id]) => id === sub)) UI.guideSec = sub;
  const one = matchMedia('(max-width: 760px)').matches, cur = secs.some(([id]) => id === UI.guideSec) ? UI.guideSec : secs[0]?.[0];
  // What waits for the owner in a section shows beside its name in the list (things LAE learned to check, suggested changes).
  const waiting = { 'g-learned': D.adoption ? D.adoption.learned.filter(l => l.state === 'open').length : 0, 'g-play': D.playbook ? D.playbook.proposals.filter(p => p.state === 'open').length : 0 };
  const item = (id, label) => `${label}${waiting[id] ? countBadge(waiting[id], ['to check', 'to check']) : ''}`;
  // On a phone the list is one Sections button naming the section shown; it opens the whole list.
  const curLabel = (secs.find(([id]) => id === cur) || [])[1] || '';
  const phoneNav = `<div class="gsel">${popover('gsecpop', `${icon('list')}<span class="gsel-k">Sections</span><span class="gsel-cur">${curLabel}</span>${icon('down', 'i gsel-chev')}`, `<ul class="gseclist">${secs.map(([id, label]) => `<li><button type="button" data-guide-sec="${id}"${id === cur ? ' aria-current="true"' : ''}>${item(id, label)}</button></li>`).join('')}</ul>`, { cls: 'btn gsel-btn', label: `Sections: ${curLabel}` })}</div>`;
  return `<div class="page guide"><div class="head"><div><h1>Project guide</h1>${D.project.summary ? `<p class="lede">${rich(D.project.summary)}${D.project.clientFull ? ` Built for ${esc(D.project.clientFull)}${D.project.org ? `, ${esc(D.project.org)}` : ''}.` : ''}</p>` : ''}${liveLine()}</div>${iconButton('download', 'Export guide', 'data-export-guide="1"')}</div>
  <div class="gwrap">
    ${one ? phoneNav : `<nav class="gnav" aria-label="Sections of the guide">${secs.map(([id, label]) => `<button type="button" data-jump="gs-${id}" data-guide-sec="${id}">${item(id, label)}</button>`).join('')}</nav>`}
    <div class="gread">${secs.filter(([id]) => !one || id === cur).map(([id, , html]) => `<div class="gsect" id="gs-${id}">${html}</div>`).join('\n    ')}</div>
  </div></div>`;
}
// "How it fits together", said short: its areas by name, and the way to How it works, which shows them all.
function fitsLine(top){
  const inside = top.filter(([, c]) => !c.kind.startsWith('Outside')), outside = top.filter(([, c]) => c.kind.startsWith('Outside'));
  const names = xs => { const n = xs.map(([, c]) => rich(c.title)); return n.length > 6 ? `${n.slice(0, 6).join(', ')} and ${n.length - 6} more` : n.length > 1 ? `${n.slice(0, -1).join(', ')} and ${n.at(-1)}` : n.join(''); };
  return `<p>${[inside.length && `${plural(inside.length, 'area')}: ${names(inside)}.`, outside.length && `${plural(outside.length, 'outside service')}: ${names(outside)}.`].filter(Boolean).join(' ')}</p><div class="actions" style="margin-top:10px">${action('Open map', { aria: 'Open map: How it works', href: '#/map/root' })}</div>`;
}
// Features, said in a line: how many, and where they stand ("21 features · all built, not checked").
function featuresLine(){
  const by = new Map(); D.features.forEach(f => { const k = plainOf(fchip(f)); by.set(k, (by.get(k) || 0) + 1); });
  const where = by.size === 1 ? `all ${[...by.keys()][0].toLowerCase()}` : [...by].map(([k, n]) => `${n} ${k.toLowerCase()}`).join(', ');
  return `<p>${plural(D.features.length, 'feature')} · ${where}</p><div class="actions" style="margin-top:10px">${action('See all', { aria: 'See all features', href: '#/features' })}</div>`;
}
// What LAE learned, checked one at a time (the focused review); what's already checked under it.
function vLearned(){
  const A = D.adoption, open = A ? A.learned.filter(l => l.state === 'open') : [], rest = A ? A.learned.filter(l => l.state !== 'open') : [];
  const said = l => `${l.plain ? `<p style="font-weight:600">${rich(l.plain)}</p>${technicalDetail(`<p>${rich(l.text)}</p><p class="small soft" style="margin-top:2px">${rich(l.detail)}</p>`)}` : `<p style="font-weight:600">${rich(l.text)}</p><p class="small soft" style="margin-top:2px">${rich(l.detail)}</p>`}`;
  const meta = l => `<p class="meta" style="margin-bottom:6px">${l.kind === 'Other' ? '' : `<span class="kind">${esc(l.kind)}</span>`}<span class="soft">${esc(l.origin)}</span></p>`;
  const state = l => ['corrected', 'wrong'].includes(l.state) ? chip('Not quite · waiting for agent', 'warn') : l.state === 'rejected' ? chip('Not a rule · waiting for agent') : chip(l.state === 'adopted' ? 'Adopted as a rule' : 'You confirmed', 'ok');
  return `<div class="page"><a class="crumb" href="#/guide">${icon('back')}Project guide</a><div class="head"><h1>What LAE learned</h1></div>
    ${focusReview({ key: 'learned', label: 'Is this right?', items: open, done: 'Everything LAE learned is checked.', body: l => meta(l) + said(l) + (UI.learnWrong === l.id ? `<form class="actions learn-note" data-learn-note="${l.id}" novalidate style="margin-top:12px"><label class="sr" for="ln-${l.id}">What’s wrong?</label><input type="text" id="ln-${l.id}" placeholder="What’s wrong? (optional)" style="flex:1 1 240px"><button class="btn primary" type="submit" aria-label="Send: not quite">Send</button><button class="btn" type="button" data-learn-note-cancel="1">Cancel</button></form>` : ''),
      answers: l => l.rule ? [{ key: 'a', label: 'Adopt rule', icon: 'check', primary: true, attrs: x => `data-learn="${x.id}" data-to="adopted"` }, { key: 'n', label: 'Not a rule', icon: 'close', attrs: x => `data-learn="${x.id}" data-to="rejected"` }]
        : [{ key: 'r', label: 'Right', icon: 'check', primary: true, attrs: x => `data-learn="${x.id}" data-to="right"` }, { key: 'n', label: 'Not quite', icon: 'close', attrs: x => `data-learn-wrong="${x.id}"` }] })}
    ${rest.length ? `<section class="panel" style="margin-top:22px">${cardHead(`Checked ${countBadge(rest.length, 'thing')}`)}<ul class="list">${rest.map(l => `<li>${meta(l)}${said(l)}<div style="margin-top:6px">${state(l)}${action('Change', { aria: `Change your answer: ${plainOf(rich(l.plain || l.text))}`, attrs: `data-learn="${l.id}" data-to="open"` })}</div></li>`).join('')}</ul></section>` : ''}</div>`;
}
// The guide shows one section at a time on a phone: crossing that width draws it again.
matchMedia('(max-width: 760px)').addEventListener('change', () => { if (document.querySelector('#main .gwrap')) render(true); });
/* What LAE has accounted for: every conversation, change, file and piece of work since it joined, counted from git
   and the agents' own session files rather than from what an agent chose to write down (harness.md §8). */
function coveragePanel(){
  const C = D.coverage; if (!C) return '';
  const S = C.sessions, all = S.recorded + S.talk + S.running + S.open;
  const row = (ok, label, text, which, note) => `<li><div class="proofline" style="margin:0"><span class="${ok ? 't-ok' : 't-warn'}">${icon(ok ? 'check' : 'alert')}</span><div><strong style="font-weight:600">${label}</strong> · ${text}${note ? `<p class="small soft" style="margin-top:2px">${note}</p>` : ''}${which ? `${disclosure('Which', which)}` : ''}</div></div></li>`;
  // "Conversations · all 5 with your agents not written up yet": the word and the number said once.
  const parts = [S.recorded && `${S.recorded} written up`, S.talk && `${S.talk} with nothing to write up`, S.running && `${S.running} in progress`, S.open && `${S.open} not written up yet`].filter(Boolean);
  const nr = C.noRequirement.length, catchUp = {assisted:'at its next natural pause', 'on-request':'when you ask it to', paused:'once you turn recording back on'}[D.settings.recording];
  return `<section class="panel" aria-labelledby="g-cov-h">${cardHead('What LAE has covered', `${C.since ? `<span class="small muted">since ${fmtShort(C.since)}</span>` : ''}`, 'g-cov-h')}
    <ul class="list">
      ${row(!S.open, 'Conversations', !all ? 'none yet' : parts.length === 1 ? `${all === 1 ? 'the one' : 'all ' + all} with your agents ${parts[0].replace(/^\d+ /, '')}` : `${all} with your agents: ${parts.join(', ')}`)}
      ${row(!C.outsideOpen, 'Saved changes', C.outsideOpen ? `${C.outsideOpen} made without LAE ${C.outsideOpen > 1 ? 'aren’t' : 'isn’t'} written up yet` : `${C.commits === 1 ? 'the only one is' : `all ${C.commits} are`} written up`)}
      ${row(!C.unsaved, 'Unsaved work', C.unsaved ? `${plural(C.unsaved, 'file')} in the code changed and not saved yet` : 'none in the code', '',
        C.unsavedRecords && `${plural(C.unsavedRecords, 'LAE record')} not saved yet`)}
      ${row(!C.unmappedN, 'Code', C.unmappedN ? `${plural(C.unmappedN, 'file')} ${C.unmappedN > 1 ? 'aren’t' : 'isn’t'} on the map yet` : `all ${plural(C.files, 'file')} are on the map today`,
        C.unmappedN && `<p class="mono" style="margin-top:4px">${C.unmapped.map(esc).join(', ')}${C.unmappedN > C.unmapped.length ? `, and ${C.unmappedN - C.unmapped.length} more` : ''}</p>`,
        C.filesOffMap > 0 && `${C.filesOffMap} more ${C.filesOffMap === 1 ? 'file is' : 'files are'} about the whole project (the README, settings and the like) and ${C.filesOffMap === 1 ? 'belongs' : 'belong'} to no part, by design`)}
      ${row(!nr, 'Work', nr ? `${plural(nr, 'piece')} of work changed the code without a requirement behind ${nr > 1 ? 'them' : 'it'}` : 'every code change has a requirement behind it',
        nr && `<ul class="small" style="margin:4px 0 0;padding-left:18px">${C.noRequirement.map(x => `<li><a href="#/activity/${esc(x.id)}">${rich(x.title)}</a></li>`).join('')}</ul>`)}
    </ul>
    <p class="small soft" style="padding:0 20px 14px">Counted from the project’s history and your agents’ conversations on this computer, not from what an agent chose to write down. Your agent catches up on anything listed here ${catchUp}.</p></section>`;
}
// A health finding's next step: a page in the app, a plan's key (shown as that plan), or a plain instruction.
const healthNext = next => { if (!next) return '';
  if (next.startsWith('#/decisions/DEC-')) {
    const d = D.decisions.find(d => next === '#/decisions/' + d.id);
    return d ? `<br>${action(d.status === 'proposed' ? 'Review proposal' : 'View decision', {href: esc(next), aria: rich(d.title)})}` : '';
  }
  if (next.startsWith('#')) return `<br>${action(next.startsWith('#/decisions/review') ? 'Add reasons' : 'Open', { href: next })}`;
  const p = D.plans.find(x => x.key === next); return p ? `<br>${action('Open plan', { aria: `Open plan: ${rich(p.title)}`, href: `#/plans/${p.key}` })}` : `<br><span class="small soft">${esc(next)}</span>`; };
/* Code health: the project's own formatter, linter, type and architecture checks, as last run by `lae quality`. */
function qualityPanel(){
  const Q = D.guide.quality; if (!Q) return '';
  const word = {ok:['t-ok','check','passes'], problems:['t-warn','alert','found problems'], unavailable:['t-warn','alert','set up, but not installed on this computer'], unused:['t-muted','minus','not used here']};
  return `<section class="panel" aria-labelledby="g-q-h">${cardHead('Code health', `<span class="small muted">${Q.checks.some(c => ['ok','problems'].includes(c.state)) ? 'Checked' : 'No checks ran ·'} ${fmtShort(Q.at)}</span>`, 'g-q-h')}
    <ul class="list">${Q.checks.map(c => { const [tone, ic, w] = word[c.state]; return `<li><p class="proofline" style="margin:0"><span class="${tone}">${icon(ic)}</span><span><strong style="font-weight:600">${rich(c.what)}</strong> · ${w}${c.state === 'problems' && c.summary ? `<br><span class="small soft">${rich(c.summary)}</span>` : ''}</span></p></li>`; }).join('')}
      ${Q.notSetUp.map(k => `<li><p class="proofline" style="margin:0"><span class="t-warn">${icon('alert')}</span><span><strong style="font-weight:600">${esc(k)}</strong> · nothing checks this automatically yet</span></p></li>`).join('')}
      ${(Q.notUsed || []).map(k => `<li><p class="proofline" style="margin:0"><span class="t-muted">${icon('minus')}</span><span><strong style="font-weight:600">${esc(k)}</strong> · not used here, by the project’s own rules</span></p></li>`).join('')}</ul>
    <p class="small soft" style="padding:0 20px 14px">${Q.checks.length ? 'Ask your agent: “How healthy is the code?”' : Q.notSetUp.length ? 'Ask your agent to set up the missing checks.' : 'The project has no checks enabled here.'}</p></section>`;
}
function vPlaybook(){
  const ps = D.playbook ? D.playbook.proposals : [];
  return `<div class="page"><a class="crumb" href="#/guide">${icon('back')}Project guide</a><div class="head"><div><h1>Suggested changes to how your agent works</h1></div></div>
  <section class="panel">${ps.length ? ps.map(p => { const draft = /^Edit this line/.test(p.text || ''); return `<div class="verrow" style="display:block"><p style="font-weight:600">${draft ? 'Your agent hasn’t described this suggestion yet' : rich(p.text)}</p><p class="small soft" style="margin-top:4px">Why: ${esc(String(p.why || '').replace(/\.$/, ''))} · suggested ${when(p.when)}</p>
    ${disclosure('Exact change', `<pre>${esc(p.diff)}</pre>`)}
    <div class="actions" style="margin-top:10px">${p.state === 'open' && draft ? '<span class="small soft">Waiting for agent</span>' : p.state === 'open' ? `<button class="btn primary small" type="button" data-pb="${esc(p.id)}" data-to="approved">Approve</button><button class="btn quiet small" type="button" data-pb="${esc(p.id)}" data-to="declined">Not now</button>` : `${chip(p.state === 'approved' ? 'Approved · waiting for agent' : 'Not now', p.state === 'approved' ? 'ok' : '')}`}</div></div>`; }).join('') : emptyLine(`No suggested changes.`)}</section></div>`;
}
const INCIDENT_PLACES = [['unsure','Not sure'], ['live','Live version'], ['local','My computer']];
const inReadOnlyReview = () => document.documentElement.hasAttribute('data-lae-review');
function vProblem(fromIncidents){
  const back = fromIncidents ? '#/history/incidents' : '#/home', readOnly = inReadOnlyReview(), uncertain = !readOnly && UI.incidentUncertain;
  return `<div class="page problem-page">
    <a class="crumb" href="${back}">${icon('back')}${fromIncidents ? 'Incidents' : 'Home'}</a>
    <div class="head"><h1>Report a problem</h1></div>
    <form class="panel" id="problem-form" novalidate>
      <fieldset class="report-body"${uncertain ? ' disabled' : ''}>
        <label class="lbl" for="pr-text">What happened?</label>
        ${readOnly ? '<textarea id="pr-text" rows="4" placeholder="Describe what you saw" aria-required="true" data-text-draft></textarea>' : shotBox('id:problem-form','pr-text','Describe what you saw','Add picture',{required:true})}
        <fieldset class="problem-field report-place"><legend class="lbl" id="pr-where">Where did it happen?</legend>
        ${segc('where','unsure',INCIDENT_PLACES,'pr-where')}</fieldset>
      </fieldset>
      <div class="report-foot">
        ${readOnly ? '<p class="small soft">Text draft only. Add pictures in the local app.</p>' : ''}
        ${uncertain ? '<p class="small soft incident-save-note" role="status">Save not confirmed. You can retry the same report.</p>' : ''}
        <div class="actions">${uncertain ? '<a class="btn quiet" href="#/history/incidents" data-check-incident="1">Check History</a>' : `<a class="btn quiet" href="${back}" data-discard>Cancel</a>`}
        <button class="btn primary" type="submit" ${UI.savingIncident ? 'disabled' : ''}>${readOnly ? 'Download draft' : UI.savingIncident ? 'Saving…' : uncertain ? 'Retry save' : 'Report problem'}</button></div>
      </div>
    </form>
  </div>`;
}
function vReport(){
  if (!D.report) return `<div class="page"><a class="crumb" href="#/home">${icon('back')}Home</a><div class="head"><h1>Progress report</h1></div>${emptyCard(`No client is set for this project.`)}</div>`;
  const R = D.report, last = (D.reports || [])[0];
  return `<div class="page"><a class="crumb" href="#/home">${icon('back')}Home</a><div class="head"><div><h1>Update for ${esc(D.project.client)}</h1><p class="lede">${last ? `What changed since your last update, ${fmtShort(last.date)}. ` : ''}Nothing is sent from here.</p></div>
    <span class="actions">${iconButton('copy', 'Copy as a message', 'data-copy-report="1"')}${iconButton('download', 'Download as a file', 'data-save-report="1"')}</span></div>
  <section class="panel detail report" style="max-width:760px">${R.live ? `<section><h3>Live now</h3><p>${esc(R.live)}.</p></section>` : ''}
    ${R.sections.map(s => `<section><h3>${esc(s.title === 'Waiting for you' ? `Waiting for you, ${D.project.client}` : s.title)}</h3><ul>${s.items.map(x => `<li>${rich(x)}</li>`).join('')}</ul></section>`).join('') || '<p class="soft">Nothing new since the last update.</p>'}</section>
  ${UI.sent && UI.sent.text !== R.text ? `<p class="small soft" style="margin-top:14px;max-width:760px">The update changed after you ${UI.sent.how} it. Mark sent keeps the text you ${UI.sent.how}; copy or save it again to send the new one.</p>` : ''}
  <form class="actions" id="sent-form" novalidate style="margin-top:14px;gap:8px 12px"><span class="lbl" id="sent-via" style="margin:0">Sent it?</span>${segc('via', 'email', [['email', 'By email'], ['message', 'By message'], ['in person', 'In person']], 'sent-via')}<button class="btn" type="submit">Mark sent</button></form>
  ${(D.reports || []).length ? `<section class="panel" style="margin-top:22px;max-width:760px">${cardHead('Earlier updates')}<ul class="list">${D.reports.map(x => `<li>${fmtShort(x.date)} · to ${esc(x.to)} by ${esc(x.via)}${x.version !== '—' ? ` · version ${esc(x.version)} was live` : ''}</li>`).join('')}</ul></section>` : ''}</div>`;
}
// The section being read is marked in the list beside it as the reader scrolls (aria-current, styled like a selected
// row): the last one whose top has reached the top of the window (within 80 px: further down, a short section above
// a longer one would hand the mark on while still on screen), or the last section once the page can scroll no further. A section picked in the list stays marked while the jump's own scrolling runs, even if it is too
// short to reach that line; the reader's next scroll lets the position decide again.
let guideJumped = null, guideTick = false;
function markGuideSection(){
  guideTick = false;
  const nav = document.querySelector('.gnav'); if (!nav) return;
  const secs = [...document.querySelectorAll('.gread .gsect')]; if (!secs.length) return;
  const line = 80, atEnd = innerHeight + scrollY >= document.documentElement.scrollHeight - 2;
  let cur = secs.filter(s => s.getBoundingClientRect().top <= line).at(-1) || secs[0];
  if (atEnd) cur = secs.at(-1);
  const picked = guideJumped && document.getElementById(guideJumped);
  if (picked) { const r = picked.getBoundingClientRect(); if (r.top < innerHeight && r.bottom > 0) cur = picked; }
  nav.querySelectorAll('button[data-jump]').forEach(b => {
    if (b.dataset.jump === cur.id) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
  });
}
addEventListener('scroll', () => { if (!guideTick) { guideTick = true; requestAnimationFrame(markGuideSection); } }, {passive:true});
addEventListener('resize', () => markGuideSection(), {passive:true});
for (const ev of ['wheel', 'touchstart', 'keydown']) addEventListener(ev, () => { guideJumped = null; }, {passive:true, capture:true});

