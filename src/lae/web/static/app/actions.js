// Actions the owner takes, document-wide listeners, and the first load.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== Actions ===== */
let toastTimer;
function dismissToast(){ const t = document.getElementById('toast'); t.classList.remove('show'); t.querySelector('.toast-undo')?.remove(); }
// A study's demonstration says how tall it is (server.py, DEMO_BASE); only its own frame is listened to, and only for a
// height, kept between a short frame and most of a screen.
addEventListener('message', e => {
  const f = document.querySelector('#study-try iframe'), h = e.data && e.data.laeDemoHeight;
  if (!f || e.source !== f.contentWindow || typeof h !== 'number' || !isFinite(h)) return;
  f.style.height = Math.round(Math.min(900, Math.max(120, h))) + 'px';
});
// `undo`: the action that takes the answer back, offered in the toast for a few seconds.
function toast(msg, undo){ const t = document.getElementById('toast'); t.textContent = msg; clearTimeout(toastTimer);
  if (undo) { const b = document.createElement('button'); b.type = 'button'; b.className = 'btn small toast-undo'; b.textContent = 'Undo'; b.onclick = () => { dismissToast(); act(undo, 'Undone'); }; t.append(' ', b); }
  t.classList.add('show'); toastTimer = setTimeout(dismissToast, undo ? 6000 : 2600); }
// What the owner says here (an answer, a confirmation, an approval) reaches the main project only when this branch is
// merged: the first such save on another branch asks first (web-app.md, Another branch), once a visit.
const SAID_HERE = new Set(['answer', 'self', 'confirm', 'problem', 'agree', 'approve-plan', 'approve-flow', 'ack', 'decision-accept',
  'workflow-approve', 'workflow-install', 'study-adopt', 'learn', 'feature-stage', 'takeback', 'withdraw-agree', 'withdraw-plan', 'withdraw-flow',
  'plan-changes', 'pref', 'playbook']);
function branchOk(){
  return new Promise(done => {
    const d = document.createElement('dialog'); d.className = 'bdialog';
    d.innerHTML = `<h2>You’re on branch <code>${esc(D.project.branch)}</code></h2><p>What you save here reaches the main project only when your agent merges this branch.</p>
      <div class="actions"><button class="btn primary" type="button" value="ok">Save here</button><button class="btn quiet" type="button" value="">Cancel</button></div>`;
    d.addEventListener('click', e => { const b = e.target.closest('button'); if (b) d.close(b.value); });
    d.addEventListener('close', () => { d.remove(); done(d.returnValue === 'ok'); });
    document.body.append(d); d.showModal();
  });
}
async function act(payload, okMsg, btn, quiet, undo){
  if (D.project.branch && SAID_HERE.has(payload.action) && UI.branchOk !== D.project.branch) {
    if (!await branchOk()) return false;
    UI.branchOk = D.project.branch;
  }
  // While a change is being saved the page says so (for screen readers, and for anything waiting on the result), and
  // the button that saves it says "Saving…" at once and takes no second click. `quiet`: the caller shows a refusal
  // beside the button instead of in a toast, so it shows once.
  const main = document.getElementById('main'); main.setAttribute('aria-busy', 'true');
  const isIncident = payload.action === 'incident', isIdea = payload.action === 'idea';
  const label = btn && btn.innerHTML;
  // The row the button acts on steps back at once, before the save returns; a refusal brings it back.
  const row = (btn && !btn.form && btn.closest('li, tr')) || null;
  if (row) row.classList.add('saving');
  if (btn) { dismissToast(); btn.disabled = true; btn.textContent = 'Saving…'; } else toast('Saving…');
  try {
    const res = await fetch('/api/act', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    const out = await res.json().catch(() => null);
    if (!out || res.status >= 500 || ((isIncident || isIdea) && res.ok && !out.record)) throw new Error('Save not confirmed');
    if (!res.ok || out.error) { row?.classList.remove('saving'); UI.lastError = out.error || 'Couldn’t save. Try again.'; if (res.status === 409 && !isIncident) await reload().catch(() => {}); if (!quiet) toast(UI.lastError); return false; }
    const form = isIncident ? document.getElementById('problem-form') : isIdea ? document.getElementById('idea-form') : btn && btn.form;
    if (isIdea) { UI.ideaAttempt = null; UI.ideaUncertain = false; if (!form) { delete UI.drafts['id:idea-form']; draftWarning(); } }
    // Approval and requesting a change are alternatives. On a successful approval,
    // retire only that plan’s draft, even if the owner navigated away during the save.
    // Mark any old form so the redraw cannot recreate it or leave a stale unload warning.
    if (payload.action === 'approve-plan') {
      delete UI.drafts['c:' + payload.key];
      for (const f of document.querySelectorAll('form[data-changes-form]'))
        if (f.dataset.changesForm === payload.key) f.dataset.saved = '1';
      draftWarning();
    }
    if (form) clearDraft(form);
    else if (isIncident) { delete UI.drafts['id:problem-form']; delete UI.shots['id:problem-form']; draftWarning(); }
    toast(okMsg || out.message || 'Saved', undo); if (btn) btn.textContent = 'Saved';
    if (isIncident) {
      UI.incidentUncertain = false;
      UI.savedIncident = out.record;
      UI.loadingSavedIncident = true;
      if (location.hash.startsWith('#/problem')) location.hash = `#/activity/${encodeURIComponent(out.record)}`;
      await reload(true).catch(() => toast('Saved. The page couldn’t refresh.'));
      UI.loadingSavedIncident = false;
      if (!D.log.some(l => l.id === out.record) && location.hash === `#/activity/${out.record}`) render(true);
      return true;
    }
    try { await reload(); }
    catch { row?.classList.remove('saving'); toast('Saved. The page couldn’t refresh.', undo); }
    return true;
  } catch {
    row?.classList.remove('saving');
    if (isIncident) { UI.incidentUncertain = true; render(true); return false; }
    if (isIdea) { UI.ideaUncertain = true; render(true); return false; }
    // A lost response looks just like a request that never reached the server. Never claim the change was rejected.
    UI.lastError = 'Save not confirmed. Check the latest records before trying again.';
    if (!quiet) toast(UI.lastError); return false;
  }
  finally { main.removeAttribute('aria-busy'); if (btn && btn.isConnected) { btn.disabled = false; btn.innerHTML = label; } }
}
// "All correct" on what your agent recorded: each statement is checked on its own, as the server records them, and
// the page reloads once at the end. The first one that can't be saved stops the rest and says why.
async function ackAll(ids){
  const main = document.getElementById('main'); main.setAttribute('aria-busy', 'true');
  try {
    for (const id of ids) {
      const res = await fetch('/api/act', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'ack', id})});
      const out = await res.json().catch(() => ({error:'LAE sent something unexpected. Reload the page.'}));
      if (!res.ok || out.error) { await reload(); toast(out.error || 'Couldn’t save. Try again.'); return; }
    }
    await reload(); toast(`Marked ${ids.length} as correct`);
  } catch { toast('Not all responses were confirmed. Check which statements are still waiting.'); }
  finally { main.removeAttribute('aria-busy'); }
}
const download = url => { location.href = url; };

// The button that asked to copy shows a check for a moment once it has.
let copyBtn = null;
const copied = b => { const u = b?.isConnected && b.querySelector('use'); if (!u || b.classList.contains('done')) return; const was = u.getAttribute('href'); u.setAttribute('href', '#i-check'); b.classList.add('done'); setTimeout(() => { u.setAttribute('href', was); b.classList.remove('done'); }, 1600); };
async function copy(text, msg, button = copyBtn){ try { await navigator.clipboard.writeText(text); toast(msg); copied(button); return true; } catch { toast('Couldn’t copy. Your browser blocked the clipboard.'); return false; } }
// A file built from text the page already holds, so what's saved is exactly what's shown.
function saveFile(text, name, mime='text/html'){ const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type:mime})); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000); }
document.addEventListener('click', e => {
  if (e.target.closest('[data-read-retry]')) { retryRead(); return; }
  const fromPart = e.target.closest('#compdetail a[href^="#/"]');
  if (fromPart && location.hash.startsWith('#/map/') && !(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0))
    UI.partBack = {from:location.hash, to:fromPart.getAttribute('href'), y:scrollY, wide:innerWidth};
  const mapLink = e.target.closest('a[data-open-map]');
  if (mapLink && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
    UI.mapView = 'canvas'; (UI.mapViewAt ||= {}).root = 'canvas'; setMenu(false);
  }
  if (UI.savingIdea && e.target.closest('#idea-form [data-discard]')) { e.preventDefault(); return; }
  if (e.target.closest('#idea-form [data-discard]') && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) { UI.ideaAttempt = null; UI.ideaUncertain = false; }
  const cancel = e.target.closest('[data-discard], [data-aside-cancel], [data-dec-not-cancel], [data-learn-note-cancel], form [data-fmenu]');
  if (cancel && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) clearDraft(cancel.closest('form'));
  if (e.target.closest('[data-check-idea]')) reload(true).catch(() => toast('Couldn’t refresh Features.'));
  if (e.target.closest('[data-check-incident]')) reload(true).catch(() => toast('Couldn’t refresh History.'));
  const t = e.target.closest('button, g.wstep, li[data-wstep], [data-fstep][tabindex], [data-flowview], [data-mapview]'); if (!t) return;
  // A flow's step is selected by a click anywhere on it but its links and its technical detail.
  if (t.dataset.fstep) { if (!e.target.closest('a, details')) pickFlowStep(t); return; }
  if (t.dataset.flowview) { e.preventDefault(); setFlowView(t.dataset.flowview); return; }
  // On a phone the guide shows one section at a time: its list picks which.
  if (t.dataset.guideSec && matchMedia('(max-width: 760px)').matches) { UI.guideSec = t.dataset.guideSec; document.getElementById('gsecpop')?.hidePopover?.(); location.hash = '#/guide/' + t.dataset.guideSec; return; }
  if (t.dataset.jump) {
    // A clicked section is a shareable destination. Passive scrolling is not a new navigation.
    if (t.dataset.guideSec) {
      history.replaceState(null, '', '#/guide/' + t.dataset.guideSec);
      lastHash = location.hash;
    }
    guideJumped = t.dataset.jump;
    document.getElementById(t.dataset.jump)?.scrollIntoView({block:'start'});
    markGuideSection();
    return;
  }
  if (t.dataset.studyStep) { const [sl, n] = t.dataset.studyStep.split(':'); UI.studyStep[sl] = +n; studyKeep(); render(true); document.querySelector(`[data-study-step="${sl}:${n}"]`)?.focus(); return; }
  if (t.dataset.stepsAll) { const sl = t.dataset.stepsAll; UI.studyAll[sl] = !UI.studyAll[sl]; studyKeep(); render(true); document.querySelector(`[data-steps-all="${sl}"]`)?.focus(); return; }
  // Adoption carries the option and the study as the page showed it (its fingerprint): if either changed, it's refused.
  if (t.dataset.studyAdopt) { const sl = t.dataset.studyAdopt, st = D.studies.find(x => x.slug === sl);
    // The button is gone once adopted: the confirmation at the top ("Adopted as …") takes the focus, in view.
    act({action:'study-adopt', id:st.id, option:t.dataset.option, fp:st.fp}, 'Adopted', t).then(ok => { if (!ok) return; UI.studyPick[sl] = null; render(true);
      document.getElementById('study-state')?.focus({preventScroll:true}); window.scrollTo(0, 0); }); return; }
  // Cancel returns to the "Adopt this instead" that opened the strip, so the page stays where the owner was.
  if (t.dataset.studyPick) { const [sl, o] = t.dataset.studyPick.split(':'), was = UI.studyPick[sl]; UI.studyPick[sl] = o || null; render(true);
    document.querySelector(o ? `.pick [data-study-adopt="${sl}"]` : `[data-study-pick="${sl}:${was}"]`)?.focus(); return; }
  if (t.dataset.studyAside) { UI.studyAside = t.dataset.studyAside; render(true); document.getElementById('aside-why')?.focus(); return; }
  if (t.dataset.asideCancel) { UI.studyAside = null; render(true); document.querySelector(`[data-study-aside="${t.dataset.asideCancel}"]`)?.focus(); return; }
  if (t.dataset.decAccept) { const d = D.decisions.find(x => x.id === t.dataset.decAccept);
    act({action:'decision-accept', id:d.id, rev:d.rev}, null, t).then(ok => { if (ok) document.getElementById('dt')?.focus(); }); return; }
  if (t.dataset.decNot) { UI.decNot = t.dataset.decNot; render(true); document.getElementById('dec-why')?.focus(); return; }
  if (t.dataset.decNotCancel) { UI.decNot = null; render(true); document.querySelector(`[data-dec-not="${t.dataset.decNotCancel}"]`)?.focus(); return; }
  if (t.dataset.studyRead) { act({action:'study-read', id:D.studies.find(x => x.slug === t.dataset.studyRead).id}, null, t); return; }
  // "Show all" (the count is in the heading) opens the rest of a part's connections in place, "Show fewer" folds them; focus stays on the button.
  if (t.dataset.allconns) { e.preventDefault(); const open = t.getAttribute('aria-expanded') !== 'true', ul = t.previousElementSibling;
    UI.allConns = open ? t.dataset.allconns : null; [...ul.children].forEach((li, i) => { li.hidden = !open && i >= CONNS; });
    t.setAttribute('aria-expanded', open); t.innerHTML = icon(open ? 'less' : 'down') + (open ? 'Show fewer' : 'Show all'); fadePanel(document.getElementById('compdetail')); return; }
  // One area of the Files tab open at a time; its heading is the button.
  // While the filter shows matches in several areas, a heading opens or closes just its own.
  if (t.dataset.farea) { e.preventDefault(); const open = t.getAttribute('aria-expanded') !== 'true', q = document.getElementById('filefind');
    if (q?.value.trim()) { const sec = t.closest('.fsec'); sec.querySelector('.fbody').hidden = !open; sec.classList.toggle('open', open); t.setAttribute('aria-expanded', open); return; }
    UI.fileArea = open ? t.dataset.farea : null; q?.dispatchEvent(new Event('input')); return; }
  // One part of an open area open at a time, the same way.
  if (t.dataset.fpart) { e.preventDefault(); const open = t.getAttribute('aria-expanded') !== 'true', q = document.getElementById('filefind');
    if (q?.value.trim()) { const pt = t.closest('.fpart'); pt.querySelector('.fpart-b').hidden = !open; pt.classList.toggle('open', open); t.setAttribute('aria-expanded', open); return; }
    UI.filePart = open ? t.dataset.fpart : null; q?.dispatchEvent(new Event('input')); return; }
  if (t.dataset.mapview) { e.preventDefault(); UI.mapView = t.dataset.mapview; if (t.dataset.scope) (UI.mapViewAt ||= {})[t.dataset.scope] = t.dataset.mapview; render(true); return; }
  if (t.dataset.fullscreen !== undefined) { e.preventDefault(); setFull(!UI.fs); return; }
  if (t.dataset.fsdetail !== undefined) { e.preventDefault(); UI.fsDetail = t.dataset.fsdetail === '1'; render(true); return; }
  if (t.dataset.wstep) { if (!UI.dragged) wfSelect(+t.dataset.wstep); return; }
  if (t.hasAttribute('data-wf-review')) {
    const review = document.getElementById('wf-review');
    review.focus({preventScroll:true}); review.scrollIntoView({block:'start'}); return;
  }
  if (t.dataset.wfApprove) { const w = wfOf(t.dataset.wfApprove); wfAct(w.id, 'waiting', {action:'workflow-approve', id:w.id, binding:w.binding}, t); return; }
  if (t.dataset.wfInstall || t.dataset.wfExport) {
    const w = wfOf(t.dataset.wfId), v = w?.versions.find(v => v.version === +(t.dataset.wfInstall || t.dataset.wfExport));
    if (t.dataset.wfInstall && v?.binding) wfAct(w.id, 'version-' + v.version,
      {action:'workflow-install', id:w.id, version:v.version, binding:v.binding}, t);
    if (t.dataset.wfExport && v?.exportText) saveFile(v.exportText, `${w.id}-v${v.version}-SKILL.md`, 'text/markdown');
    return;
  }
  if (t.dataset.wfChanges || t.dataset.wfRetire) { const k = t.dataset.wfChanges ? 'changes:' + t.dataset.wfChanges : 'retire:' + t.dataset.wfRetire, f = document.querySelector(`[data-wf-form="${k}"]`);
    f.hidden = !f.hidden; UI.wf.open[k] = !f.hidden; wfKeep(); t.setAttribute('aria-expanded', !f.hidden); if (!f.hidden) f.querySelector('textarea').focus(); return; }
  if (t.dataset.wfDecline) { const w = wfOf(t.dataset.wfDecline); wfAct(w.id, 'waiting', {action:'workflow-decline', id:w.id, binding:w.binding}, t); return; }
  if (t.dataset.wfBack) { wfAct(t.dataset.wfBack, 'aside', {action:'workflow-bring-back', id:t.dataset.wfBack}, t); return; }
  if (t.dataset.wfNotnow) { act({action:'workflow-not-now', id:t.dataset.wfNotnow}, null, t); return; }
  if (t.dataset.openq) { const id = t.dataset.openq; UI.openQ.add(id); render(true); document.querySelector(`form[data-q="${id}"] input`)?.focus(); return; }
  if (t.dataset.reqfilter) { const [sl, k] = t.dataset.reqfilter.split(':'); UI.reqFilter[sl] = k; UI.reqLimit[sl] = 25; render(true); document.querySelector(`[data-reqfilter="${sl}:${k}"]`)?.focus(); return; }
  if (t.dataset.more === 'flows') {
    const firstNew = UI.flowLimit;
    UI.flowLimit += FLOWS_PER_PAGE;
    render(true);
    document.querySelectorAll('.flow-catalog .rowlink')[firstNew]?.focus();
    return;
  }
  if (t.dataset.more) { const m = t.dataset.more; if (m === 'act') UI.actLimit += 20; else if (m === 'hist') UI.histLimit += 30; else if (m === 'incidents') UI.incidentLimit += 20; else if (m === 'all') UI.allLimit += 50; else if (m === 'dec') UI.decLimit += 30; else if (m === 'learned') UI.learnedAll = true; else if (m.startsWith('req:')) { const sl = m.slice(4); UI.reqLimit[sl] = (UI.reqLimit[sl] || 25) + 25; }
    render(true); (document.querySelector(`[data-more="${m}"]`) || document.getElementById('main')).focus({preventScroll:true}); return; }
  if (t.dataset.month) { UI.coll.activity.month = t.dataset.month; resetLimits('activity'); render(true); window.scrollTo(0, 0); document.getElementById('f-activity-month')?.focus(); return; }
  if (t.dataset.actFeature) { UI.coll.activity.feature = t.dataset.actFeature; resetLimits('activity'); location.hash = '#/activity'; return; }
  if (t.dataset.decFeature) { UI.coll.decisions.feature = t.dataset.decFeature; resetLimits('decisions'); location.hash = '#/decisions'; return; }
  if (t.dataset.replaced) { UI.showReplaced = !UI.showReplaced; render(true); return; }
  if (t.dataset.retired) { UI.showRetired = !UI.showRetired; render(true); return; }
  if (t.dataset.toggleReq) { const id = t.dataset.toggleReq, el = document.getElementById('req-' + id), open = !el.classList.contains('open'); el.classList.toggle('open', open); t.setAttribute('aria-expanded', open); if (open) UI.openReqs.add(id); else UI.openReqs.delete(id); return; }
  if (t.dataset.works) { const f = document.querySelector(`[data-works-form="${t.dataset.works}"]`); f.hidden = !f.hidden; t.setAttribute('aria-expanded', !f.hidden); if (!f.hidden) f.querySelector('select, input:checked').focus(); return; }
  if (t.dataset.takeback) { act({action:'takeback', id:t.dataset.takeback}, 'Taken back', t); return; }
  if (t.dataset.defer) { UI.deferred.add(t.dataset.defer); render(true); toast('Put off until the next release'); return; }
  if (t.dataset.undefer) { UI.deferred.clear(); render(true); return; }
  if (t.dataset.ackno && ['freeze', 'workflow-approve', 'workflow-install'].includes((D.acks || []).find(x => x.id === t.dataset.ackno)?.kind)) { const id = t.dataset.ackno; UI.ackConfirm = id; render(true); document.querySelector(`[data-ackno-sure="${CSS.escape(id)}"]`)?.focus(); return; }
  if (t.dataset.acknoCancel) { const id = UI.ackConfirm; UI.ackConfirm = null; render(true); document.querySelector(`[data-ackno="${CSS.escape(id)}"]`)?.focus(); return; }
  if (t.dataset.ackyes || t.dataset.ackno || t.dataset.acknoSure) { UI.ackConfirm = null; act({action: t.dataset.ackyes ? 'ack' : 'ack-wrong', id: t.dataset.ackyes || t.dataset.ackno || t.dataset.acknoSure}, null, t); return; }
  if (t.dataset.ackall) { t.disabled = true; ackAll(t.dataset.ackall.split(' ')); return; }
  if (t.dataset.ackmore) { UI.acksAll = true; render(true); document.querySelector('[data-ackall]')?.focus(); return; }
  if (t.dataset.tomap) {
    const panel = document.querySelector('.mappanel');
    panel.scrollIntoView({block:'start'});
    const chosen = panel.querySelector('.mbox.sel') || panel.querySelector('[aria-current]'), frame = panel.querySelector('#canvas');
    const dock = document.querySelector('.top');
    if (frame && chosen?.matches('.mbox') && dock.offsetHeight && getComputedStyle(dock).visibility !== 'hidden') {
      const area = frame.getBoundingClientRect(), box = chosen.getBoundingClientRect(), bottom = dock.getBoundingClientRect().top;
      // Preserve the graph camera: only move the document, and only for the visible part of the node.
      if (box.left < area.right && box.right > area.left && box.top < area.bottom && box.bottom > area.top) {
        const shift = Math.min(Math.max(0,Math.min(box.bottom,area.bottom) + 10 - bottom), Math.max(0,box.top - 10));
        if (shift) window.scrollBy(0,shift);
      }
    }
    (chosen || panel.querySelector('button'))?.focus({preventScroll:true});
    return;
  }
  if (t.dataset.pb) { act({action:'playbook', id:t.dataset.pb, to:t.dataset.to, rev:D.playbook.proposals.find(p => p.id === t.dataset.pb)?.rev}, null, t); return; }
  if (t.matches('[data-copy-cmds], [data-copy-client], [data-copy-report], [data-copy-q], #copy-ai')) copyBtn = t;
  if (t.dataset.copyCmds) { copy(t.closest('.cmdwrap').querySelector('pre').innerText.trim(), 'Copied. Paste it into a terminal.'); return; }
  if (t.dataset.copypath) { copy(t.dataset.copypath, 'Path copied', t); return; }
  if (t.dataset.shotZoom) { const big = t.parentElement.classList.toggle('big'); t.setAttribute('aria-expanded', big); t.setAttribute('aria-label', big ? 'Show the picture smaller' : 'Show the picture larger'); return; }
  if (t.dataset.shotAdd) { document.querySelector(`[data-shot-file="${CSS.escape(t.dataset.shotAdd)}"]`).click(); return; }
  if (t.dataset.shotRemove) { const k = t.dataset.shotRemove; delete UI.shots[k]; render(true); document.querySelector(`[data-shot-add="${CSS.escape(k)}"]`)?.focus(); return; }
  if (t.dataset.wrong) { const f = document.querySelector(`[data-problem="${t.dataset.wrong}"]`); f.hidden = false; f.querySelector('textarea').focus(); return; }
  if (t.dataset.approve) { act({action:'approve-plan', key:t.dataset.approve, rev:D.plans.find(p => p.key === t.dataset.approve)?.rev}, null, t); return; }
  if (t.dataset.withdrawPlan) { act({action:'withdraw-plan', key:t.dataset.withdrawPlan, v:+t.dataset.v}, null, t); return; }
  if (t.dataset.approveFlow) { act({action:'approve-flow', id:t.dataset.approveFlow, rev:D.flows.find(x => x.id === t.dataset.approveFlow)?.rev}, null, t); return; }
  if (t.dataset.withdrawFlow) { act({action:'withdraw-flow', id:t.dataset.withdrawFlow, v:+t.dataset.v}, null, t); return; }
  if (t.dataset.withdrawAgree) { act({action:'withdraw-agree', key:feat(t.dataset.withdrawAgree).key, v:+t.dataset.v}, null, t); return; }
  if (t.dataset.fmenu) { UI.fmenu = UI.fmenu === t.dataset.fmenu ? null : t.dataset.fmenu; render(true); document.querySelector(UI.fmenu ? `#fm-${UI.fmenu} input:not([type=hidden])` : `[data-fmenu="${t.dataset.fmenu}"]`)?.focus(); return; }
  if (t.dataset.undo) { UI.undoOpen = UI.undoOpen === t.dataset.undo ? null : t.dataset.undo; const id = t.dataset.undo; render(true); document.querySelector(`[data-undo="${id}"]`)?.focus(); return; }
  if (t.dataset.undoCancel) { const id = UI.undoOpen; UI.undoOpen = null; render(true); document.querySelector(`[data-undo="${id}"]`)?.focus(); return; }
  if (t.dataset.undoAsk) { const l = D.log.find(x => x.id === t.dataset.undoAsk); UI.undoOpen = null; act({action:'undo-request', id:l.id, title:l.title}, null, t); return; }
  if (t.dataset.seen) { markSeen(); UI.since = D.lastSeen; render(true); return; }
  if (t.dataset.copyClient) { const qs = openQs().filter(x => x.q.for === 'client').map(x => x.q); copy(`Hi ${D.project.client},\n\nA few quick questions about ${D.project.name}:\n\n${qs.map((q, i) => `${i+1}. ${q.text}\n${q.options.map(o => `   - ${o.v}: ${o.c}`).join('\n')}\n   My suggestion: ${q.options.find(o => o.rec).v}.`).join('\n\n')}\n\nThanks!`, `Copied. Paste it into a message to ${D.project.client}.`); return; }
  if (t.dataset.exportVersion) { const [slug, v] = t.dataset.exportVersion.split(':'); download(`/api/export/${feat(slug)?.key || slug}?v=${v}`); return; }
  // Mark as sent keeps the text the owner last copied or saved, even if the records change before they send it.
  if (t.dataset.copyReport) { const r = D.report; copy(r.text, `Copied. Paste it into a message to ${D.project.client}.`).then(ok => { if (ok) UI.sent = {text:r.text, how:'copied'}; }); return; }
  if (t.dataset.saveReport) { const r = D.report; saveFile(r.html, 'progress-report.html'); UI.sent = {text:r.text, how:'saved'}; return; }
  if (t.dataset.refresh) { reload().then(() => toast('Up to date')); return; }
  if (t.dataset.incidentRefresh) { reload(true).catch(() => toast('The report is saved. Try refreshing again.')); return; }
  if (t.dataset.changes) { const f = document.querySelector(`[data-changes-form="${t.dataset.changes}"]`); f.hidden = false; f.querySelector('textarea').focus(); return; }
  if (t.dataset.keepOpen) { UI.answeredHere.add(t.dataset.keepOpen); UI.answeredOn = location.hash; act({action:'keep-open', id:t.dataset.keepOpen}, 'Kept open', t); return; }
  if (t.dataset.copyQ) { const q = openQs().find(x => x.q.id === t.dataset.copyQ).q; copy(`Hi ${D.project.client},\n\nA quick question about ${D.project.name}: ${q.text}\n\n${q.options.map(o => `- ${o.v}: ${o.c}`).join('\n')}\n\nMy suggestion: ${q.options.find(o => o.rec).v}.\n\nThanks!`, `Copied. Paste it into a message to ${D.project.client}.`); return; }
  if (t.dataset.draftRest) { act({action:'draft-reasons'}, null, t); return; }
  if (t.dataset.learn) { const id = t.dataset.learn, to = t.dataset.to; act({action:'learn', id, to}, to === 'open' ? 'Back in the review' : null, t, false, to === 'open' ? null : {action:'learn', id, to:'open'}); return; }
  if (t.dataset.learnWrong) { UI.learnWrong = t.dataset.learnWrong; render(true); document.getElementById('ln-' + UI.learnWrong)?.focus(); return; }
  if (t.dataset.learnNoteCancel) { UI.learnWrong = null; render(true); return; }
  if (t.dataset.exportGuide) { download('/api/guide.html'); return; }
  if (t.dataset.pref) { act({action:'pref', id:t.dataset.pref, to:t.dataset.to}, null, t); return; }
  if (t.dataset.collSheet) { const k = t.dataset.collSheet; UI.collSheet[k] = !UI.collSheet[k]; render(true); document.querySelector(`[data-coll-sheet="${k}"]`)?.focus(); return; }
  if (t.dataset.collDir) { const s = UI.coll[t.dataset.collDir]; s.dir = s.dir === 'asc' ? 'desc' : 'asc'; render(true); document.querySelector(`[data-coll-dir="${t.dataset.collDir}"]`)?.focus(); return; }
  if (t.dataset.collClear) { const k = t.dataset.collClear, s = UI.coll[k]; s.q = ''; COLL[k].filters.forEach(([f]) => s[f] = 'all'); resetLimits(k); render(true); document.getElementById('q-' + k)?.focus(); return; }
  if (t.id === 'copy-ai') { copy('Please check Like an Engineer for my updates and handle them.', 'Copied. Paste it into the chat with your agent.'); return; }
  if (t.id === 'menu') { const open = !document.getElementById('side').classList.contains('open'); setMenu(open);
    if (open) (document.querySelector('#nav [aria-current="page"]') || document.querySelector('#nav .nav')).focus(); return; }
});
document.getElementById('scrim').addEventListener('click', () => { setMenu(false); document.getElementById('menu')?.focus(); });
// Skip to content moves the focus to the page without touching the address (#main is no page of the app).
document.querySelector('.skip').addEventListener('click', e => { e.preventDefault(); document.getElementById('main').focus(); });
// A requirement's row in the table opens it, wherever it's clicked; its link stays for the keyboard.
document.addEventListener('click', e => { const tr = e.target.closest?.('table.reqs tr[data-href]'); if (tr && !e.target.closest('a, button') && !getSelection().toString()) location.hash = tr.dataset.href; });
// Whether the owner is using a pointer or the keyboard, for the focus rings (CSS, html[data-pointer]).
addEventListener('pointerdown', () => { document.documentElement.dataset.pointer = ''; }, true);
addEventListener('keydown', e => { if (!['Shift', 'Control', 'Alt', 'Meta'].includes(e.key)) delete document.documentElement.dataset.pointer; }, true);
// A link in the menu to the page already shown changes nothing else, so the menu closes on any link.
document.getElementById('side').addEventListener('click', e => { if (e.target.closest('a')) setMenu(false); });
matchMedia(PHONE).addEventListener('change', () => setMenu(false));
document.addEventListener('pointerdown', e => { const cv = document.getElementById('canvas'); if (cv && !cv.contains(e.target)) UI.mapActive = false; });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !document.querySelector(':popover-open')) { const open = Object.keys(UI.collSheet).filter(k => UI.collSheet[k]);
  if (open.length || UI.studyAside || UI.learnWrong) { open.forEach(k => { UI.collSheet[k] = false; }); UI.studyAside = null; UI.learnWrong = null; render(true); e.preventDefault(); return; } } });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && document.getElementById('side').classList.contains('open')) { setMenu(false); document.getElementById('menu').focus(); return; }
  if (e.key === '/' && !e.target.closest?.('input,textarea,select,[contenteditable]')) { e.preventDefault(); if (matchMedia(PHONE).matches) setMenu(true); document.getElementById('gq')?.focus(); return; }
});
// A note to the agent being written is kept as it's typed, so leaving the page, Back or a refresh doesn't lose it.
document.addEventListener('input', e => { const f = e.target.closest?.('form[data-wf-form]'); if (f) { UI.wf.notes[f.dataset.wfForm] = e.target.value; wfKeep(); } });
// A focused review: the arrow keys move between its items, an answer's key answers the one shown (never while typing).
const reviewGo = (r, by) => { const k = r.dataset.review; UI.review[k] = Math.max(0, Math.min(+r.dataset.reviewN - 1, (UI.review[k] || 0) + by)); render(true); };
document.addEventListener('keydown', e => {
  const r = document.querySelector('[data-review]'); if (!r || !r.contains(document.activeElement) || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input, textarea, select, [contenteditable]')) return;
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); reviewGo(r, e.key === 'ArrowRight' ? 1 : -1); return; }
  const b = r.querySelector(`[data-review-key="${CSS.escape(e.key.toLowerCase())}"]`); if (b) { e.preventDefault(); b.click(); } });
document.addEventListener('click', e => { const b = e.target.closest?.('[data-review-go]'); if (b) reviewGo(b.closest('[data-review]'), +b.dataset.reviewGo); });
document.addEventListener('keydown', e => { const g = e.target.closest?.('g.wstep, li[data-wstep]'); if (g && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); wfSelect(+g.dataset.wstep); } });
document.addEventListener('keydown', e => {
  const arrow = e.key === 'ArrowDown' || e.key === 'ArrowUp', by = e.key === 'ArrowDown' ? 1 : -1;
  if (!e.target.matches?.('[data-fstep][tabindex]')) {
    // In a flow shown full screen the arrow keys move the selected step wherever the focus is (it starts on Leave full
    // screen); the step chosen takes the focus, so no ring is left on the button.
    const list = UI.fs && document.querySelector('.fullable .flowlist[data-base]');
    if (!arrow || !list || e.altKey || e.ctrlKey || e.metaKey || e.target.closest?.('input, textarea, select, [contenteditable]')) return;
    const cur = list.querySelector('[data-fstep][aria-current]'), next = list.querySelector(`[data-fstep="${cur ? +cur.dataset.fstep + by : 1}"]`);
    e.preventDefault(); if (next) pickFlowStep(next); return; }
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pickFlowStep(e.target); }
  // The arrow keys select the step before or after, as on a workflow's page.
  else if (arrow) { const next = e.target.closest('.flowlist').querySelector(`[data-fstep="${+e.target.dataset.fstep + by}"]`);
    e.preventDefault(); if (next) pickFlowStep(next); } });
document.addEventListener('input', e => {
  const el = e.target; if (!el.dataset.coll || el.dataset.key !== 'q') return;
  UI.coll[el.dataset.coll].q = el.value; resetLimits(el.dataset.coll); render(true);
});
document.addEventListener('change', e => {
  const el = e.target;
  if (el.type === 'radio' && el.name.startsWith('a-')) { const f = el.form, b = f.querySelector('button[type=submit]'), q = D.features.flatMap(x => x.questions || []).find(x => x.id === f.dataset.q); if (q && q.for !== 'client') b.setAttribute('aria-label', `Save: ${bare(el.value === '__own' ? 'my own answer' : el.value)}`); return; }
  if (el.dataset.coll && el.dataset.key !== 'q') { UI.coll[el.dataset.coll][el.dataset.key] = el.value; resetLimits(el.dataset.coll); render(true);
    (el.type === 'radio' ? document.querySelector(`input[name="${el.name}"]:checked`) : document.getElementById(el.id))?.focus(); return; }
  if (el.closest('#settings')) { if (el.name === 'theme') { setTheme(el.value); toast('Saved'); return; } act({action:'settings', name:el.name, value:el.value}); }
});
/* A field the owner has to fill says so under itself, in words; the browser's own bubble never shows (forms are
   `novalidate`). The message goes once the field changes. */
function invalid(field, text){
  const at = field.closest('.opts, .segc') || field, id = (field.id || field.name || 'field') + '-err';
  document.getElementById(id)?.remove();
  at.insertAdjacentHTML('afterend', `<p class="ferr" id="${id}" role="alert">${icon('alert')}<span>${esc(text)}</span></p>`);
  field.setAttribute('aria-invalid', 'true'); field.setAttribute('aria-describedby', id); field.focus();
}
const clearInvalid = e => { const box = e.target.closest?.('.opts, .segc, .dropzone') || e.target;
  [box, ...box.querySelectorAll('[aria-invalid]')].filter(el => el.hasAttribute('aria-invalid')).forEach(el => {
    document.getElementById(el.getAttribute('aria-describedby'))?.remove(); el.removeAttribute('aria-invalid'); el.removeAttribute('aria-describedby'); }); };
document.addEventListener('input', clearInvalid);
document.addEventListener('change', clearInvalid);
document.addEventListener('submit', async e => {
  if (e.target.dataset.learnNote) { e.preventDefault(); const f = e.target, id = f.dataset.learnNote; if (await act({action:'learn', id, to:'corrected', note:f.querySelector('input').value.trim()}, null, f.querySelector('[type=submit]'), false, {action:'learn', id, to:'open'})) UI.learnWrong = null; return; }
  const f = e.target; e.preventDefault();
  if (f.id === 'gsearch' || f.id === 'search-refine') {
    clearTimeout(searchTimer);
    const v = f.querySelector('input').value.trim();
    if (!v) { f.querySelector('input').focus(); return; }
    const to = '#/search/' + encodeURIComponent(v);
    if (document.getElementById('side').classList.contains('open')) {
      setMenu(false); document.getElementById('main').focus();
    }
    location.hash = to; return;
  }
  const who = how => !how || how === 'you' ? {who:'owner', via:''} : {who:D.project.clientSlug, via:how.split(' · ')[1]};
  // requestSubmit() may have no submitter. Include buttons linked via form="…"
  // so a successful keyboard save also clears the corresponding draft.
  const by = e.submitter || [...f.elements].find(el => el.type === 'submit');
  const said = (sel, msg) => { const el = f.querySelector(sel), v = el.value.trim(); if (!v) invalid(el, msg); return v; };
  if (f.dataset.q) { const q = D.features.flatMap(x => x.questions || []).find(x => x.id === f.dataset.q);
    const pick = f.querySelector('input[type=radio]:checked')?.value;
    if (!pick) return invalid(f.querySelector('input[type=radio]'), 'Choose an answer.');
    const answer = pick === '__own' ? said('input[type=text]', 'Write your answer.') : pick; if (!answer) return;
    const via = q.for === 'client' ? f.querySelector('select[name=via]').value : '';
    // Shown as answered, "Waiting for agent", until the owner leaves this page (web-app.md, Needs you).
    UI.answeredHere.add(q.id); UI.answeredOn = location.hash;
    act({action:'answer', id:q.id, answer, who: q.for === 'client' ? q.forSlug : 'owner', via, rev:featOfId(q.id)?.rev}, null, by); return; }
  if (f.dataset.fstage) { const to = (f.querySelector('input[name=to]:checked') || f.querySelector('input[name=to]')).value;
    const why = to === 'bring-back' ? f.querySelector('input[type=text]').value.trim() : said('input[type=text]', 'Say why in a few words.');
    if (to !== 'bring-back' && !why) return;
    const open = UI.fmenu; UI.fmenu = null;  // the menu closes with the save's redraw, and opens again if it's refused
    if (!await act({action:'feature-stage', key:f.dataset.fstage, to, why}, null, by)) { UI.fmenu = open; render(true); } return; }
  if (f.dataset.problem) { const text = said('textarea', 'Say what happened.'); if (!text) return;
    act({action:'problem', id:f.dataset.problem, text, image:UI.shots['p:' + f.dataset.problem] || null, on:f.querySelector('[name=where]:checked')?.value || 'local'}, null, by); return; }
  if (f.dataset.changesForm) { const text = said('textarea', 'Say what should change.'); if (!text) return; const p = D.plans.find(x => x.feature === f.dataset.changesForm || x.key === f.dataset.changesForm);
    act({action:'plan-changes', key:p ? p.key : f.dataset.changesForm, text}, null, by); return; }
  if (f.id === 'review-form') { const reasons = {}; f.querySelectorAll('[data-reason]').forEach(ta => { const v = ta.value.trim(); if (v) reasons[ta.dataset.reason] = v; });
    if (!Object.keys(reasons).length) return invalid(f.querySelector('[data-reason]'), 'Write the reason, or skip this one.');
    if (await act({action:'reasons', reasons}, null, by) && !missingReasons().length) location.hash = '#/decisions'; return; }
  if (f.dataset.agree) { const how = f.querySelector('select').value; if (!how) return invalid(f.querySelector('select'), 'Choose who agreed, and how.');
    act({action:'agree', key:feat(f.dataset.agree).key, rev:feat(f.dataset.agree).rev, ...who(how)}, null, by); return; }
  if (f.dataset.worksForm) { const how = f.querySelector('[name=who]').value, on = f.querySelector('[name=on]:checked').value;
    act({action:'confirm', id:f.dataset.worksForm, on, ...who(how)}, null, by); return; }
  if (f.id === 'problem-form') {
    if (UI.savingIncident) return;
    const text = said('textarea', 'Say what happened.'); if (!text) return;
    const on = f.querySelector('[name=where]:checked').value;
    if (inReadOnlyReview()) {
      // The hosted review has no write route. Export only the explicitly entered text locally.
      const place = INCIDENT_PLACES.find(([id]) => id === on)?.[1];
      saveFile(`Problem report (draft, not sent)\n\nWhere: ${place}\n\n${text}\n`, 'problem-draft.txt', 'text/plain;charset=utf-8');
      toast('Draft downloaded. Nothing was sent.');
      return;
    }
    const draft = UI.incidentAttempt ||= {action:'incident', text, image:UI.shots['id:problem-form'] || null, on,
      submission:[...crypto.getRandomValues(new Uint8Array(16))].map(x => x.toString(16).padStart(2,'0')).join('')};
    UI.savingIncident = true;
    try { await act(draft, null, by); }
    finally {
      UI.savingIncident = false;
      if (!UI.incidentUncertain) UI.incidentAttempt = null;
      const liveButton = document.querySelector('#problem-form [type=submit]');
      if (liveButton && liveButton !== by) { liveButton.disabled = false; liveButton.textContent = UI.incidentUncertain ? 'Retry save' : 'Report problem'; }
    }
    return;
  }
  if (f.dataset.wfForm) { const k = f.dataset.wfForm, [kind, id] = k.split(':'), text = said('textarea', kind === 'retire' ? 'Say why you’re retiring it.' : 'Say what should change.'); if (!text) return;
    if (await wfAct(id, kind === 'retire' ? 'inuse' : 'waiting', kind === 'retire' ? {action:'workflow-retire', id, why:text} : {action:'workflow-changes', id, text}, by, kind === 'retire' ? 'Retired' : null)) { delete UI.wf.notes[k]; delete UI.wf.open[k]; wfKeep(); render(true); }
    return; }
  if (f.id === 'dec-not') { const why = said('textarea', 'Say why not.'); if (!why) return;
    if (await act({action:'decision-not-this', id:f.dataset.dec, why}, null, by)) { UI.decNot = null; render(true); document.getElementById('dec-said')?.focus(); } return; }
  if (f.dataset.studyAsk) { const text = said('input', 'Write your question first.'); if (!text) return; const st = D.studies.find(x => x.slug === f.dataset.studyAsk);
    act({action:'study-ask', id:st.id, step:+f.dataset.step, text}, null, by); return; }
  if (f.id === 'study-aside') { const st = D.studies.find(x => x.slug === f.dataset.study), why = said('#aside-why', 'Say why you’re setting it aside.'), decision = f.querySelector('input[name=decision]:checked')?.value;
    if (!why) return;
    if (st.status === 'adopted' && !decision) return invalid(f.querySelector('input[name=decision]'), 'Choose whether its decision stays.');
    if (await act({action:'study-aside', id:st.id, why, decision}, null, by)) { UI.studyAside = null; render(true); } return; }
  if (f.id === 'sent-form') { const sent = UI.sent; UI.sent = null;
    if (!await act({action:'report-sent', via:f.querySelector('[name=via]:checked').value, to:D.project.clientSlug, text:(sent || D.report).text}, null, by)) { UI.sent = sent; render(true); } return; }
  if (f.id === 'idea-form') { const text = said('textarea', 'Write your idea first.'); if (!text) return;
    if (UI.savingIdea) return;
    if (!UI.ideaAttempt || (!UI.ideaUncertain && text !== UI.ideaAttempt.text)) {
      UI.ideaAttempt = {action:'idea',text,submission:[...crypto.getRandomValues(new Uint8Array(16))].map(x => x.toString(16).padStart(2,'0')).join('')};
    }
    UI.savingIdea = true; f.querySelector('textarea').readOnly = true;
    try {
      if (await act(UI.ideaAttempt,null,by) && location.hash === '#/features/new') location.hash = '#/features';
    } finally { UI.savingIdea = false; const field = document.getElementById('idea'); if (field) field.readOnly = !!UI.ideaUncertain; }
  }
});
/* A picture for a problem report: pasted or dropped into the box, or chosen with "Add a picture". The server keeps
   PNG, JPEG, GIF or WebP up to 5 MB, so anything else is refused here, in words. */
const SHOT_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
function addShot(k, file){
  const box = document.querySelector(`.dropzone[data-shot="${CSS.escape(k)}"]`), field = box?.querySelector('textarea');
  if (!SHOT_TYPES.includes(file.type)) { if (field) invalid(field, 'That isn’t a picture LAE can keep. Use a PNG, JPEG, GIF or WebP.'); return; }
  if (file.size > 5e6) { if (field) invalid(field, 'That picture is larger than 5 MB.'); return; }
  const r = new FileReader();
  r.onload = () => { const had = !!UI.shots[k]; UI.shots[k] = r.result; render(true); if (had) toast('The new picture replaces the earlier one.'); };
  r.onerror = () => { if (field) invalid(field, 'Couldn’t read that picture.'); };
  r.readAsDataURL(file);
}
// The review downloads a text file; don't let dropping a picture navigate away from an unsaved draft.
for (const event of ['dragover','drop']) document.addEventListener(event, e => {
  if (!e.target.closest?.('[data-text-draft]') || ![...(e.dataTransfer?.types || [])].includes('Files')) return;
  e.preventDefault();
  if (event === 'drop') toast('Pictures can be added in the local app.');
});
const imageIn = dt => [...(dt?.items || [])].find(i => i.kind === 'file' && i.type.startsWith('image/'))?.getAsFile() || dt?.files?.[0];
document.addEventListener('paste', e => { const box = e.target.closest?.('.dropzone'), file = box && imageIn(e.clipboardData);
  if (file) { e.preventDefault(); addShot(box.dataset.shot, file); } });
document.addEventListener('dragover', e => { const box = e.target.closest?.('.dropzone'); if (!box || !e.dataTransfer.types.includes('Files')) return;
  e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; box.classList.add('over'); });
document.addEventListener('dragleave', e => { const box = e.target.closest?.('.dropzone'); if (box && !box.contains(e.relatedTarget)) box.classList.remove('over'); });
document.addEventListener('drop', e => { const box = e.target.closest?.('.dropzone'); if (!box) return;
  e.preventDefault(); box.classList.remove('over'); const file = imageIn(e.dataTransfer); if (file) addShot(box.dataset.shot, file); });
document.addEventListener('change', e => { const k = e.target.dataset?.shotFile; if (k && e.target.files[0]) addShot(k, e.target.files[0]); });
function setTheme(v){
  if (v === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = v;
  try { localStorage.setItem('lae-theme', v); } catch {}
}
let saved = 'auto'; try { saved = localStorage.getItem('lae-theme') || 'auto'; } catch {}
setTheme(new URLSearchParams(location.search).get('theme') || saved);
document.addEventListener('toggle', e => { const d = e.target; if (d.dataset && d.dataset.keep) UI.openGroups[d.dataset.keep] = d.open; }, true);
// While the records can't be read, every page shows that, never the last data that could be (it may be out of date).
let FATAL = null;
window.addEventListener('hashchange', () => {
  if (typeof laneTip === 'function') laneTip(null);
  if (UI.answeredOn && location.hash !== UI.answeredOn) { UI.answeredHere.clear(); UI.answeredOn = ''; }
  if (FATAL) fatal(FATAL); else if (D) render(false); });
function hydrate(){ NOW = Date.now(); D.errors = D.errors || {}; D.features.forEach(f => f.reqs.forEach(r => { r.feature = f; })); DC = new Map(); buildColl(); }
function fatal(s){
  document.querySelectorAll('#nav [aria-current]').forEach(a => a.removeAttribute('aria-current'));
  document.getElementById('main').innerHTML = `<h1>LAE couldn’t read the records</h1><p>${esc(s.fatal)}</p>${s.transient ? '' : '<p class="small soft">Ask your agent to run <code>lae check</code> if the problem persists.</p>'}<button type="button" class="btn" data-read-retry>Try again</button>`;
}
let retryingRead = false;
async function retryRead(){
  if (retryingRead) return;
  retryingRead = true;
  try { await reload(); } finally { retryingRead = false; }
}
let version = null, firstLoad = true;
async function reload(keepOnError = false){
  // The version this state answers to, read first: the owner's own save then never reads as "Your agent updated the
  // project", and a change that lands while the state loads still shows at the next check.
  const v = await fetch('/api/version', {cache:'no-store'}).then(r => r.json()).then(x => x.v).catch(() => null);
  let s;
  try {
    const res = await fetch('/api/state', {cache:'no-store'});
    if (res.status === 401) { location.reload(); return; }
    s = res.ok ? await res.json() : {fatal: `LAE couldn’t load the records (the server answered ${res.status}). The details are in the terminal where lae open runs.`};
  } catch {
    // A lost response says nothing about the health of the project's files.
    if (D && !FATAL) throw new Error('The project didn’t refresh.');
    s = {fatal: 'Check the connection and try again.', transient: true};
  }
  if (keepOnError && s.fatal) throw new Error(s.fatal);
  if (s.fatal) {
    // Preserve keyboard focus on Try again if an automatic attempt returns the same problem.
    if (FATAL?.fatal !== s.fatal) fatal(s);
    FATAL = s; return;
  }
  FATAL = null;
  D = s; if (v) version = v; hydrate(); render(!firstLoad); firstLoad = false;
}
async function poll(){
  if (holdRefreshForOwner()) return;
  if (FATAL) { await retryRead(); return; }
  const before = version;
  try {
    const v = (await (await fetch('/api/version', {cache:'no-store'})).json()).v;
    if (holdRefreshForOwner() || before !== version) return;
    if (!version) version = v;
    if (v === version) return;
    // Never redraw under the owner's hands: while they type or hold unsaved input, only the bar shows.
    if (editing()) { D.errors.updated = true; showBar(); return; }
    await reload();
  } catch {}
}
reload().then(() => { if (!FATAL) poll(); setInterval(poll, 4000); });
