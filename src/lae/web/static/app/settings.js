// Settings.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* A client note's own page, under Features: what was said, and what each quote became. */
function vNote(id){
  const s = D.sources.find(x => x.id === id); if (!s) return notFound();
  return `<div class="page"><a class="crumb" href="#/features">${icon('back')}Features</a><div class="head"><div><h1>${rich(s.title)}</h1><p class="meta" style="margin-top:8px">${icon('note', 'i')}<span>${noteMeta(s)}</span></p></div></div>
  <section class="panel detail">${s.summary ? `<p class="soft" style="font-size:16px;margin-top:0">${rich(s.summary)}</p>` : ''}
    ${s.quotes.length ? `<section><h3>What was said, and what it became</h3><ul class="list flat">${s.quotes.map(quoteRow).join('')}</ul></section>` : '<p class="soft">No quotes were written down from it.</p>'}</section></div>`;
}
function vSettings(){
  const st = D.settings, theme = document.documentElement.dataset.theme || 'auto';
  // Each setting: its name and what the current choice means, beside the choices.
  const setting = (name, title, cur, opts) => { const on = opts.find(o => o[0] === cur) || opts[0];
    return `<div class="setting"><h2 id="set-${name}">${title}</h2>${segc(name, on[0], opts, 'set-' + name)}${on[2] ? `<p class="hint">${on[2]}</p>` : ''}</div>`; };
  const info = (title, text) => `<div class="setting info"><h2>${title}</h2><p class="small soft">${text}</p></div>`;
  return `<div class="page"><div class="head"><h1>Settings</h1></div>
  <form class="panel" id="settings" novalidate style="max-width:760px">
    ${setting('recording', 'Recording', st.recording, [['assisted', 'Assisted', 'Your agent writes things up at natural pauses.'], ['on-request', 'On request', 'Only when you ask.'], ['paused', 'Paused', 'Nothing new is recorded.']])}
    ${setting('checkpoints', 'Checkpoints', st.checkpoints, [['auto', 'Automatic', 'After each finished piece of work. Recommended.'], ['ask', 'Ask me first', 'Your agent asks in the chat before saving one.'], ['off', 'Off', 'Changes can’t be undone from here.']])}
    ${setting('planFor', 'Ask for a plan', st.planFor, [['medium', 'Medium and up', 'Before medium and larger changes; small fixes go ahead without one. Recommended.'], ['large', 'Large only', 'Before large changes; small and medium ones go ahead without one.'], ['small', 'Every change', 'Before every change, even a small fix.'], ['off', 'Off', 'Plans are available when you ask.']])}
    ${setting('backup', 'Backup', st.backup, [['on', 'Copy to GitHub', 'Each checkpoint is copied to GitHub.', !st.remote], ['off', 'Off', st.remote ? 'Only on this computer.' : 'Only on this computer. To copy it to GitHub, ask your agent: “Back up my project to a private GitHub repository.”']])}
    ${!D.project.client ? '' /* a client's originals only matter with a client */ : setting('originals', 'Client originals', st.originals || 'local', [['local', 'This computer only', 'Recommended. Copy them somewhere safe; a lost laptop loses them.'], ['project', 'In the project', 'Anyone who can see the project can read them.']])}
    ${setting('theme', 'Appearance', theme, [['light', 'Light'], ['auto', 'Match system'], ['dark', 'Dark']])}
    ${info('You and the people on this project', D.people.map(p => { const you = p.name === D.project.owner, role = p.role === 'builder' ? 'the owner' : esc(p.role);
      return `${you ? 'You' : `<strong>${esc(p.name)}</strong>`} — ${role.replace(/^the /, '')}${p.approves && p.approves.length ? `; ${you ? 'you approve' : 'approves'} ${esc(p.approves.join(' and '))}` : ''}`; }).join('<br>') || `On this computer you are <strong>${esc(D.project.owner)}</strong>.`)}
    ${info('Places', st.places && st.places.length ? st.places.map(p => `${esc(p.name === 'live' ? 'Live version' : p.name)}: ${esc(p.url || 'no address yet')}${p.branch ? ` (released from ${esc(p.branch)})` : ''}`).join(' · ') : D.guide.live ? 'Where it runs is described in the <a href="#/guide/g-live">Project guide, Going live</a>.' : 'None yet. Your agent adds where it runs the first time it goes live.')}
  </form></div>`;
}
