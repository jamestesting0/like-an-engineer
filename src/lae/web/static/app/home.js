// Home.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== Views ===== */
function vHome(){
  if (!D.features.length) return `<div class="page">
  <div class="head"><div><h1>${esc(D.project.name)}</h1><p class="lede">Tell your agent what you want to build. For example:</p></div><a class="btn" href="#/features/new">${icon('plus')}Add an idea</a></div>
  <section class="panel detail"><ul style="margin:0;padding-left:18px"><li>“I want a website where people can book a class and cancel if their plans change.”</li><li style="margin-top:6px">“My client sent this email about what they need. Please turn it into a plan.”</li></ul>
    <p class="small soft" style="margin-top:14px">Your agent writes down what you want, asks a few questions, and shows the plan here before building anything.</p></section>
  <section class="panel" style="margin-top:22px" aria-labelledby="h-needs">${cardHead('Needs you', '', 'h-needs')}<p class="empty">Nothing needs you right now.</p></section></div>`;
  const n = needs(), since = sinceItems(), before = builtBefore(), active = D.features.filter(f => !before.includes(f)), many = active.length > 6;
  const rank = f => badFeature(f) || counts(f).problem ? 0 : ({building:1, defining:2, agreed:3, planned:4, built:5})[f.status] ?? 9;
  const shown = many ? active.filter(f => rank(f) < 9).sort((a, b) => rank(a) - rank(b)).slice(0, 6) : active;
  let rest = '';
  if (many) { const others = active.filter(f => !shown.includes(f)), by = (...st) => others.filter(f => st.includes(f.status)).length, act = others.filter(f => rank(f) < 5).length;
    rest = [act && `${act} more in progress`, by('built') && `${by('built')} more built`, by('done') && `${by('done')} done`, by('idea') && plural(by('idea'), 'idea'), by('paused','dropped') && `${by('paused','dropped')} paused or dropped`].filter(Boolean).join(' · '); }
  return `<div class="page">
  <div class="head"><div><h1>${esc(D.project.name)}</h1><p class="lede">${rich(D.project.summary)}</p>${liveLine()}</div>
    <span class="actions"><a class="btn" href="#/features/new">${icon('plus')}Add an idea</a><a class="btn" href="#/problem">${icon('alert')}Report a problem</a></span></div>
  <div class="grid2">
    <div class="stack">
      <section class="panel" aria-labelledby="h-needs">${cardHead('Needs you', n.length > 4 ? '<a href="#/needs">See all</a>' : '', 'h-needs')}
        <ul class="list">${n.slice(0,4).map(it => needRow(it)).join('') || '<li class="empty">Nothing needs you right now.</li>'}</ul></section>
    </div>
    <div class="stack">
    <section class="panel" aria-labelledby="h-stand">${cardHead('Where things stand', `<span style="display:flex;gap:16px;flex-wrap:wrap">${D.project.client ? `<a href="#/report">Update for ${esc(D.project.client)}</a>` : ''}<a href="#/features">Features</a></span>`, 'h-stand')}
      <ul class="list">${shown.map(f => `<li>${badFeature(f) ? errRow(f) : `<a class="rowlink" href="#/features/${f.slug}"><div class="feat-row"><span class="t" style="font-weight:600">${rich(f.title)}</span>${fchip(f)}${seg(f)}<span class="small soft full">${standLine(f)}</span></div></a>`}</li>`).join('')}${before.length ? `<li><a class="rowlink" href="#/features"><div class="feat-row"><span class="t" style="font-weight:600">${plural(before.length, 'feature')} built before LAE</span><span class="small muted">not checked yet</span></div></a></li>` : ''}${rest ? `<li><a class="small quiet" href="#/features">${rest}</a></li>` : ''}</ul></section>
      ${since.length ? `<section class="panel" aria-labelledby="h-since">${cardHead('Since you last looked', '<button class="btn quiet small" type="button" data-seen="1">Mark as seen</button>', 'h-since')}
        <ul class="list since">${since.slice(0, 5).map(x => `<li><a class="rowlink" style="display:inline" href="${x.href}">${rich(x.title)}</a> <span class="small muted nowrap">· ${x.state} · ${esc(x.when)}</span></li>`).join('')}${since.length > 5 ? `<li><a class="small" href="#/history">and ${since.length - 5} more changes in History</a></li>` : ''}</ul></section>` : ''}
    </div>
  </div>
  <section class="panel" style="margin-top:22px" aria-labelledby="h-latest">${cardHead('Latest work', '<a href="#/history">History</a>', 'h-latest')}
    <div>${D.log.slice(0,3).map(l => entry(l, false, true)).join('')}</div></section>
</div>`;
}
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
    const verb = l.status === 'in-progress' ? 'Started' : l.type === 'Bug fix' ? 'Fixed' : 'Built';
    const proof = l.status === 'in-progress' ? '' : l.evidence.length ? ' and checked' : l.how ? ' (reported working)' : ' (not checked)';
    out.push({at:l.date, title:l.title, state:`${lc(verb)}${proof}${l.status === 'done' && !l.checkpoint ? ', not saved yet' : ''}`, href:`#/activity/${l.id}`, when:fmtShort(l.date)});
  });
  D.plans.filter(p => p.status === 'waiting' && after(p.readyAt)).forEach(p => out.push({at:p.draftedAt, title:p.title, state:'new plan, waiting for you', href:`#/plans/${p.key}`, when:p.drafted}));
  allReqs().filter(r => r.confirmed && after(r.confirmed.raw)).forEach(r => out.push({at:r.confirmed.date, title:`${r.id} ${r.text}`, state:r.confirmed.problem ? 'problem reported' : 'confirmed', href:`#/features/${r.feature.slug}/req/${r.id}`, when:fmtShort(r.confirmed.date)}));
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
