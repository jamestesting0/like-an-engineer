// Plans.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

// `f`: shown on its feature's page, which names it, so the plan's title ("Order a cake: how we'll build it") isn't repeated.
function planBody(p, top, f){
  const decs = (p.decisions||[]).map(id => D.decisions.find(d => d.id === id)).filter(Boolean);
  const risks = (D.guide?.health || []).filter(([, , next, detail]) => next === p.key && detail);
  // One version row says each fact once: which version, its state, and the action on it (web-app.md, Plans).
  // A change ready to approve heads its row as the next version, beside full-size buttons; there the button names the
  // version it withdraws.
  const ready = p.status === 'waiting';
  const withdraw = p.justApproved && p.justApproved === p.version ? `<button class="btn${ready ? '' : ' small'}" type="button" data-withdraw-plan="${p.key}" data-v="${p.version}" aria-label="Withdraw approval of version ${p.version}">Withdraw</button>` : '';
  const asked = (p.asked || []).map(t => `<p class="small" style="flex-basis:100%">You asked for changes: “${esc(t)}” <span class="soft">· Waiting for agent</span></p>`).join('');
  const ver = p.status === 'drafting'
    ? `<div class="verrow"><span>${p.changedSince ? `<strong>Version ${p.version}</strong> <span class="soft">· approved ${esc(p.approved)} · changed since; before you can approve the change, your agent still has to add ${esc(p.missing.join(', '))}</span>` : `<strong>Being written</strong> <span class="soft">· your agent still has to add ${esc(p.missing.join(', '))}</span>`}</span><span class="actions">${withdraw}${chip('Waiting for agent')}</span>${asked}</div>`
    : p.status === 'waiting'
    ? `<div class="verrow"><span><strong>Version ${p.next}</strong> <span class="soft">· ${p.changedSince ? `changed since version ${p.changedSince}, approved ${esc(p.approved)}` : `written ${esc(p.drafted)} by your agent`} · not approved yet${p.costShort ? ` · Cost: ${esc(p.costShort)}` : ''}</span></span><span class="actions">${withdraw}<button class="btn" type="button" data-changes="${p.key}">Request changes</button><button class="btn primary" type="button" data-approve="${p.key}" aria-label="Approve version ${p.next}">Approve</button></span>${asked}
       <form data-changes-form="${p.key}" hidden novalidate style="flex-basis:100%;max-width:640px"><label class="lbl" for="c-${p.key}">What should change?</label><textarea id="c-${p.key}" rows="3"></textarea><div class="actions" style="margin-top:10px"><button class="btn primary small" type="submit">Save request</button><span class="small soft">Approving instead discards this draft.</span></div></form></div>`
    : `<div class="verrow"><span><strong>Version ${p.version}</strong> <span class="soft">· approved ${esc(p.approved)}</span></span>${withdraw ? `<span class="actions">${withdraw}</span>` : ''}${asked}</div>`;
  // On the feature's own page the feature needs no naming; the Plans page links to it. A kind is muted text, not a pill.
  const kind = !top ? '' : p.system ? `<p class="kind">System plan · ${p.comp ? `<a href="${partHref(p.comp)}">${esc(p.scope)}</a>` : esc(p.scope)}</p>` : `<p class="kind">Feature plan · <a href="#/features/${p.feature}">${rich(feat(p.feature).title)}</a></p>`;
  return `<section class="panel">${ver}<div class="detail">
      ${kind}${top || f ? '' : `<h2 style="margin-top:0">${rich(p.title)}</h2>`}
      <section style="margin-top:8px;max-width:70ch">${richBlock(p.inShort || p.summary)}</section>
      ${risks.map(([, title, , detail]) => disclosure(rich(title), `<p class="small soft">${fileRefs(detail)}</p>`, 'more', JSON.stringify(['plan-risk', p.key, title]))).join('')}
      ${p.users.length ? `<section><h3>What will change for the people who use it</h3><ul style="margin:0;padding-left:18px">${p.users.map(u => `<li>${rich(u)}</li>`).join('')}</ul></section>` : ''}
      ${p.cost && !(p.status === 'waiting' && p.cost === p.costShort) ? `<section><h3>Cost</h3>${richBlock(p.cost)}</section>` : ''}
      <section><h3>Steps</h3><ol class="steps">${p.steps.map(s => { const [l,t] = stepStatus(s); return `<li><span><strong style="font-weight:600">${rich(s.title)}</strong><br><span class="small soft">${s.covers.length ? 'Covers ' + s.covers.map(reqLink).join(', ') : 'Preparation'}</span></span>${chip(l, t)}</li>`; }).join('')}</ol></section>
      ${decs.length ? `<section><h3>Decisions in this plan</h3><ul class="list flat">${decs.map(d => `<li><a class="rowlink" href="#/decisions/${d.id}"><span class="t">${rich(d.title)}</span>${d.status==='proposed' ? ` ${chip(esc(d.decided), 'warn')}` : ''}<p class="small soft">${rich(d.forYou)}</p></a></li>`).join('')}</ul></section>` : ''}
      ${p.risks.length ? `<section><h3>Risks and how they’re handled</h3><ul style="margin:0;padding-left:18px">${p.risks.map(r => `<li>${rich(r)}</li>`).join('')}</ul></section>` : ''}
    </div></section>`;
}
function vPlans(){
  if (!D.plans.length) return `<div class="page"><div class="head"><h1>Plans</h1></div>${emptyCard(`No plans yet. Your agent writes one, and asks for your go-ahead, before building anything bigger than a small fix.`)}</div>`;
  // A plan approved before and changed since is still being built as approved, so its progress is that version's; until
  // the change is ready to approve, it's filed by that version too.
  const steps = p => p.approvedSteps || p.steps, built = p => p.status === 'approved' || (p.status === 'drafting' && p.changedSince);
  const changed = p => !p.changedSince ? '' : p.status === 'drafting' ? ' · being changed' : ` · changed since version ${p.changedSince}`;
  const row = p => { const done = steps(p).filter(s => stepStatus(s)[0].startsWith('Done')).length; return `<li><a class="rowlink" href="#/plans/${p.key}"><div class="feat-row"><span><span class="t">${rich(p.title)}</span> <span class="id">${p.key}</span></span><span class="kind">${p.system ? 'System plan · ' + esc(p.scope) : rich(feat(p.feature).title)}</span><p class="small soft full">${rich(p.summary)} · ${done} of ${plural(steps(p).length,'step')} done${changed(p)}</p></div></a></li>`; };
  const groups = [['waiting','Waiting for you', p => p.status === 'waiting'],['drafting','Being written', p => p.status === 'drafting' && !p.changedSince],['progress','In progress', p => built(p) && steps(p).some(s => stepStatus(s)[0] !== 'Done and checked')],['done','Done', p => built(p) && steps(p).every(s => stepStatus(s)[0] === 'Done and checked')]];
  return `<div class="page"><div class="head"><h1>Plans</h1></div><div class="stack">${groups.map(([k, title, test]) => { const ps = D.plans.filter(test); if (!ps.length) return '';
    if (k === 'done' && ps.length > 5) return groupBox('plans:done', 'Done', countBadge(ps.length, 'plan'), `<ul class="list">${ps.map(row).join('')}</ul>`, true);
    const mk = 'plans:' + k + ':more', more = ps.length > 10 ? `<details class="group" data-keep="${mk}" ${UI.openGroups[mk] ? 'open' : ''}><summary class="panel-h"><span class="small">Show ${ps.length - 10} more</span>${icon('chev','i chev')}</summary><ul class="list">${ps.slice(10).map(row).join('')}</ul></details>` : '';
    return groupBox('plans:' + k, title, countBadge(ps.length, 'plan'), `<ul class="list">${ps.slice(0, 10).map(row).join('')}</ul>${more}`, false); }).join('')}</div></div>`;
}
function vPlan(key){ const p = D.plans.find(x => x.key === key); if (!p) return notFound(); return `<div class="page"><a class="crumb" href="#/plans">${icon('back')}Plans</a><div class="head"><h1>${rich(p.title)}</h1></div>${planBody(p, true)}</div>`; }
// A release records its place by name ("live"); the owner knows it by its address. Only the latest release is live.
const placeName = w => { const p = (D.settings.places || []).find(x => x.name === w); return p && p.url ? p.url : w === 'live' ? 'the live version' : w; };
const releaseWhere = l => `${D.live && D.live.log === l.id ? 'Live at' : 'Released to'} ${esc(placeName(l.release.where))}`;
