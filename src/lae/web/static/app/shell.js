// The page shell and the router.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== Shell & routing ===== */
const NAV = [['home','Home','home'],['guide','Project guide','guide'],['needs','Needs you','needs'],null,['features','Features','feature'],['plans','Plans','plan'],['studies','Studies','study'],null,['history','History','activity'],['map','How it works','map'],['workflows','Workflows','workflow'],null,['settings','Settings','settings']];
// Pages that live under another sidebar item: a piece of work or a decision under History, a client note under Features.
const NAV_OF = {activity:'history', decisions:'history', notes:'features'};
/* What's waiting for your agent, in your words. The agent's queue names records by their keys ("Version 1 of ACC
   agreed") and keeps only a title's first 60 letters, so the sidebar words the common requests itself. */
function pendingText(p){
  const f = D.features.find(x => x.key === p.ref), plan = D.plans.find(x => x.key === p.ref), fl = D.flows.find(x => x.id === p.ref);
  const q = D.features.flatMap(x => x.questions || []).find(x => x.id === p.ref), r = p.ref && findReq(p.ref), st = (D.studies || []).find(x => x.id === p.ref), wf = wfOf(p.ref), dec = D.decisions.find(x => x.id === p.ref);
  const said = {agreed: f && `Agreed: ${f.title}`, 'plan-approved': plan && `Approved: ${plan.title}`, 'flow-approved': fl && `Approved: ${fl.title}`,
    'plan-changes': plan && `Changes asked for: ${plan.title}`, answer: q && `Answer: ${q.text}`, problem: r && `Problem: ${r.text}`,
    'study-adopted': st && `Adopted: ${st.question}`, 'study-set-aside': st && `Set aside: ${st.question}`, 'wrong-statement': 'Something it recorded that wasn’t said',
    'learned-corrected': 'A correction to what LAE learned', 'playbook-approved': 'A change you approved to how it works',
    'workflow-approved': wf && `Approved: ${wf.title}`, 'workflow-changes': wf && `Changes asked for: ${wf.title}`,
    'workflow-declined': wf && `Declined: ${wf.title}`, 'workflow-retired': wf && `Retired: ${wf.title}`,
    'decision-accepted': dec && `Accepted: ${dec.title}`, 'decision-not-this': dec && `Not this: ${dec.title}`}[p.request];
  if (said) return said;
  const cut = p.what.lastIndexOf(' ', 57);
  return p.what.length < 60 ? p.what : p.what.slice(0, cut > 0 ? cut : 57) + '…';
}
function shell(route){
  document.getElementById('proj-name').textContent = D.project.name;
  document.getElementById('proj-for').textContent = D.project.clientFull ? `For ${D.project.clientFull}${D.project.org ? ', ' + D.project.org : ''}` : '';
  // On another branch than the main one, every page says so (web-app.md, Another branch).
  const pb = document.getElementById('proj-branch'); pb.hidden = !D.project.branch;
  pb.innerHTML = D.project.branch ? `Showing branch <code>${esc(D.project.branch)}</code>` : '';
  const n = needs().length;
  const cur = NAV_OF[route] || route;
  document.getElementById('nav').innerHTML = NAV.map(x => x ? `<li><a class="nav" href="#/${x[0]}" ${cur===x[0]?'aria-current="page"':''}>${icon(x[2])}<span>${x[1]}</span>${x[0]==='needs' && n ? `<span class="count" aria-label="${n} items">${n}</span>` : ''}</a></li>` : '<li class="sep" role="separator"></li>').join('');
  const p = D.pending, rec = D.settings.recording;
  document.getElementById('bridge').innerHTML = p.length
    ? `<strong>Waiting for agent · ${p.length}</strong><p>Not sent yet: copy it to your agent.</p><ul><li>${rich(pendingText(p.at(-1)))}</li>${p.length > 1 ? `<li>and ${p.length - 1} more</li>` : ''}</ul>${iconButton('copy', 'Copy a message for your agent', 'id="copy-ai"', 'bridge-copy')}`
    : '';
  if (rec !== 'assisted') document.getElementById('bridge').insertAdjacentHTML('beforeend', `<p${p.length ? ' style="margin-top:8px"' : ''}>Recording: ${rec === 'paused' ? 'paused' : 'on request'}</p>`);
  // The card speaks only when something is waiting or recording isn't on: "seen everything" on every page was noise.
  document.getElementById('bridge').hidden = !p.length && rec === 'assisted';
  const top = document.getElementById('top-needs'); top.textContent = n ? `${n} need you` : ''; top.hidden = !n;
  document.getElementById('top-title').textContent = D.project.name || 'Like an Engineer';
}
let lastRoute = '', lastHash = '';
const BAR = '<div class="refreshbar" role="status">Your agent updated the project.<button class="btn small" type="button" data-refresh="1">Refresh</button></div>';
// The bar alone, without redrawing the page under the owner's hands.
function showBar(){ const page = document.querySelector('#main .page'); if (page && !page.querySelector(':scope > .refreshbar')) page.insertAdjacentHTML('afterbegin', BAR); }
/* The phone menu slides in below the top bar, so its own button stays visible to close it; Escape and a tap beside
   it close it too. While it's open the page behind can't be reached. */
function setMenu(open){
  const btn = document.getElementById('menu');
  document.getElementById('side').classList.toggle('open', open);
  btn.setAttribute('aria-expanded', open); btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  btn.querySelector('use').setAttribute('href', open ? '#i-close' : '#i-menu');
  document.getElementById('main').inert = open;
}
function render(keep){
  DC = new Map();
  const [r, a, b, c] = location.hash.replace(/^#\/?/, '').split('/');
  const route = r || 'home';
  const inFlows = route === 'map' && a === 'flows', inFlowCatalog = inFlows && !b;
  const inIncidents = route === 'history' && a === 'incidents';
  if (!keep && route === 'activity' && !lastHash.startsWith('#/activity/')) {
    UI.incidentOrigin = ['#/history', '#/history/work'].includes(lastHash) ? UI.historyFilter : null;
  }
  // Full screen is for the map's diagrams and flows; going anywhere else leaves it.
  if (UI.fs && !(route === 'map' && a !== 'files' && !inFlowCatalog)) setFull(false, true);
  // The Files filter belongs to that visit of How it works: leaving the section clears it.
  if (route !== 'map') UI.fileQ = '';
  // Procedures moved from How it works to Workflows (workflows.md §9); old links to them still arrive.
  if (route === 'map' && a === 'flows' && procedures().some(fl => fl.id === b)) { history.replaceState(null, '', `#/workflows/${b}${c ? '/' + c : ''}`); return render(keep); }
  // Activity and Decisions became History's Work and Decisions, and client notes moved into Features; links and
  // bookmarks to the old lists still arrive.
  const moved = a ? null : {activity:'#/history/work', decisions:'#/history/decisions', notes:'#/features'}[route];
  if (moved) { history.replaceState(null, '', moved); return render(keep); }
  let html;
  if (route === 'home' && !keep) visitHome();
  else if (lastRoute === 'home' && !keep) markSeen();
  if (route === 'home') html = vHome();
  else if (route === 'needs') html = vNeeds();
  else if (route === 'guide') html = a === 'playbook' ? vPlaybook() : vGuide(a);
  else if (route === 'problem') html = vProblem(a === 'incidents');
  else if (route === 'studies') html = a ? vStudy(a) : vStudies();
  else if (route === 'features') html = (!a || a === 'all' || a === 'new') ? vFeatures(a) : vFeature(a, b === 'req' ? 'reqs' : b, b === 'req' ? c : null, b === 'versions' ? c : null, b === 'reqs' ? c : null);
  else if (route === 'plans') html = a ? vPlan(a) : vPlans();
  else if (route === 'history') html = vHistory(a);
  else if (route === 'activity') html = vEntry(a);
  else if (route === 'decisions') html = vDecisions(a, b);
  // A part's level: #/map/part/<id>[/<selected>]; an old #/map/<id> still opens it, as the tabs Files and Flows win.
  else if (route === 'map') html = a === 'part' && (b || !D.comps.part) ? vMap(b || 'root', c, null, true) : vMap(a, b, c);
  else if (route === 'workflows') html = a ? vWorkflow(a, b, c) : vWorkflows();
  else if (route === 'report') html = vReport();
  else if (route === 'search') html = vSearch(a, b);
  else if (route === 'notes') html = vNote(a);
  else if (route === 'settings') html = vSettings();
  else html = notFound();
  if (D.errors.updated) html = html.replace('<div class="page">', '<div class="page">' + BAR);
  const y = window.scrollY, focus = keep ? focusOf() : null;
  if (!keep && lastHash.startsWith('#/problem')) saveDrafts();
  if (!keep && lastRoute === 'needs' && route !== 'needs') UI.needsPlace = {y, focus:focusOf()};
  if (!keep && lastHash === FLOWS_HOME && !inFlowCatalog) UI.flowPlace = {y, focus:focusOf()};
  if (!keep && lastHash === '#/history/incidents' && !inIncidents) UI.incidentPlace = {y, focus:focusOf()};
  if (keep) saveDrafts();
  shell(route);
  // The sidebar's search box shows what was searched only on the results.
  const gq = document.getElementById('gq'); if (gq && document.activeElement !== gq) gq.value = route === 'search' ? decodeURIComponent(a || '') : '';
  const main = document.getElementById('main');
  main.innerHTML = html;
  if (keep || route === 'problem') restoreDrafts();
  initCanvas();
  initWorkflow();
  markGuideSection();
  // A flow wider than its panel fades at the edge it continues past, so a cut-off step reads as "scroll for more",
  // and it can be dragged sideways, with the lane names staying in view; a press that doesn't move still follows a step's link.
  document.querySelectorAll('.flowwrap').forEach(w => { const edge = () => { w.classList.toggle('more', w.scrollLeft + w.clientWidth < w.scrollWidth - 2); w.querySelector('.lanelab')?.setAttribute('transform', `translate(${w.scrollLeft} 0)`); };
    edge(); w.addEventListener('scroll', edge, {passive:true});
    let d = null;
    w.addEventListener('pointerdown', e => { if (e.button === 0 && w.scrollWidth > w.clientWidth) d = {x:e.clientX, left:w.scrollLeft, id:e.pointerId, moved:false}; });
    w.addEventListener('pointermove', e => { if (!d) return; const dx = e.clientX - d.x; if (!d.moved && Math.abs(dx) < 4) return;
      if (!d.moved) { d.moved = true; w.setPointerCapture(d.id); w.classList.add('dragging'); } w.scrollLeft = d.left - dx; });
    const stop = () => { if (d && d.moved) { UI.dragged = true; setTimeout(() => { UI.dragged = false; }); } d = null; w.classList.remove('dragging'); };
    w.addEventListener('pointerup', stop); w.addEventListener('pointercancel', stop);
    w.addEventListener('click', e => { if (UI.dragged) { e.preventDefault(); e.stopPropagation(); } }, true); });
  // On a phone the tab strip scrolls; keep the current tab in view.
  const tab = document.querySelector('.tabs [aria-current="page"]'); if (tab) tab.parentElement.scrollLeft = tab.offsetLeft - 16;
  if (keep) { window.scrollTo(0, y); refocus(focus); return; }
  setMenu(false);
  const anchor = (['activity','needs','guide'].includes(route) && a) ? document.getElementById(a)
    : route === 'history' && (b || a) ? document.getElementById(b || a) : null;
  // A study's sections are one page; `#/studies/<slug>/evidence` (and the others) opens it at that section.
  const section = route === 'studies' && b ? document.getElementById('study-' + b) : null;
  const recovery = inFlows && c?.match(/^(?:v\d+-)?recovery-([a-z0-9-]+)$/);
  const caseTarget = recovery ? document.getElementById(`recovery-${recovery[1]}`) : null;
  // In one column a part's details sit below the map: a link or tap to the part brings them into view. Coming back
  // from a decision to the decisions list returns to where the list was left.
  const partDetail = route === 'map' && a !== 'flows' && (a === 'part' ? c : b) && single() ? document.getElementById('compdetail') : null;
  if (route === 'decisions' && a && lastHash === '#/history/decisions') UI.decListY = y;
  const needsPlace = route === 'needs' && !a ? UI.needsPlace : null;
  const flowPlace = inFlowCatalog ? UI.flowPlace : null;
  const incidentPlace = inIncidents ? UI.incidentPlace : null;
  if (anchor) anchor.scrollIntoView({block:'center'});
  else if (needsPlace) window.scrollTo(0, needsPlace.y);
  else if (flowPlace) window.scrollTo(0, flowPlace.y);
  else if (incidentPlace) window.scrollTo(0, incidentPlace.y);
  else if (caseTarget) caseTarget.scrollIntoView({block:'start'});
  else if (partDetail || section) (partDetail || section).scrollIntoView({block:'start'});
  else if (route === 'history' && a === 'decisions' && single() && lastHash.startsWith('#/decisions/') && UI.decListY != null) window.scrollTo(0, UI.decListY);
  // A workflow's page opened by a refresh goes back to where it was read.
  else if (route === 'workflows' && a && !lastRoute && UI.wf.y[a] != null) window.scrollTo(0, UI.wf.y[a]);
  else {
    if (inFlows || (route !== lastRoute || route !== 'map') && !(route === 'workflows' && a && lastHash.split('/')[2] === a)) window.scrollTo(0, 0);
    // A link to a step brings it into view: a workflow's (`…/flow/3`), or a flow's (`…/3`).
    if ((route === 'workflows' && b === 'flow' && c) || /\/\d+$/.test(location.hash) || (inFlows && /^v\d+-step-\d+$/.test(c || ''))) stepInView();
  }
  lastRoute = route; lastHash = location.hash;
  // (Not while the owner types in Search everything, which searches as they type.)
  if (document.activeElement?.id !== 'gq') main.focus({preventScroll:true});
  if (needsPlace) refocus(needsPlace.focus);
  if (flowPlace) refocus(flowPlace.focus);
  if (incidentPlace) refocus(incidentPlace.focus);
  caseTarget?.querySelector('summary')?.focus({preventScroll:true});
  if (route === 'features' && a === 'new') document.getElementById('idea')?.focus();
}
