// Needs you.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* `grouped`: the row sits under a heading that already says what to do ("Try these"). */
function needRow(it, grouped){
  // Not now names its row for screen readers: a list of them is otherwise "Not now, Not now".
  const blk = blocks(it), defer = t => it.kind === 'workflow' ? ` ${action('Not now', { attrs: `data-wf-notnow="${it.wf.id}" aria-label="Not now: ${plainOf(t)}"` })}`
    : !blk && ['try','trygroup','learned','reasons','flow','flows','proc','procs','read','playbook'].includes(it.kind) ? ` ${action('Not now', { attrs: `data-defer="${needKey(it)}" aria-label="Not now: ${plainOf(t)}"` })}` : '';
  // A "·" stays at the end of the line before it, so a wrapped line never starts with one. Not now sits at the row's end.
  const row = (ic, href, title, why) => { const note = [why, waitText(needSince(it)).replace(/^ · /, '')].filter(Boolean).join(' · ').replace(/ · /g, '\u00a0· ');
    return `<li data-need="${it.kind}" data-card="${esc(needKey(it))}"><div class="need">${icon(ic)}<div><a class="rowlink" href="${href}"><span class="t">${title}</span></a>${note ? `<p class="why">${note}</p>` : ''}</div>${defer(title) ? `<span class="need-act">${defer(title).trim()}</span>` : ''}</div></li>`; };
  if (it.kind !== 'ack') { const [ic, href, title, why] = needParts(it, grouped); return row(ic, href, title, why); }
  { const all = UI.acksAll || it.list.length <= 3, shown = all ? it.list : it.list.slice(0, 3);
    const more = [shown.length > 1 && `<button class="btn small" type="button" data-ackall="${shown.map(x => esc(x.id)).join(' ')}" aria-label="All ${shown.length} correct">All correct</button>`,
      !all && action('Show more', { aria: `Show ${it.list.length - shown.length} more`, attrs: 'data-ackmore="1"' })].filter(Boolean).join('');
    const answer = x => `<span class="actions">${UI.ackConfirm === x.id
      ? `<span class="small">${rich(withdrawQuestion(x))}</span>${action(x.kind.startsWith('workflow-') ? 'Take back' : 'Withdraw', { attrs: `data-ackno-sure="${esc(x.id)}"` })}<button class="btn quiet small" type="button" data-ackno-cancel="1">Cancel</button>`
      : `<span class="pair"><button class="btn small" type="button" data-ackyes="${esc(x.id)}" aria-label="Right: ${esc(bare(x.text))}">Right</button><button class="btn small" type="button" data-ackno="${esc(x.id)}" aria-label="Not right: ${esc(bare(x.text))}">Not right</button></span>`}</span>`;
    // One reply often settles several things at once: its words show once, with what it settled under them.
    const groups = []; shown.forEach(x => { const k = x.quote ? [x.who, x.quote, x.how].join('\n') : x.id, g = groups.find(y => y.k === k); if (g) g.xs.push(x); else groups.push({k, xs:[x]}); });
    const said = x => `in ${x.who === 'You' ? 'your' : x.who + '’s'} words`;
    // One reply that settled several things of one kind ("You confirmed what LAE learned: …") says the kind once,
    // above its items, so each row names only what it settled.
    const ackGroup = (x, rest) => { const all = [x, ...rest], lead = y => `${y.who} ${y.text.split(': ')[0]}`;
      const same = all.every(y => y.text.includes(': ') && lead(y) === lead(x)), row = y => same ? y.text.slice(y.text.indexOf(': ') + 2) : `${y.who} ${y.text}`;
      return `<div class="ackgroup"><p>${cap(said(x))} <span class="small muted">(${esc(x.how)})</span>: “${rich(x.quote)}”</p>${same ? `<p class="small soft">${esc(lead(x))}:</p>` : ''}${all.map(y => `<div class="ackrow"><span>${rich(row(y))}</span>${answer(y)}</div>`).join('')}</div>`; };
    return `<li data-need="ack" data-card="ack:"><div class="need">${icon('check')}<div><span class="t">Check what your agent recorded for you</span>
    ${groups.map(({xs:[x, ...rest]}) => !rest.length
      ? `<div class="ackrow"><span>${esc(x.who)} ${rich(x.text)}${x.quote ? `, ${said(x)}: “${rich(x.quote)}”` : ''} <span class="small muted">(${esc(x.how)})</span></span>${answer(x)}</div>`
      : ackGroup(x, rest)).join('')}
    ${more ? `<div class="actions" style="margin-top:10px;gap:8px 16px">${more}</div>` : ''}</div></div></li>`; }
}
/* What a card is: its icon, where it leads, its title and its one quiet line (the ack card, a list of its own, has
   none). Home's next step and the Needs you rows both read it. */
function needParts(it, grouped){
  if (it.kind === 'ack') return ['check', '#/needs', 'Check what your agent recorded for you', plural(it.list.length, 'thing')];
  if (it.kind === 'question') { const q = it.q; return ['q', `#/needs/${q.id}`, rich(q.text), rich(it.f.title)]; }
  if (it.kind === 'plan') return ['plan', `#/plans/${it.p.key}`, `Approve: ${rich(it.p.title)}`, it.p.costShort ? `Cost: ${rich(it.p.costShort)}` : esc(feat(it.p.feature)?.title || it.p.scope || '')];
  if (it.kind === 'workflow') return ['workflow', `#/workflows/${it.wf.id}`, `${it.wf.installed ? 'Your agent suggests a change to a workflow' : 'Your agent suggests a workflow'}: ${rich(it.wf.title)}`, wfNeedWhy(it.wf)];
  if (it.kind === 'study') { const rec = it.st.options.find(o => o.rec); return ['study', `#/studies/${it.st.slug}`, `Review: ${rich(it.st.question)}`, it.st.blockers.length ? 'Can’t be adopted yet' : rec ? `Recommends: ${rich(rec.name)}` : 'No recommendation yet']; }
  if (it.kind === 'read') return ['study', `#/studies/${it.st.slug}`, `Read: ${rich(it.st.question)}`, ''];
  if (it.kind === 'decision') return ['decision', `#/decisions/${it.d.id}`, `Your agent recommends: ${rich(it.d.title)}`, rich(it.d.forYou || it.d.summary)];
  if (it.kind === 'flows') return ['map', `#/map/flows/${it.list[0].id}`, `Check ${it.list.length} step-by-step diagrams`, it.list.map(fl => rich(fl.title)).join(' · ')];
  if (it.kind === 'flow') return ['map', `#/map/flows/${it.fl.id}`, `Approve the steps: ${rich(it.fl.title)}`, `How it works step by step (version ${it.fl.draft.v}), separate from the plan${it.fl.draft.note ? ' · ' + rich(it.fl.draft.note) : ''}`];
  if (it.kind === 'procs') return ['workflow', '#/workflows', `Check ${it.list.length} documented procedures`, it.list.map(fl => rich(fl.title)).join(' · ')];
  if (it.kind === 'proc') return ['workflow', `#/workflows/${it.fl.id}`, `Approve the steps: ${rich(it.fl.title)}`, `Documented procedure, version ${it.fl.draft.v}${it.fl.draft.note ? ' · ' + rich(it.fl.draft.note) : ''}`];
  if (it.kind === 'agree') return ['feature', `#/features/${it.f.slug}/versions`, `Agree: ${rich(it.f.title)}, draft version ${it.f.nextVersion}`, rich(it.f.draftChanges)];
  if (it.kind === 'retry') return ['try', `#/features/${it.r.feature.slug}/req/${it.r.id}`, `Try again: ${rich(it.r.text)}`, 'Fixed after your report'];
  if (it.kind === 'try') return ['try', `#/features/${it.r.feature.slug}/req/${it.r.id}`, `${grouped ? '' : 'Try it: '}${rich(it.r.text)}`, `${ST[delivery(it.r)].label} · nobody has tried it yet`];
  if (it.kind === 'trygroup') return ['try', `#/features/${it.f.slug}/reqs/try`, `Try ${it.n} things in ${rich(it.f.title)}`, 'Checked by your agent'];
  if (it.kind === 'blocked') return ['alert', `#/features/${it.r.feature.slug}/req/${it.r.id}`, `Only you can unblock: ${rich(it.r.text)}`, rich(it.r.blockedBy)];
  if (it.kind === 'client') return ['note', '#/needs/client', `${plural(it.qs.length,'question')} for ${esc(D.project.client)}`, `Copy ${it.qs.length > 1 ? 'them' : 'it'} into a message to ${esc(D.project.client)}, then record the ${it.qs.length > 1 ? 'answers' : 'answer'} here`];
  if (it.kind === 'playbook') return ['guide', '#/guide/playbook', `${plural(it.n, 'suggested change')} to how your agent works`, ''];
  if (it.kind === 'learned') return ['guide', '#/guide/learned', `Check ${plural(it.n,'thing')} LAE learned about your project`, ''];
  return ['decision', '#/decisions/review', `${plural(it.n,'decision')} without a reason`, ''];
}
// The one word for doing a card, on Home's next step: what the owner does there.
const NEED_VERB = {question:'Answer', client:'Open', plan:'Review', agree:'Review', study:'Review', workflow:'Review', decision:'Review', flow:'Review', proc:'Review',
  read:'Read', retry:'Try it', try:'Try it', trygroup:'Try them', blocked:'Unblock', flows:'Check', procs:'Check', ack:'Check', learned:'Check', playbook:'Review', reasons:'Add reasons'};
// Saying a recorded agreement or approval wasn't given withdraws that version, so the page asks first.
function withdrawQuestion(x){
  if (x.kind === 'workflow-approve' || x.kind === 'workflow-install') {
    const [id, v] = x.ref.split('@v'), w = wfOf(id), name = w?.title || id;
    if (x.kind === 'workflow-install') return `Take back the installation of ${name}, version ${v}? Its approval stays.`;
    return `Take back your approval of ${name}, version ${v}?${w?.installed?.version === +v ? ' LAE will also try to undo that installation.' : ''}`;
  }
  const [key, kind, n] = (x.ref || '').split(':'), f = D.features.find(y => y.key === key), p = D.plans.find(y => y.key === key), fl = D.flows.find(y => y.id === key);
  if (kind === 'spec') return `Withdraw the agreement to ${f ? f.title : key}, version ${n}?`;
  return `Withdraw the approval of ${kind === 'plan' ? (p && p.feature ? `the plan for ${feat(p.feature).title}` : p ? p.title : key) : fl ? fl.title : key}, version ${n}?`;
}
/* `grouped`: the card sits under "Questions for you" or "Questions for Dana", which already say who it's for. */
function qCard({q, f}, need, compact, grouped, inFeature){
  if (compact && q.status === 'open' && !UI.openQ.has(q.id)) return `<article class="qcard qrow" id="${q.id}" ${need ? `data-need="question" data-card="question:${q.id}"` : ''}><button type="button" class="qtoggle" data-openq="${q.id}" aria-expanded="false"><span class="id">${esc(q.id)}</span><span class="t">${rich(q.text)}</span><span class="small muted">${rich(f.title)}</span>${icon('chev','i chev')}</button></article>`;
  const head = `<div class="qhead"><span class="id">${esc(q.id)}</span>${grouped ? '' : `<span class="kind">${q.for==='client' ? 'For ' + esc(D.project.client) : 'For you'}</span>`}<span class="small muted">${inFeature ? '' : rich(f.title)}${q.affects.length ? `${inFeature ? 'Affects' : ' · affects'} ${q.affects.map(reqLink).join(', ')}` : ''}</span></div><h3 style="font-size:16px">${rich(q.text)}</h3>`;
  if (q.status !== 'open') {
    const yours = q.via === 'self' || (q.by === 'owner' && q.forSlug !== 'owner');
    const label = q.status === 'kept-open' ? 'Kept open on purpose' : q.status === 'assumed' ? 'Assumed: your agent’s suggestion, nobody answered yet' : q.for === 'client' ? (yours ? `You answered for ${esc(D.project.client)}${q.via && q.via !== 'self' && q.via !== 'app' ? ` (${esc(q.via)})` : ''}` : `${esc(D.project.client)}’s answer (${esc(q.via)})`) : 'Your answer';
    const waiting = UI.answeredHere.has(q.id) ? '<br><span class="small soft">Waiting for agent</span>' : '';
    return `<article class="qcard" id="${q.id}">${head}<p class="done-note">${icon(q.status==='kept-open' ? 'q' : 'check')}<span><strong>${label}</strong>${q.answer ? `: ${rich(q.answer)}` : ''}${waiting}</span></p></article>`;
  }
  return `<article class="qcard" id="${q.id}" ${need ? `data-need="question" data-card="question:${q.id}"` : ''}>${head}
    ${q.conflictShown ? `<p class="note-amber" style="display:block;margin:10px 0" role="status">This changed since you opened it: ${rich(q.latest)}. Your answer is kept below; save again to use it.</p>` : ''}
    <form data-q="${q.id}" data-subject="${esc(JSON.stringify([q.forSlug, q.text, q.options]))}"><fieldset style="border:0;padding:0;margin:0"><legend class="sr">${q.for==='client' ? `${esc(D.project.client)}’s answer` : 'Your answer'}</legend>
      <div class="opts">${q.options.map(o => `<label class="opt"><input type="radio" name="a-${q.id}" value="${esc(o.v)}" ${o.rec && q.for !== 'client' ? 'checked' : ''}><span><b>${rich(o.v)}</b>${o.rec ? '<span class="small muted rec">· recommended</span>' : ''}<span class="c">${rich(o.c)}</span></span></label>`).join('')}
        <label class="opt"><input type="radio" name="a-${q.id}" value="__own"><span><b>Something else</b></span></label></div>
      <div class="own"><label class="lbl" for="own-${q.id}">Answer in your own words</label><input type="text" id="own-${q.id}" placeholder="e.g. 90 minutes, but never after 9 pm"></div></fieldset>
      <div class="actions" style="margin-top:12px"><button class="btn primary" type="submit" aria-label="${q.for==='client' ? `Save ${esc(D.project.client)}’s answer` : (q.options.find(o => o.rec) ? `Save: ${esc(bare(q.options.find(o => o.rec).v))}` : 'Save answer')}">Save</button>
      ${q.for==='client' ? iconButton('copy', `Copy as a message to ${esc(D.project.client)}`, `data-copy-q="${q.id}"`) : ''}
      <button class="btn quiet" type="button" data-keep-open="${q.id}">Keep open</button>
      ${q.for === 'client' ? `<span class="answered-by"><label class="lbl" for="via-${q.id}">Answered by</label><select id="via-${q.id}" name="via"><option value="self">You, for ${esc(D.project.client)}</option><option value="email">${esc(D.project.client)}, by email</option><option value="call">${esc(D.project.client)}, on a call</option><option value="message">${esc(D.project.client)}, by message</option><option value="in-person">${esc(D.project.client)}, in person</option></select></span>` : ''}</div>
    </form></article>`;
}
function vNeeds(){
  const n = needs(), answered = D.features.flatMap(f => (f.questions||[]).filter(q => q.status !== 'open' && UI.answeredHere.has(q.id)).map(q => ({q, f})));
  const of = (...k) => n.filter(i => k.includes(i.kind));
  const blocked = of('blocked'), own = of('question'), appr = of('plan','agree','study','workflow','decision'), tries = of('retry','try','trygroup'), client = of('client')[0], review = of('flow','flows','proc','procs','ack','playbook','learned','reasons','read');
  const optionalOnly = !(blocked.length || own.length || client || appr.length || tries.length);
  const panel = (id, title, items) => items.length ? `<section class="panel" aria-labelledby="${id}">${cardHead(title, '', id)}<ul class="list">${items.map(it => needRow(it, true)).join('')}</ul></section>` : '';
  // What blocks the work and what waits for your yes come first; reviews that only keep records right wait, folded,
  // at the end (open while one of them is in hand).
  const reviewsOpen = UI.acksAll || UI.ackConfirm || (UI.openGroups['needs:review'] ?? optionalOnly);
  const reviews = review.length ? `<details class="panel group" data-keep="needs:review" id="h-r-box" ${reviewsOpen ? 'open' : ''}><summary class="panel-h"><h2 id="h-r">Reviews when you have time ${countBadge(review.length, 'review')}</h2>${icon('chev','i chev')}</summary><ul class="list">${review.map(it => needRow(it, true)).join('')}</ul></details>` : '';
  return `<div class="page"><div class="head"><h1>Needs you</h1></div>
  ${!n.length && !answered.length && !UI.deferred.size ? emptyCard('Nothing needs you right now.') : ''}
  ${UI.deferred.size ? `<p class="small soft" style="margin:-8px 0 16px">${plural(UI.deferred.size, 'thing')} put off until the next release ${action('Show again', { attrs: 'data-undefer="1"' })}</p>` : ''}<div class="stack">
    ${panel('h-b', 'Waiting on you', blocked)}
    ${own.length ? `<section class="panel qgroup" aria-labelledby="h-q">${cardHead('Questions for you', '', 'h-q')}${own.map((x, i) => qCard(x, true, own.length > 3 && i >= 3, true)).join('')}</section>` : ''}
    ${client ? `<section class="panel qgroup" aria-labelledby="h-c" id="client" data-need="client" data-card="client:">${cardHead(`Questions for ${esc(D.project.client)}`, client.qs.length > 1 ? iconButton('copy', 'Copy all as one message', 'data-copy-client="1"') : '', 'h-c')}<p class="small soft qgroup-note">Ask them, then record their answers here.</p>${client.qs.map((x, i) => qCard(x, false, client.qs.length > 3 && i >= 3, true)).join('')}</section>` : ''}
    ${panel('h-p', 'Waiting for your go-ahead', appr)}
    ${panel('h-t', 'Try these', tries)}
    ${reviews}
    ${answered.length ? `<section class="panel qgroup" aria-labelledby="h-a">${cardHead('Answered · waiting for agent', '', 'h-a')}${answered.map(x => qCard(x)).join('')}</section>` : ''}
  </div></div>`;
}
