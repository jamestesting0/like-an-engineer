// Studies.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ----- studies (studies.md §4–6) ----- */
const STUDY_STATE = {ready:['Ready for you','warn'], adopted:['Adopted',''], aside:['Set aside',''], read:['Read',''], draft:['Being written','info']};
const studyChip = st => { const [l, t] = STUDY_STATE[st.status] || STUDY_STATE.draft; return `${chip(l, t)}`; };
const studyRow = (st, chip = true) => `<li><a class="rowlink" href="#/studies/${st.slug}"><div class="feat-row"><span class="t">${rich(st.question)}</span>${chip ? studyChip(st) : ''}${st.short ? `<span class="small soft full clamp1">${rich(st.short)}</span>` : ''}</div></a></li>`;
function vStudies(){
  const L = (D.studies || []).slice().sort((a, b) => (b.written || '').localeCompare(a.written || '')), aside = L.filter(st => st.status === 'aside'), rest = L.filter(st => st.status !== 'aside');
  if (!L.length) return `<div class="page"><div class="head"><h1>Studies</h1></div>${emptyCard(`No studies yet. Ask your agent “What are our options for …?” and it can lay them out here.`)}</div>`;
  return `<div class="page"><div class="head"><h1>Studies</h1></div><div class="stack">${rest.length ? `<section class="panel"><ul class="list">${rest.map(st => studyRow(st)).join('')}</ul></section>` : ''}
    ${aside.length ? groupBox('studies:aside', 'Set aside', countBadge(aside.length, ['study', 'studies']), `<ul class="list">${aside.map(st => studyRow(st, false)).join('')}</ul>`, true) : ''}</div></div>`;
}
const ROW_LABEL = {get:'What you get', money:'Money', time:'Time until it works', effort:'Your effort', risk:'What could go wrong', undo:'Changing your mind later'};
const CONFIDENCE = {high:'High', moderate:'Moderate', low:'Low'};
const REACH = {web:'Researched on the live web.', index:'Researched in a search index only; no page was opened live.', none:'Researched without the web.'};
// An evidence item's glyph and tone: from the docs is neutral; only a test receipt makes a measurement green and solid.
const EVSTYLE = {docs:['evidence','muted'], measured:['evidence','ok'], reported:['reported','ok'], reasoning:['reported','warn'], unknown:['notstarted','muted']};
const evLabel = e => esc(e.label.replace(/opened (\d{4}-\d{2}-\d{2})$/, (m, d) => 'opened ' + fmtShort(d + 'T12:00')));
const hostOf = url => { try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return url; } };
const researchedNote = st => st.researched ? `<span class="muted">Researched on ${fmtShort(st.researched + 'T12:00')}; prices and versions may have changed.</span>` : '';
function vStudy(slug){
  const st = (D.studies || []).find(x => x.slug === slug); if (!st) return notFound();
  const f = st.feature && feat(st.feature), dec = st.decision && D.decisions.find(d => d.id === st.decision);
  // The state is said once: by the action while the study waits for you, otherwise in this line (a draft by its chip).
  // A study set aside keeps its link to the decision it was adopted as, which may still stand.
  const meta = [st.practice && 'Practice example', f && `<a href="#/features/${f.slug}">${rich(f.title)}</a>`, st.written && `${st.status === 'draft' ? 'Started' : 'Written'} ${when(st.written)}`,
    dec ? `${dec.status === 'withdrawn' ? 'Decision withdrawn:' : 'Adopted as'} <a href="#/decisions/${dec.id}">${rich(dec.title)}</a>` : st.status === 'adopted' && 'Adopted',
    st.status === 'aside' && `Set aside${st.asideAt ? ' ' + fmtShort(st.asideAt) : ''}${st.aside ? ': ' + rich(st.aside) : ''}`,
    st.status === 'read' && `Read${st.readAt ? ' ' + fmtShort(st.readAt) : ''}`].filter(Boolean);
  const practice = st.practice && st.demo;
  const practiceActions = practice ? studyActions(st) : '';
  const demo = st.demo && `<section class="panel study-sec${practice ? ' practice-card' : ''}" id="study-try" aria-labelledby="h-try">${cardHead('Try it', '', 'h-try')}<iframe class="demo-frame" title="Try it: ${esc(bare(st.question))}" sandbox="allow-scripts" referrerpolicy="no-referrer" src="/api/demo/${encodeURIComponent(st.slug)}"></iframe>${practiceActions ? `<div class="rec-act">${practiceActions}</div>` : ''}</section>`;
  const parts = [practice && demo, !practice && recPanel(st), optionsPanel(st), criteriaPanel(st), walkPanel(st), evidencePanel(st), !practice && demo,
    st.changes.length && `<section class="panel study-sec" id="study-changes" aria-labelledby="h-chg">${cardHead('What changes', '', 'h-chg')}<ul class="list">${st.changes.map(([k, part, what]) => `<li><span class="kind">${k}</span> <strong>${rich(part)}</strong><p class="small soft">${rich(what)}</p></li>`).join('')}</ul></section>`].filter(Boolean);
  // Setting aside an adopted study is rare, so it sits quietly by the title; a ready one's sits beside Adopt.
  const side = st.status === 'draft' ? studyChip(st) : st.status === 'adopted' && UI.studyAside !== st.slug ? `<button class="btn quiet" type="button" data-study-aside="${st.slug}">Set aside</button>` : '';
  return `<div class="page"><a class="crumb" href="#/studies">${icon('back')}Studies</a><div class="head"><div><h1>${rich(st.question)}</h1>${meta.length ? `<p class="meta" id="study-state" tabindex="-1" style="margin-top:8px">${meta.map(x => `<span>${x}</span>`).join('')}</p>` : ''}</div>${side}</div>
  ${parts.length ? `<div class="stack${practice ? ' practice-stack' : ''}">${parts.join('')}</div>` : st.status === 'draft' ? '' : emptyCard(`Nothing in this study yet.`)}</div>`;
}
/* The top of the page, always shown: the recommendation and how sure, what it costs you, how to undo it, what would
   change it; beside it what decided it and the strongest point against; then the one action. */
const signsList = xs => xs.length > 1 ? `<ul>${xs.map(x => `<li>${rich(x)}</li>`).join('')}</ul>` : rich(xs[0]);
function recPanel(st){
  const rec = st.options.find(o => o.rec), crit = st.criteria.find(c => c.id === st.decidedBy), chosen = st.options.find(o => o.id === st.adopted);
  // A later decision replaced what was adopted here: the top says so, never the recommendation as if nothing happened.
  const dec = st.decision && D.decisions.find(d => d.id === st.decision);
  if (dec && dec.status === 'replaced') { const by = dec.replacedBy.map(id => D.decisions.find(d => d.id === id)).filter(Boolean), act = studyActions(st, rec);
    return `<section class="panel rec solo" aria-label="Replaced"><div class="rec-main"><p class="rec-short">Replaced by a later decision${by.length ? `: ${by.map(x => `<a href="#/decisions/${x.id}">${rich(x.title)}</a>`).join(', ')}` : ''}</p></div>
      ${act ? `<div class="rec-act">${act}</div>` : ''}</section>`; }
  // The owner adopted another option: the panel is about their choice, in its own rows, with the recommendation beside it.
  if (chosen && chosen !== rec) {
    const rows = [chosen.rows.risk && ['What could go wrong', rich(chosen.rows.risk)], chosen.rows.undo && ['Undo', rich(chosen.rows.undo)],
      chosen.revisit.length && ['Would change if', signsList(chosen.revisit)]].filter(Boolean);
    const side = rec && `<h3>Your agent recommended</h3><p>${esc(st.short || rec.name)}</p>`, act = studyActions(st, rec);
    return `<section class="panel rec${side ? '' : ' solo'}" aria-label="Your choice"><div class="rec-main">${chosen.rows.get ? `<p class="rec-short">${rich(chosen.rows.get)}</p>` : ''}
      ${rows.length ? `<dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>` : ''}</div>${side ? `<div class="rec-side">${side}</div>` : ''}
      ${act ? `<div class="rec-act">${act}</div>` : ''}</section>`;
  }
  const act = studyActions(st, rec), adopting = act.includes('data-study-adopt');
  const rows = [st.confidence && ['How sure', `<strong>${CONFIDENCE[st.confidence] || esc(st.confidence)}.</strong> ${rich(st.confidenceWhy)}`],
    st.giveUp && !adopting && ['You give up', rich(st.giveUp)],   // beside Adopt it reads "You accept: …"
    st.undo && ['Undo', `<strong>${esc(st.undo)}.</strong> ${rich(st.undoHow)}`],
    st.revisit.length && ['Would change if', signsList(st.revisit)]].filter(Boolean);
  const side = [crit && `<h3>What decided it</h3><p>${rich(crit.title)}</p>`,
    st.against && `<h3>Strongest point against</h3><p>${rich(st.against)}</p>`].filter(Boolean).join('');
  const how = st.strength === 'depends' ? `<p class="how t-warn">Depends on what matters more to you${st.turnsOn ? `: ${rich(st.turnsOn)}` : ''}</p>` : '';
  // One quiet line says how sure and how easy to undo; the reasons and what would change it open on demand.
  const gist = [st.confidence && `${CONFIDENCE[st.confidence] || esc(st.confidence)} confidence`, st.undo && esc(st.undo)].filter(Boolean).join(' · ');
  // A study that waits with nothing to recommend yet has only its action row: no empty box above it.
  const main = (st.short ? `<p class="rec-short">${rich(st.short)}</p>` : '') + how + (gist ? `<p class="rec-gist">${gist}</p>` : '')
    + (rows.length ? `<details class="more" data-keep="why:${st.slug}" ${UI.openGroups['why:' + st.slug] ? 'open' : ''}><summary>Why, and what would change it</summary><dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl></details>` : '');
  if (!main && !side && !act) return '';
  return `<section class="panel rec${side ? '' : ' solo'}" aria-label="${st.explain ? 'In short' : 'Recommendation'}">${main || side ? `<div class="rec-main">${main}</div>` : ''}${side ? `<div class="rec-side">${side}</div>` : ''}
    ${act ? `<div class="rec-act">${act}</div>` : ''}</section>`;
}
function studyActions(st, rec){
  const open = ['ready', 'adopted'].includes(st.status);
  if (open && UI.studyAside === st.slug) return asideForm(st);
  if (st.status !== 'ready') return '';
  const aside = `<button class="btn quiet" type="button" data-study-aside="${st.slug}">Set aside</button>`;
  if (st.explain) return `<button class="btn primary" type="button" data-study-read="${st.slug}">Mark read</button>${aside}`;
  // `waiting:` is the agent's phrase for what's missing ("the price list from the supplier"), so it gets a lead-in.
  const wait = st.blockers.length ? st.blockers.map(esc) : st.waiting ? [`Waiting for: ${rich(st.waiting)}`] : [];
  const q = st.dependsOn.map(id => D.features.flatMap(x => x.questions || []).find(x => x.id === id)).find(x => x && x.status === 'open');
  const waits = wait.length ? `<div class="waits">${wait.map(w => `<p>${icon('alert')}<span>${w}</span></p>`).join('')}${q ? `<p><a href="#/needs/${q.id}">Go to the question</a></p>` : ''}</div>` : '';
  if (st.blockers.length || !rec) return waits + aside;
  return `${waits}<button class="btn${UI.studyPick[st.slug] ? '' : ' primary'}" type="button" data-study-adopt="${st.slug}" data-option="${rec.id}" aria-describedby="accept-${st.slug}" aria-label="Adopt ${esc(bare(rec.name))}">Adopt</button>
    <span class="accept" id="accept-${st.slug}">You accept: ${rich(rec.givesUp)}${researchedNote(st)}</span>${aside}`;
}
// Setting a study aside asks why; an adopted one also asks what happens to its decision (studies.md §5).
function asideForm(st){
  const dec = st.status === 'adopted' && D.decisions.find(d => d.id === st.decision);
  return `<form id="study-aside" data-study="${st.slug}" class="aside-form"><label class="lbl" for="aside-why">Why set it aside?</label><input type="text" id="aside-why" placeholder="e.g. Not needed until next year">
    ${st.status === 'adopted' ? `<fieldset><legend class="lbl">${dec ? `The decision “${rich(dec.title)}”` : 'Its decision'}</legend><div class="opts">
      <label class="opt"><input type="radio" name="decision" value="keep"><span><b>Keep it</b><span class="c">It stays in force.</span></span></label>
      <label class="opt"><input type="radio" name="decision" value="withdraw"><span><b>Withdraw it</b><span class="c">Plans built on it are flagged for you to check.</span></span></label></div></fieldset>` : ''}
    <div class="actions" style="margin-top:12px"><button class="btn primary" type="submit">Set aside</button><button class="btn quiet" type="button" data-aside-cancel="${st.slug}">Cancel</button></div></form>`;
}
/* Options side by side in fixed rows; on a phone each row lists every option, so the same row compares at a glance.
   Every option looks alike: the recommendation is stated once, at the top. */
function optionsPanel(st){
  const shown = st.options.filter(o => !o.ruledOut), out = st.options.filter(o => o.ruledOut);
  if (!shown.length && !out.length) return '';
  const rec = shown.find(o => o.rec), rows = Object.keys(ROW_LABEL).filter(k => shown.some(o => o.rows[k])), cited = shown.some(o => o.evidence.length);
  // Waiting for evidence the agent couldn't get, the study offers no option to adopt; waiting on the owner's priority
  // (`strength: depends`), choosing an option is what it waits for.
  const waitsForEvidence = st.waiting && st.strength !== 'depends';
  const can = st.status === 'ready' && !st.blockers.length && !waitsForEvidence ? shown.filter(o => st.adoptable.includes(o.id) && o !== rec) : [];
  const pick = can.find(o => o.id === UI.studyPick[st.slug]), sel = o => o === pick ? ' class="sel"' : '';
  const choose = shown.some(o => o.chooseIf) ? `<tr><th scope="row">Choose this if</th>${shown.map(o => `<td data-label="${esc(bare(o.name))}"${sel(o)}>${o.chooseIf ? rich(o.chooseIf) : '<span class="muted">Not stated</span>'}</td>`).join('')}</tr>` : '';
  const evCell = o => o.evidence.map(id => st.evidence.find(e => e.id === id)).filter(Boolean).map(e => action(evLabel(e), { cls: 'ref', attrs: `data-jump="ev-${esc(e.id)}"` })).join('<br>') || '<span class="muted">None cited</span>';
  const table = shown.length ? `<div class="cmpwrap"><table class="cmp"><thead><tr><td></td>${shown.map(o => `<th scope="col"${sel(o)}>${rich(o.name)}</th>`).join('')}</tr></thead><tbody>
    ${choose}${rows.map(k => `<tr><th scope="row">${ROW_LABEL[k]}</th>${shown.map(o => `<td data-label="${esc(bare(o.name))}"${sel(o)}>${o.rows[k] ? rich(o.rows[k]) : '<span class="muted">Not stated</span>'}</td>`).join('')}</tr>`).join('')}
    ${cited ? `<tr><th scope="row">Evidence</th>${shown.map(o => `<td data-label="${esc(bare(o.name))}"${sel(o)}>${evCell(o)}</td>`).join('')}</tr>` : ''}</tbody>
    ${can.length ? `<tfoot><tr><td></td>${shown.map(o => `<td${can.includes(o) ? ` data-label="${esc(bare(o.name))}"` : ''}${sel(o)}>${can.includes(o) ? `<button class="btn small" type="button" data-study-pick="${st.slug}:${o.id}" aria-pressed="${o === pick}" aria-label="Adopt ${esc(bare(o.name))}${rec ? ' instead' : ''}">Adopt</button>` : ''}</td>`).join('')}</tr></tfoot>` : ''}</table></div>` : '';
  const confirm = pick ? `<div class="pick" role="group" aria-label="Adopt ${esc(bare(pick.name))}"><p><strong>Adopt ${rich(pick.name)}?</strong> You accept: ${rich(pick.givesUp)}${researchedNote(st)}</p>
    <div class="actions"><button class="btn primary" type="button" data-study-adopt="${st.slug}" data-option="${pick.id}" aria-label="Adopt ${esc(bare(pick.name))}">Adopt</button><button class="btn quiet" type="button" data-study-pick="${st.slug}:">Cancel</button></div></div>` : '';
  return `<section class="panel study-sec" id="study-options" aria-labelledby="h-opts">${cardHead('Options', '', 'h-opts')}${table}${confirm}
    ${out.length ? `<p class="ruled small soft">Ruled out early: ${out.map(o => `<strong>${rich(o.name)}</strong> (${rich(o.ruledOut)})`).join('; ')}</p>` : ''}</section>`;
}
function criteriaPanel(st){
  if (!st.criteria.length) return '';
  const from = s => { if (s.kind === 'agent') return '<span class="t-warn">Agent assumption</span>';
    if (s.kind === 'brief') return `Project guide: ${rich(s.text)}`;
    if (s.kind === 'rule') return `House rule: <a href="#/decisions/preferences">${rich(s.text)}</a>`;
    if (s.kind === 'decision') return `Decision: <a href="#/decisions/${s.ref}">${rich(s.text)}</a>`;
    if (s.kind === 'note') return `What was said: ${rich(s.text)}`;
    const f = s.kind === 'req' && featOfId(s.ref);
    return f ? `Requirement: <a class="tl" href="#/features/${f.slug}/req/${s.ref}">${rich(s.text)}</a>` : rich(s.text); };
  return `<section class="panel study-sec" id="study-criteria" aria-labelledby="h-crit">${cardHead('What matters here', '', 'h-crit')}<ul class="list">
    ${st.criteria.map(c => `<li><span style="font-weight:600">${rich(c.title)}</span>${c.must ? ' <span class="small muted">· a must</span>' : ''}<p class="small soft">${from(c.source)}</p></li>`).join('')}</ul></section>`;
}
/* Every step title is listed; one step shows at a time with its picture, or all of them with Show all steps. A picture
   from the study's figures sits in its step, so on a phone it stays with the step's words. The walkthrough describes
   the recommendation, so once the owner adopted another option it says so. */
function walkPanel(st){
  if (!st.steps.length) return '';
  const rec = st.options.find(o => o.rec), title = st.adopted && rec && st.adopted !== rec.id ? 'How the recommendation would have worked'
    : st.explain || ['adopted', 'read'].includes(st.status) ? 'How it works' : 'How it would work';
  const slug = st.slug, all = !!UI.studyAll[slug], i = Math.max(0, Math.min(UI.studyStep[slug] || 0, st.steps.length - 1)), phone = matchMedia('(max-width: 700px)').matches;
  const picture = s => { if (s && s.image) return '';
    const fl = (s && s.flowId && D.flows.find(x => x.id === s.flowId)) || st.flow; if (!fl) return '';
    const hi = s && fl.id === s.flowId ? s.flowStep : null;
    return hi != null ? `<p class="small soft flowline">Step ${hi + 1} of <a class="tl" href="#/map/flows/${fl.id}">“${rich(fl.title)}”</a> · in ${esc(laneName(fl, fl.steps[hi].c))}</p>` : ''; };
  const body = (n, ask = true) => { const s = st.steps[n], qa = st.qa.filter(x => x.step === n + 1);
    return `<div class="stepbody"><h3><span class="stepn">${n + 1}</span>${rich(s.title)}</h3>${s.image ? `<img class="stepfig" src="${esc(s.image)}" alt="${esc(bare(s.title))}">` : ''}<p>${rich(s.text)}</p>
      ${s.tech ? technicalDetail(`<p class="soft">${rich(s.tech)}</p>`) : ''}
      ${qa.map(x => `<div class="qa"><p class="small"><strong>You asked:</strong> ${rich(x.q)}</p><p class="small soft">${x.a ? rich(x.a) : 'Waiting for agent'}</p></div>`).join('')}
      ${ask ? `<form id="study-ask-${n + 1}" data-study-ask="${slug}" data-step="${n + 1}" class="actions"><label class="sr" for="sq-${n + 1}">Ask about step ${n + 1}</label><input type="text" id="sq-${n + 1}" placeholder="Ask about this step"><button class="btn" type="submit">Ask</button></form>` : ''}</div>`; };
  return `<section class="panel study-sec" id="study-walkthrough" aria-labelledby="h-walk"><div class="panel-h"><h2 id="h-walk">${title}</h2>
    ${st.steps.length > 1 ? action(all ? 'Show one' : 'Show all', { aria: all ? 'Show one step at a time' : 'Show all steps', attrs: `data-steps-all="${slug}"` }) : ''}</div>
    ${all ? `<div>${st.steps.map((s, n) => picture(s) + body(n, false)).join('')}</div>`
      : `${picture(st.steps[i])}<div class="walk"><ol class="steplist">${st.steps.map((s, n) => `<li><button type="button" data-study-step="${slug}:${n}" ${n === i ? 'aria-current="step"' : ''}><span class="stepn">${n + 1}</span><span>${rich(s.title)}</span></button></li>`).join('')}</ol>${body(i)}</div>`}</section>`;
}
function evidencePanel(st){
  if (!st.evidence.length && !st.notResearched) return '';
  const item = e => { const [g, t] = EVSTYLE[e.strength] || EVSTYLE.reasoning;
    const where = e.url ? `<a href="${esc(e.url)}" target="_blank" rel="noreferrer">${esc(e.source || hostOf(e.url))}</a>` : e.log ? `<a href="#/activity/${e.log}">The experiment</a>` : /^[\w.-]+(\/[\w.-]+)+$/.test(e.source || '') ? `<span class="mono">${esc(e.source)}</span>` : esc(e.source);  // a file path reads as a name
    return `<li id="ev-${esc(e.id)}"><p class="proofline" style="margin:0"><span class="t-${t}">${glyph(g)}</span><span>${rich(e.claim)}<span class="small soft evsource">${evLabel(e)}${where ? ' · ' + where : ''}</span>${e.detail ? `<span class="small soft evsource">${rich(e.detail)}</span>` : ''}</span></p></li>`; };
  const foot = [REACH[st.reach], st.notResearched && `<strong>What wasn’t researched:</strong> ${rich(st.notResearched)}`].filter(Boolean);
  return `<section class="panel study-sec" id="study-evidence" aria-labelledby="h-ev">${cardHead('Evidence', '', 'h-ev')}${st.evidence.length ? `<ul class="list">${st.evidence.map(item).join('')}</ul>` : ''}
    ${foot.length ? `<div class="evfoot small soft">${foot.map(x => `<p>${x}</p>`).join('')}</div>` : ''}</section>`;
}
