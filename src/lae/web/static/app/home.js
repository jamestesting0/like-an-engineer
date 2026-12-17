// Home.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== Views ===== */
function vHome(){
  if (!D.features.length && !needs().length && !D.log.length && !Object.keys(D.comps).length && !D.studies?.length && !seriesList().length && !D.measurements?.error) return `<div class="page">
  <div class="head"><div><h1>${esc(D.project.name)}</h1><p class="lede">Tell your agent what you want to build. For example:</p></div><a class="btn" href="#/features/new">Add idea</a></div>
  <section class="panel detail"><ul style="margin:0;padding-left:18px"><li>“I want a website where people can book a class and cancel if their plans change.”</li><li style="margin-top:6px">“My client sent this email about what they need. Please turn it into a plan.”</li></ul>
    <p class="small soft" style="margin-top:14px">Your agent writes down what you want, asks a few questions, and shows the plan here before building anything.</p></section>
  <section class="panel" style="margin-top:22px" aria-labelledby="h-needs">${cardHead('Needs you', '', 'h-needs')}${emptyLine(`Nothing needs you right now.`)}</section></div>`;
  const n = needs(), since = sinceItems(), before = builtBefore(), active = D.features.filter(f => !before.includes(f)), many = active.length > 6;
  const rank = f => badFeature(f) || counts(f).problem ? 0 : ({building:1, defining:2, agreed:3, planned:4, built:5})[f.status] ?? 9;
  const shown = many ? active.filter(f => rank(f) < 9).sort((a, b) => rank(a) - rank(b)).slice(0, 6) : active;
  let rest = '';
  if (many) { const others = active.filter(f => !shown.includes(f)), by = (...st) => others.filter(f => st.includes(f.status)).length, act = others.filter(f => rank(f) < 5).length;
    rest = [act && `${act} more in progress`, by('built') && `${by('built')} more built`, by('done') && `${by('done')} done`, by('idea') && plural(by('idea'), 'idea'), by('paused','dropped') && `${by('paused','dropped')} paused or dropped`].filter(Boolean).join(' · '); }
  // Home answers three things at a glance: the one next step, what else needs you (chores folded into one row), what
  // changed. Records to keep right (NEED_GROUP 4) are one row, "N things to review", not four rows of their own.
  const main = n.filter(it => NEED_GROUP[it.kind] < 4), chores = n.filter(it => NEED_GROUP[it.kind] === 4), next = main[0];
  const rest4 = main.slice(1, 4);
  const choreRow = next && chores.length ? `<li><a class="rowlink" href="#/needs"><div class="need">${icon('check')}<div><span class="t">${plural(chores.length, 'thing')} to review</span><p class="why">When you have time</p></div></div></a></li>` : '';
  const nextCard = next ? (([ic, href, title, why]) => `<section class="panel nextstep" aria-labelledby="h-next" data-need="${next.kind}" data-card="${esc(needKey(next))}"><div class="next-in">${icon(ic)}<div class="next-txt"><h2 id="h-next">Next for you</h2><p class="next-t">${title}</p>${why ? `<p class="why">${why}</p>` : ''}</div><a class="btn primary" href="${href}" aria-label="${NEED_VERB[next.kind] || 'Open'}: ${plainOf(title)}">${NEED_VERB[next.kind] || 'Open'}</a></div></section>`)(needParts(next)) : '';
  const others = [...rest4.map(it => needRow(it)), choreRow].filter(Boolean);
  // What changed: since your last look when there's something new (and Mark seen), else the latest work.
  const changed = since.length
    ? `<section class="panel" aria-labelledby="h-changed">${cardHead('What changed since you last looked', `<span class="actions">${action('Mark seen', { attrs: 'data-seen="1"' })}${iconLink('go', 'All work in History', '#/history')}</span>`, 'h-changed')}
        <ul class="list since">${since.slice(0, 5).map(x => `<li><a class="rowlink" href="${x.href}"><span class="t">${rich(x.title)}</span><p class="small soft">${cap(x.state)} · ${esc(x.when)}</p></a></li>`).join('')}${since.length > 5 ? `<li>${action('See all', { aria: `See all ${since.length} changes in History`, href: '#/history' })}</li>` : ''}</ul></section>`
    : `<section class="panel" aria-labelledby="h-latest">${cardHead('Latest work', iconLink('go', 'All work in History', '#/history'), 'h-latest')}
    <div>${D.log.slice(0,3).map(l => entry(l, false, true)).join('')}</div></section>`;
  return `<div class="page">
  <div class="head"><div><h1>${esc(D.project.name)}</h1><p class="lede">${rich(D.project.summary)}</p>${liveLine()}</div>
    <span class="actions">${D.project.client ? `<a class="btn" href="#/report" aria-label="Write update for ${esc(D.project.client)}">Write update</a>` : ''}<a class="btn" href="#/features/new">Add idea</a><a class="btn quiet" href="#/problem">Report problem</a></span></div>
  ${nextCard || `<section class="panel nextstep done" aria-labelledby="h-next"><div class="next-in">${icon('check')}<div class="next-txt"><h2 id="h-next">${chores.length ? 'Nothing urgent' : 'Nothing needs you right now'}</h2><p class="why">${chores.length ? `${plural(chores.length, 'thing')} to review when you have time` : 'Your agent asks here when it does.'}</p></div>${chores.length ? action('See reviews', { href: '#/needs' }) : ''}</div></section>`}
  <div class="grid2">
    <div class="stack">
      ${homeMap()}
      ${single() ? homePerformance() : ''}
      ${others.length ? `<section class="panel" aria-labelledby="h-needs">${cardHead('Also needs you', n.length > 1 ? iconLink('go', `See all ${n.length} in Needs you`, '#/needs') : '', 'h-needs')}
        <ul class="list">${others.join('')}</ul></section>` : ''}
    </div>
    <div class="stack">
    ${single() ? '' : homePerformance()}
    ${D.features.length ? `<section class="panel" aria-labelledby="h-stand">${cardHead('Where things stand', iconLink('go', 'All features', '#/features'), 'h-stand')}
      <ul class="list">${shown.map(f => `<li>${badFeature(f) ? errRow(f) : `<a class="rowlink" href="#/features/${f.slug}"><div class="feat-row"><span class="t">${rich(f.title)}</span>${fchip(f)}${seg(f)}</div></a>`}</li>`).join('')}${before.length ? `<li><a class="rowlink" href="#/features"><div class="feat-row"><span class="t">${plural(before.length, 'feature')} built before LAE</span>${chip('Not checked yet', 'warn')}</div></a></li>` : ''}${rest ? `<li><a class="small quiet" href="#/features">${rest}</a></li>` : ''}</ul></section>` : D.studies?.length ? `<section class="panel">${cardHead('Studies', iconLink('go','All studies','#/studies'))}
      <ul class="list">${D.studies.slice(0,3).map(st => studyRow(st)).join('')}</ul></section>` : ''}
      ${since.length || D.log.length ? changed : ''}
    </div>
  </div>
</div>`;
}
// On a single column keep both visual entry points together before the secondary queue.
matchMedia('(max-width: 1080px)').addEventListener('change', () => {
  if (document.getElementById('h-perf')) render(true);
});
function liveLine(){
  const L = D.live; if (!L) return '';
  const newer = D.log.filter(l => l.checkpoint && l.status === 'done' && l.date > L.since).length;
  return `<p class="small soft" style="margin-top:8px">Live since ${fmtShort(L.since)}: <a href="#/activity/${L.log}">version ${esc(L.version)}</a>${L.verified ? '' : ' · reported, not checked'}${newer ? ` · ${plural(newer,'newer change')} not live yet` : ''}</p>`;
}
/* A visit lasts until the app is opened again, or until the owner comes back to it after half an hour with the page
   hidden. Its first look at Home compares with when the owner last looked before, and keeps that for the whole visit,
   so following one of the panel's links and coming back finds it still there. Leaving Home records the look. */
function visitHome(){
  if (UI.visit) return;
  UI.visit = true;
  UI.since = D.lastSeen || null;
  markSeen();
}
const markSeen = () => { D.lastSeen = new Date().toISOString();
  fetch('/api/act', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'seen'})}).catch(() => {}); };
let hiddenAt = 0;
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { hiddenAt = Date.now(); return; }
  if (!hiddenAt || Date.now() - hiddenAt < 30 * 60e3) return;
  UI.visit = false;
  if (lastRoute === 'home' && !FATAL) { visitHome(); render(true); }
});
function sinceItems(){
  // Exact times (`at`, `readyAt`, `raw`), not the minutes shown: a change in the same minute as the visit is placed right.
  const since = UI.since && Date.parse(UI.since); if (!since) return [];
  const after = t => !!t && Date.parse(t) > since, out = [];
  D.log.filter(l => after(l.at)).forEach(l => {
    // Worded as the status engine judges proof (Gate B, M2): "checked" only for a run a recognised test runner
    // counted; any other run or a hand check is reported; work that changed no code was recorded, not built.
    const outcomes = [...l.evidence, ...(l.recheck ? [l.recheck] : [])].map(receiptOutcome);
    if (outcomes.includes('failed') || outcomes.includes('unrun')) {
      const state = outcomes.includes('failed') ? 'a check failed' : 'a check couldn’t run';
      out.push({at:l.date, title:l.title, state, href:`#/activity/${l.id}/evidence`, when:fmtShort(l.date)});
      return;
    }
    const counted = l.evidence.some(e => receiptOutcome(e) === 'passed');
    const verb = l.status === 'in-progress' ? 'Started' : l.status === 'no-code-change' ? 'Recorded' : l.type === 'Bug fix' ? 'Fixed' : 'Built';
    const proof = l.status === 'in-progress' || l.status === 'no-code-change' ? '' : counted ? ' and checked'
      : (l.evidence.length || l.how) ? ' (reported working, not checked by a test)' : ' (not checked)';
    out.push({at:l.date, title:l.title, state:`${lc(verb)}${proof}${l.status === 'done' && !l.checkpoint ? ', not saved yet' : ''}`, href:`#/activity/${l.id}`, when:fmtShort(l.date)});
  });
  D.plans.filter(p => p.status === 'waiting' && after(p.readyAt)).forEach(p => out.push({at:p.draftedAt, title:p.title, state:'new plan, waiting for you', href:`#/plans/${p.key}`, when:p.drafted}));
  allReqs().filter(r => r.confirmed && after(r.confirmed.raw)).forEach(r => out.push({at:r.confirmed.date, title:`${r.id} ${r.text}`, state:r.confirmed.problem ? 'problem reported' : r.status === 'reported' ? 'said to work, waiting for you to check' : 'confirmed', href:`#/features/${r.feature.slug}/req/${r.id}`, when:fmtShort(r.confirmed.date)}));
  return out.sort((a,b) => a.at < b.at ? 1 : -1);
}
function standLine(f){
  if (!f.reqs.length) return 'Waiting for agent to draft requirements';
  const c = counts(f), w = working(c), plan = D.plans.find(p => p.key === f.key), q = (f.questions||[]).filter(x => x.status === 'open').length;
  // In the requirements' own status words, so the row, the feature page and each requirement say the same thing
  // ("1 confirmed · 2 built, not checked"); how strong each proof is stays apart.
  const bits = ORDER.filter(k => c[k]).map(k => `${c[k]} ${ST[k].label.replace(' · ', ', ').toLowerCase()}`);
  if (plan && plan.status === 'waiting') bits.push('plan waiting for you');
  if (q) bits.push(plural(q, 'question'));
  const notYet = f.reqs.filter(r => !WORKING.includes(delivery(r)));
  // With one or two left, naming them answers "what doesn't work yet?" without opening the feature.
  if (notYet.length && notYet.length <= 2 && w) bits.push(`not yet: ${notYet.map(r => esc(r.text.charAt(0).toLowerCase() + r.text.slice(1))).join('; ')}`);
  return bits.join(' · ');
}
