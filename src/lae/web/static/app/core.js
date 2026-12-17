// State from the local server, derived status, text rendering (rich, richBlock, guide rows), formatting,
// the Needs-you model, UI state kept across navigation, and list filtering.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ===== State: one document from the local server (D33) ===== */
let D = null;
// Browser scroll restoration can fire between the workflow script and the router script on a reload.
let lastRoute = '', lastHash = '';
const STATE = null;

/* ===== Derived status ===== */
const ST = {
  confirmed:{label:'Confirmed', tone:'ok'}, stillpassing:{label:'Confirmed · still passing', tone:'ok'}, failing:{label:'Check now fails', tone:'bad'}, evidence:{label:'Checked · evidence attached', tone:'ok'}, reported:{label:'Reported working', tone:'ok'},
  stale:{label:'Worked before later changes', tone:'warn'}, unsaved:{label:'Checked · not saved yet', tone:'warn'}, built:{label:'Built, not checked', tone:'warn'}, recheck:{label:'Needs re-check', tone:'warn'},
  problem:{label:'Problem reported', tone:'bad'}, building:{label:'Being built', tone:'info'}, undone:{label:'Undone', tone:'muted'}, planned:{label:'Planned', tone:'muted'}, notstarted:{label:'Not started', tone:'muted'}
};
const ORDER = ['confirmed','stillpassing','evidence','reported','stale','unsaved','built','recheck','failing','problem','building','undone','planned','notstarted'];
const WORKING = ['confirmed','stillpassing','evidence','reported'];
const AGREE = {agreed:['Agreed','ok'], draft:['Not agreed yet','warn'], changed:['Changed, not agreed again','warn'], learned:['Already built · described by your agent','muted']};
const proposal = r => r.agreement === 'draft' || r.agreement === 'changed';
const allReqs = () => D.features.flatMap(f => f.reqs);
const findReq = id => allReqs().find(r => r.id === id);
/* Mirrors the ordered rules in model.md §6.2. A check counts once its checkpoint commit exists. */
const byDate = (a,b) => a.date < b.date ? -1 : 1;
const checkLogs = id => D.log.filter(l => l.status === 'done' && l.checked.includes(id) && l.checkpoint).sort(byDate);
const lastCheckLog = id => checkLogs(id).at(-1);
const unsavedCheck = id => D.log.filter(l => l.status === 'done' && l.checked.includes(id) && l.stamped && !l.checkpoint).sort(byDate).at(-1);
const evidenceFor = (l, id) => l && l.evidence.find(e => e.covers.includes(id));
const laterChanges = (r, since) => D.log.filter(l => l.checkpoint && l.date > since && !l.delivers.includes(r.id) && (l.files||[]).some(f => (r.paths||[]).includes(f))).sort(byDate);
const recheckLog = (r, since) => D.log.filter(l => l.checkpoint && l.recheck && l.recheck.exit === 0 && l.recheck.covers.includes(r.id) && l.date >= since).sort(byDate).at(-1);
const lastRun = r => { const l = D.log.filter(x => x.checkpoint && ((x.recheck && x.recheck.covers.includes(r.id)) || x.evidence.some(e => e.covers.includes(r.id)))).sort(byDate).at(-1); return l ? {l, e:l.recheck && l.recheck.covers.includes(r.id) ? l.recheck : l.evidence.find(e => e.covers.includes(r.id))} : null; };
function freshness(r, since){ const ch = laterChanges(r, since); if (!ch.length) return 'none'; return recheckLog(r, ch.at(-1).date) ? 'rechecked' : 'stale'; }
let DC = new Map();
function delivery(r){ let v = DC.get(r); if (v === undefined) { v = deliveryRaw(r); DC.set(r, v); } return v; }
function deliveryRaw(r){ return r.status || 'notstarted'; }
const fixedAfterProblem = r => r.confirmed?.problem && WORKING.includes(delivery(r));
function stepStatus(s){
  const logs = D.log.filter(l => l.steps.includes(s.id));
  if (logs.some(l => l.status === 'in-progress')) return ['In progress','info'];
  if (!logs.length) return ['To do','muted'];
  return s.covers.length && s.covers.every(id => lastCheckLog(id)) ? ['Done and checked','ok'] : ['Done, not all checked','warn'];
}

/* ===== Helpers ===== */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Record prose as it was meant: `inline code` as code and **words** in bold; everything else is escaped text. A short
// code stays on one line; a longer one wraps only at its spaces, never after a leading "/" (each word is kept whole,
// so a copied command has no hidden characters).
// A long code breaks only at its spaces, and a long path or dotted name in it only after a "/" (or a "."): each piece
// stays whole, so a narrow card never cuts it off.
const codeWord = w => { if (w.length <= 24) return `<span class="w">${w}</span>`; const sep = w.includes('/') ? '/' : w.includes('.') ? '.' : '';
  return sep ? w.split(sep).map((p, i, all) => `<span class="w">${p}${i < all.length - 1 ? sep : ''}</span>`).join('<wbr>') : w; };
// Short is what reads short: `c` arrives escaped, and "&#39;" is one character on the page.
const codeHtml = c => c.replace(/&(?:#\d+|[a-z]+);/g, '_').length <= 24 ? `<code>${c}</code>` : `<code class="long">${c.split(' ').map(codeWord).join(' ')}</code>`;
// The project's own commands of several words ("/orders list today"), from what its parts say people can do, longest
// first: text that mentions one shows it as one chip, not "/orders" with plain words after it.
let commandsOf = null;
const knownCommands = () => {
  if (commandsOf?.d !== D) commandsOf = {d: D, list: [...new Set(Object.values(D?.comps || {}).flatMap(c =>
    [...String(c.canDo || '').matchAll(/`(\/[a-z][\w-]*(?: [a-z][\w-]*)+)/g)].map(m => m[1])))].sort((a, b) => b.length - a.length)};
  return commandsOf.list; };
// A chip right inside brackets gets no extra room on that side, so "(`x`)" reads as one thing, not "( x )".
// Names joined by a slash with no space (`save`/`load`) may break after the slash, or the run is one unbreakable word.
const rich = s => esc(s).split(/(`[^`\n]+`)/).map((part, i) => i % 2 ? codeHtml(part.slice(1, -1)) : (i && /^\/(?!\s)/.test(part) ? '/<wbr>' + part.slice(1) : part).replace(/\*\*(\S(?:[^*\n]*?\S)?)\*\*/g, '<strong>$1</strong>')).join('')
  .replace(/(^|[\s(“"])(\/[a-z][\w-]*(?: [a-z][\w-]*)*)(?=$|[\s),.;:”"])/g, (m, pre, run) => {
    // The longest run of words that is a command, or the group of one ("/orders admin" for "/orders admin refund").
    const ws = run.split(' '), known = knownCommands(), cmd = ws.map((_, i) => ws.slice(0, ws.length - i).join(' '))
      .find(c => known.some(k => k === c || k.startsWith(c + ' '))) || ws[0];
    return `${pre}<code>${cmd}</code>${run.slice(cmd.length)}`; })
  .replace(/(\(?)<code( class="long")?>(.*?)<\/code>(\)?)/g, (m, open, long, inner, close) => { const cls = [long && 'long', open && 'po', close && 'pc'].filter(Boolean).join(' ');
    return `${open}<code${cls ? ` class="${cls}"` : ''}>${inner}</code>${close}`; });
// An owner's sentence without the code's own names. Agents sometimes name a function or module in a step ("`save_order`
// saves…", "(`nightly_digest`)"); the sentence says it without them, and the names are returned for a Technical detail or
// an "In the code" aside. Commands (`/data edit`), file names, paths and settings (`MONGO_DB_URL`) are what the owner
// uses, so they stay.
const devName = c => /^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*(?:\(\))?$/.test(c) && /_|\.\w|\(\)$/.test(c) && !/^[A-Z0-9_]+$/.test(c)
  && !/\.(?:py|js|mjs|ts|tsx|jsx|md|json|ya?ml|toml|txt|sh|html|css|cfg|ini|lock|env|sql|csv|png|jpe?g|svg)$/i.test(c);
// `commands`: a piece of work's own prose, where the agent also names the tools it ran ("`lae map entrypoints` finds…"):
// those move to the aside too, the sentence keeping "LAE" or "a tool" in their place. A bot's own command (/data) stays.
const toolCmd = c => /^[a-z][\w.-]*(?:\s+[\w./:=-]+)+$/.test(c) && !c.startsWith('/');
function ownerWords(s, {commands = false} = {}){
  const ids = [];
  let t = String(s ?? '').replace(/\s*\((?:\s*(?:and|or|via|in|from|see|,|;)?\s*`[^`]+`)+\s*\)/g, m => { const names = [...m.matchAll(/`([^`]+)`/g)].map(x => x[1]);
    if (!names.every(devName)) return m; ids.push(...names); return ''; });
  t = t.replace(/\s+(?:with|via|using|through|by|calls?|runs?)\s+`([^`]+)`/g, (m, c) => { if (!devName(c)) return m; ids.push(c); return ''; });
  t = t.replace(/`([^`]+)`/g, (m, c, off, all) => { const start = off === 0 || /[.!?]\s*$/.test(all.slice(0, off));
    if (commands && toolCmd(c)) { ids.push(c); return /^lae\s/.test(c) ? 'LAE' : start ? 'A tool' : 'a tool'; }
    if (!devName(c)) return m; ids.push(c); return start ? 'The code' : 'the code'; });
  return [t.replace(/\s+([.,;:])/g, '$1').trim(), [...new Set(ids)]];
}
// The same, rendered, with the names as a quiet aside at the end.
const ownerRich = (s, opts) => { const [t, ids] = ownerWords(s, opts); return rich(t) + (ids.length ? ` <span class="incode">In the code: ${ids.map(x => codeHtml(esc(x))).join(', ')}</span>` : ''); };
const richBlock = s => { let out = '', list = null, fence = null, said = '';
  const li = x => `<li>${rich(x.text)}${x.sub.length ? `<ul class="blocklist">${x.sub.map(y => `<li>${rich(y)}</li>`).join('')}</ul>` : ''}</li>`;
  const flush = () => { if (list) out += `<${list.type} class="blocklist rb">${list.items.map(li).join('')}</${list.type}>`; list = null; };
  for (const l of String(s ?? '').split('\n')) {
    if (fence) { if (/^\s*```/.test(l)) { out += cmdBlock(fence, said); fence = null; } else if (l.trim()) fence.push(l.trim()); continue; }
    if (/^\s*```/.test(l)) { flush(); fence = []; continue; }
    if (!l.trim()) { flush(); continue; }
    const m = l.match(/^(\s*)([-*]|\d+[.)])\s+(.*)$/);
    if (m && m[1].length >= 2 && list) { list.items.at(-1).sub.push(m[3]); continue; }
    if (m) { const type = /\d/.test(m[2]) ? 'ol' : 'ul'; if (list && list.type !== type) flush(); list = list || {type, items:[]}; list.items.push({text:m[3], sub:[]}); continue; }
    flush(); const h = l.match(/^#{1,6}\s+(.*)$/);
    said = bare(h ? h[1] : l.trim()).replace(/[:.]$/, '');
    out += h ? `<h4 class="rb">${rich(h[1])}</h4>` : `<p class="rb">${rich(l.trim())}</p>`;
  }
  flush(); return out; };
// A block of commands, as a terminal takes them: each command once with its "$" (drawn by CSS, so copying gives
// commands that run), a line that continues one (after "\") indented without it, a "#" note as it is.
// `said`: what the commands do (the line before them), so each block's Copy says which commands it copies.
function cmdBlock(lines, said = ''){
  let html = '', cont = false;
  for (const c of lines) { const note = c.startsWith('#'), kind = note ? 'note' : cont ? 'cont' : 'cmd';
    // Each word whole (a flag like --max-connections=200 never splits at its hyphens); lines wrap only at spaces.
    // A closing "\" stays with the word before it, never wrapped onto a line of its own.
    html += `<span class="${kind}">${c.replace(/ \\$/, '\u00a0\\').split(' ').map(w => `<span class="w">${esc(w).replace(/\u00a0/g, ' ')}</span>`).join(' ')}</span>`; cont = !note && /\\$/.test(c); }
  return `<div class="cmdwrap rb"><pre class="cmds">${html}</pre>${iconButton('copy', said ? `Copy the commands: ${esc(said)}` : 'Copy commands', 'data-copy-cmds="1"')}</div>`;
}
// A guide section written as labelled paragraphs or items ("**Runtime.** Python 3.12", "- **Settings:** …"): a row per
// label, the label in a narrow column and one plain sentence beside it; everything else the agent wrote for that label
// (versions, paths, lists) behind Details, so the section reads in seconds. Text without two labels stays as written.
const LABEL = /^(?:[-*]\s+)?\*\*([^*\n]{1,40}?)[.:]?\*\*\s*[.:,;]?\s*(.*)$/;
const LIST_ITEM = /^\s*(?:[-*]|\d+[.)])\s+(.*)$/;
// A paragraph's first sentence: up to a full stop outside code and brackets ("3.12.10", "e.g." don't end it).
function firstSentence(p){
  let depth = 0, code = false;
  for (let i = 0; i < p.length; i++) {
    const c = p[i];
    if (c === '`') code = !code;
    else if (code) continue;
    else if (c === '(') depth++;
    else if (c === ')') depth = Math.max(0, depth - 1);
    else if (!depth && '.!?'.includes(c) && (i === p.length - 1 || /\s/.test(p[i + 1])) && !/\b(?:e\.g|i\.e|etc|vs)$/i.test(p.slice(0, i))) return p.slice(0, i + 1);
  }
  return p;
}
const withoutAsides = s => s.replace(/\s*\((?:[^()`]|`[^`]*`)*\)/g, '').replace(/\s+([.,;:])/g, '$1');
// What a list item is about: the words before its explanation ("`MONGO_DB_URL` — the MongoDB address" → `MONGO_DB_URL`).
const itemName = t => t.split(/\s+[—–-]\s+|:\s|\s\(/)[0].trim();
const topItems = lines => lines.filter(l => !/^\s{2}/.test(l)).map(l => l.match(LIST_ITEM)).filter(Boolean).map(m => itemName(m[1]));
// [lead, rest]: the plain sentence a row leads with, and the rest of what was written for it (nothing is dropped).
function leadOf(md){
  const lines = md.split('\n'), first = lines.findIndex(l => l.trim());
  if (first < 0) return ['', ''];
  if (LIST_ITEM.test(lines[first])) return [topItems(lines).join(', ') + '.', md];
  let end = first; while (end + 1 < lines.length && lines[end + 1].trim() && !LIST_ITEM.test(lines[end + 1])) end++;
  const para = lines.slice(first, end + 1).join(' ').trim(), sentence = firstSentence(para), after = lines.slice(end + 1);
  let lead = withoutAsides(sentence);
  let asides = lead === sentence ? '' : [...sentence.matchAll(/\(((?:[^()`]|`[^`]*`)*)\)/g)].map(m => cap(m[1].trim()).replace(/([^.!?])$/, '$1.')).join(' ');
  // A sentence that is all brackets ("**Settings** (all in a .env file):" before a list) leads with what they say,
  // never with the ":" left over.
  if (!/[\p{L}\p{N}]/u.test(lead)) { lead = asides; asides = ''; }
  const restPara = [asides, para.slice(sentence.length).trim()].filter(Boolean).join(' ');
  // "Names only:" followed by a list leads with the names.
  if (/:$/.test(lead) && !restPara) { const names = topItems(after); if (names.length) lead += ' ' + names.join(', ') + '.'; }
  return [lead, [restPara, ...after].join('\n').trim()];
}
function guideBlock(s){
  if (/^\s*```/m.test(s)) return richBlock(s);
  const lead = [], rows = [];
  for (const line of String(s ?? '').split('\n')) {
    const m = !/^\s/.test(line) && line.match(LABEL);
    if (m) rows.push({label:m[1].trim(), item:/^[-*]\s/.test(line), lines:m[2] ? [cap(m[2])] : []});
    else if (rows.length) rows.at(-1).lines.push(rows.at(-1).item ? line.replace(/^\s{2,4}(?=[-*]|\d+[.)])/, '') : line);
    else lead.push(line);
  }
  if (rows.length < 2) {
    // One long paragraph without labels (Going live, often) leads with its first sentence too; the rest behind Details.
    const para = !/^\s*(?:[-*]|\d+[.)])\s/m.test(s) && String(s ?? '').trim().split(/\n\s*\n/).length === 1 && String(s ?? '').length > 280;
    const [first, rest] = para ? leadOf(String(s)) : ['', ''];
    return rest ? `<p class="rb">${rich(first)}</p>${disclosure('Details', richBlock(rest))}` : richBlock(s);
  }
  const row = r => { const [first, rest] = leadOf(r.lines.join('\n'));
    return `<div class="lrow"><dt>${rich(r.label)}</dt><dd><p class="rb">${rich(first)}</p>${rest ? `${disclosure('Details', richBlock(rest))}` : ''}</dd></div>`; };
  return `${richBlock(lead.join('\n'))}<dl class="lrows rb">${rows.map(row).join('')}</dl>`;
}
// Link only an exact file already available in Files. A prose mention must not create a remote URL.
const fileAddress = file => `#/map/files/open/${encodeURIComponent(file)}`;
function mappedFile(file) {
  if (!DC.has('knownFiles')) DC.set('knownFiles', new Set([
    ...Object.values(D.comps).flatMap(c => c.files), ...(D.mapFiles?.unmapped || [])
  ]));
  return DC.get('knownFiles').has(file);
}
function fileRefs(s) {
  return fileCode(s).split(/(`[^`\n]+`)/).map((token, i) => {
    if (!(i % 2)) return rich(token);
    const file = token.slice(1, -1);
    return mappedFile(file) ? `<a href="${fileAddress(file)}">${rich(token)}</a>` : rich(token);
  }).join('');
}
// A file named in an agent's sentence (docs/architecture.md, AGENTS.md) shows as code, as the owner sees paths elsewhere.
const fileCode = s => String(s ?? '').split(/(`[^`\n]+`)/).map((p, i) => i % 2 ? p : p.replace(/(^|[\s(])((?:[\w.-]+\/)*[\w-]+\.(?:md|py|js|mjs|ts|json|ya?ml|toml|txt|sh|html|css|cfg|ini))(?=$|[\s),;:]|\.(?:\s|$))/g, '$1`$2`')).join('');
// The agent writes the guide's sections in the project's brief; on this page the brief is the guide.
const asGuide = s => String(s ?? '').replace(/\b([Tt])his brief\b/g, '$1his guide').replace(/\b([Tt])he brief\b/g, '$1he guide');
// What a project needs to run names its settings: a name written without backticks (MAIL_API_KEY) still shows as code.
const envCode = s => String(s ?? '').split(/(`[^`\n]+`)/).map((p, i) => i % 2 ? p : p.replace(/\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b/g, '`$&`')).join('');
// The same words where markup can't go (an attribute, an accessible name, a select's option): without the backticks.
const bare = s => String(s ?? '').replaceAll('`', '').replaceAll('**', '');
// Rendered markup's words, for an accessible name (entities stay escaped).
const plainOf = html => String(html ?? '').replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
const fmtTime = iso => new Date(iso).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'});
// One way to say when something happened: "Today, 10:04", "4 Dec, 10:04" (with the year when it isn't this one); in a
// narrow time column (`stacked`) the day and the time take a line each. A bare time only under a heading naming the day.
const fmtAt = (iso, stacked) => `${String(iso).slice(0, 10) === String(D.now).slice(0, 10) ? 'Today' : fmtShort(iso)}${stacked ? '<br>' : ', '}${fmtTime(iso)}`;
const fmtShort = iso => { const d = new Date(iso); return d.toLocaleDateString('en-GB', d.getFullYear() === new Date(NOW).getFullYear() ? {day:'numeric',month:'short'} : {day:'numeric',month:'short',year:'numeric'}); };
let NOW = Date.now();
function ago(iso){ const d = Math.floor((NOW - Date.parse(iso)) / 864e5); return d < 1 ? 'today' : d < 2 ? 'yesterday' : d < 14 ? `${d} days ago` : d < 60 ? `${Math.round(d / 7)} weeks ago` : d < 365 ? `${Math.round(d / 30)} months ago` : d < 730 ? 'over a year ago' : `over ${Math.floor(d / 365)} years ago`; }
const when = iso => ['today','yesterday'].includes(ago(iso)) ? ago(iso) : `${fmtShort(iso)}, ${ago(iso)}`;
const onText = o => o === 'live' ? ' · on the live version' : o === 'local' ? ' · on your computer' : '';
const waitText = iso => !iso || (NOW - Date.parse(iso)) < 3 * 864e5 ? '' : ` · waiting ${ago(iso).replace(' ago', '')}`;
const ymdOf = t => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`;
// Normalize an explicit instant for display and day/month grouping without changing the saved record.
function readerTime(when) {
  if (!when) return '';
  if (/^\d{4}-\d\d-\d\d$/.test(when)) return when;
  const t = new Date(when);
  if (!Number.isFinite(t.getTime())) return '';
  const clock = [t.getHours(),t.getMinutes(),t.getSeconds()].map(x=>String(x).padStart(2,'0')).join(':');
  return ymdOf(t)+'T'+clock;
}
const historyTime = r => readerTime(r.when ?? r.at ?? r.date);
const monthOfWork = r => historyTime(r).slice(0,7);
const fmtDay = d => { const y = String(new Date(NOW).getFullYear()), day = new Date(d + 'T12:00'), short = day.toLocaleDateString('en-GB', d.startsWith(y) ? {day:'numeric',month:'long'} : {day:'numeric',month:'long',year:'numeric'});
  return `${d === ymdOf(new Date(NOW)) ? 'Today' : d === ymdOf(new Date(NOW - 864e5)) ? 'Yesterday' : day.toLocaleDateString('en-GB', {weekday:'long'})}, ${short}`; };
// Below 1080 px a list and its selected record stack in one column (the CSS breakpoint for .ld and .mapgrid).
const single = () => matchMedia('(max-width: 1080px)').matches;
const PHONE = '(max-width: 760px), (max-height: 500px) and (pointer:coarse)';
const feat = slug => D.features.find(f => f.slug === slug);
const featOfId = id => D.features.find(f => id.startsWith(f.key + '-'));
const reqLink = id => { const f = featOfId(id); return f ? `<a class="id" href="#/features/${f.slug}/req/${id}">${id}</a>` : esc(id); };
const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + 's')}`;
const sourceText = s => { if (s.agent) return chip('Agent assumption', 'warn'); if (s.chat) return esc(s.chat); const x = D.sources.find(y => y.id === s.note);
  return `${esc(x?.label || s.who)}: <a href="#/notes/${esc(s.note)}">${rich(x?.title ?? s.note)}</a>`; };
function counts(f){ const c = Object.fromEntries(ORDER.map(k => [k,0])); f.reqs.forEach(r => c[delivery(r)]++); return c; }
const working = c => WORKING.reduce((n,k) => n + c[k], 0);
const badFeature = f => D.errors.unreadable && D.errors.unreadable.feature === f.slug;
const openQs = () => D.features.flatMap(f => (f.questions||[]).filter(q => q.status === 'open').map(q => ({q, f})));
const REASON = {given:['Reason given at the time','muted'], 'added-later':['Your reason · added later','muted'], 'agent-draft':['Agent draft · added later','warn'], unknown:['Original reason unknown','warn'], study:['From the study','muted']};
// A decision adopted from a study says who adopted it (studies.md §5).
const reasonLabel = d => d.reason === 'study' ? `From the study, adopted by ${d.reasonBy === 'you' ? 'you' : d.reasonBy === 'client' ? esc(D.project.client || 'your client') : esc(d.reasonBy)}` : REASON[d.reason][0];
/* ===== Needs-you model ===== */
/* One item per card on the Needs you page, in the order of web-app.md §3. The sidebar count is items.length. */
const needKey = it => it.kind + ':' + (it.q?.id || it.p?.key || it.fl?.id || it.wf?.id || it.f?.slug || it.r?.id || it.st?.slug || it.d?.id || '');
// The page's groups, in its order. Within a group the most urgent card leads, so Home's first four cards are the
// page's first four, in the same order.
const NEED_GROUP = {blocked:-1, question:0, client:1, plan:2, agree:2, study:2, workflow:2, decision:2, retry:3, try:3, trygroup:3, flow:4, flows:4, proc:4, procs:4, ack:4, playbook:4, learned:4, reasons:4, read:4};
const blocks = it => it.kind === 'question' ? it.q.affects.some(id => { const r = findReq(id); return r && ['building','planned'].includes(delivery(r)); }) || it.f.status === 'building' : it.kind === 'client' ? it.qs.some(x => blocks({kind:'question', ...x})) : it.kind === 'plan';
function needSince(it){ return it.kind === 'question' ? it.q.asked : it.kind === 'plan' ? it.p.draftedAt : ['flow','proc'].includes(it.kind) ? it.fl.draft.writtenAt : ['flows','procs'].includes(it.kind) ? it.list.map(fl => fl.draft.writtenAt).sort()[0] : it.kind === 'client' ? it.qs.map(x => x.q.asked).filter(Boolean).sort()[0] : ['retry','try','blocked'].includes(it.kind) ? D.log.filter(l => l.delivers.includes(it.r.id)).map(l => l.date).sort().at(-1) : it.kind === 'playbook' ? it.since : ['study','read'].includes(it.kind) ? it.st.written : it.kind === 'workflow' ? it.wf.waiting.at : it.kind === 'decision' ? it.d.iso : it.kind === 'learned' ? (D.adoption && D.adoption.joinedIso) : null; }
function needs(){
  const items = [], q = openQs();
  q.filter(x => x.q.for !== 'client').forEach(x => items.push({kind:'question', ...x}));
  D.plans.filter(p => p.status === 'waiting').forEach(p => items.push({kind:'plan', p}));
  // System flows are checked under How it works, documented procedures under Workflows: each card leads to its own.
  const fls = systemFlows().filter(fl => fl.draft && fl.steps.length); if (fls.length > 1) items.push({kind:'flows', list:fls}); else fls.forEach(fl => items.push({kind:'flow', fl}));
  const prs = procedures().filter(fl => fl.draft && fl.steps.length); if (prs.length > 1) items.push({kind:'procs', list:prs}); else prs.forEach(fl => items.push({kind:'proc', fl}));
  // A choice waits for the owner's go-ahead; an explain study is only to read.
  (D.studies || []).filter(x => x.status === 'ready').forEach(st => items.push({kind:st.explain ? 'read' : 'study', st}));
  WFS().filter(wf => wf.waiting).forEach(wf => items.push({kind:'workflow', wf}));
  // A decision your agent recommends waits for your yes, unless you've said "Not this" and the agent hasn't answered.
  D.decisions.filter(d => d.status === 'proposed' && !d.notThis.length).forEach(d => items.push({kind:'decision', d}));
  D.features.filter(f => f.draftChanges && !(f.questions||[]).some(x => x.status === 'open')).forEach(f => items.push({kind:'agree', f}));
  allReqs().filter(fixedAfterProblem).forEach(r => items.push({kind:'retry', r}));
  // One you already said works waits under "what your agent recorded", not here as "nobody has tried it yet".
  const tries = allReqs().filter(r => ['evidence','reported'].includes(delivery(r)) && !fixedAfterProblem(r) && r.feature.status === 'building' && !pendingSaid(r));
  D.features.forEach(f => { const mine = tries.filter(r => r.feature === f); if (mine.length > 2) items.push({kind:'trygroup', f, n:mine.length}); else mine.forEach(r => items.push({kind:'try', r})); });
  allReqs().filter(r => delivery(r) === 'built' && r.blockedBy).forEach(r => items.push({kind:'blocked', r}));
  const cq = q.filter(x => x.q.for === 'client'); if (cq.length) items.push({kind:'client', qs:cq});
  const open = D.adoption ? D.adoption.learned.filter(l => l.state === 'open').length : 0; if (open) items.push({kind:'learned', n:open});
  // An approval that installed something comes first: the others only record what was said.
  const workflowReceipt = kind => kind === 'workflow-approve' || kind === 'workflow-install';
  const ack = (D.acks || []).slice().sort((a, b) => workflowReceipt(b.kind) - workflowReceipt(a.kind));
  if (ack.length) items.push({kind:'ack', list:ack, since:D.acks.map(a => a.at).sort()[0]});
  const pb = D.playbook ? D.playbook.proposals.filter(p => p.state === 'open') : []; if (pb.length) items.push({kind:'playbook', n:pb.length, since:pb[0].when});
  if (missingReasons().length) items.push({kind:'reasons', n:missingReasons().length});
  return items.filter(it => !UI.deferred.has(needKey(it))).map((it, i) => ({it, i, g:NEED_GROUP[it.kind], b:blocks(it) ? 0 : 1, t:needSince(it) || '9999'}))
    .sort((x, y) => x.g - y.g || x.b - y.b || (x.t < y.t ? -1 : x.t > y.t ? 1 : 0) || x.i - y.i).map(x => x.it);
}
const missingReasons = () => D.decisions.filter(d => d.reason === 'unknown');

/* ===== UI state (preserved across navigation) ===== */
const FLOWS_PER_PAGE = 24;
const UI = {
  coll:{
    activity:{q:'', sort:'date', dir:'desc', type:'all', month:'all', feature:'all'},
    history:{q:'', sort:'date', dir:'desc'},
    incidents:{q:'', sort:'date', dir:'desc', status:'all'},
    flows:{q:'', sort:'title', dir:'asc', group:'all'},
    decisions:{q:'', sort:'date', dir:'desc', status:'all', month:'all', reason:'all', by:'all', feature:'all'},
    reqs:{q:'', sort:'id', dir:'asc', status:'all', feature:'all', agreement:'all'}
  },
  flowLimit:FLOWS_PER_PAGE, visit:false, since:null, sent:null, ackConfirm:null, cam:{}, mapSel:{}, mapView:matchMedia('(max-width: 599px)').matches ? 'list' : 'canvas', deferred:new Set(), studyStep:{}, studyAll:{}, studyPick:{}, studyAside:null, decNot:null, openReqs:new Set(), drafts:{}, mapActive:false, undoOpen:null,
  openQ:new Set(), answeredHere:new Set(), answeredOn:'', openGroups:{}, shots:{}, review:{}, collSheet:{}, reqFilter:{}, reqLimit:{}, actLimit:20, histLimit:30, incidentLimit:20, allLimit:50, decLimit:30, historyFilter:null, showReplaced:false, showRetired:false, learnedAll:false
};
// A study's chosen step, and Show all steps, are kept in the browser tab: a refresh keeps them, as a workflow's page does.
const STUDYKEEP = 'lae-studies';
try { const kept = JSON.parse(sessionStorage.getItem(STUDYKEEP) || '{}'); UI.studyStep = kept.step || {}; UI.studyAll = kept.all || {}; } catch {}
const studyKeep = () => { try { sessionStorage.setItem(STUDYKEEP, JSON.stringify({step:UI.studyStep, all:UI.studyAll})); } catch {} };
// An edit belongs to one record, not its position in a list or the shared form id used in reviews.
// Workflow notes have their own store. Nothing here leaves the current tab.
function formKey(f){
  if (f.id === 'search-refine') return null;  // A URL owns its query; it isn't a draft to restore on Back.
  if (f.id === 'settings') return null;  // Settings save on change; a reload must show the live choices.
  const d = f.dataset;
  if (d.q) return 'q:' + d.q;
  if (d.problem) return 'p:' + d.problem;
  if (d.changesForm) return 'c:' + d.changesForm;
  if (d.worksForm) return 'w:' + d.worksForm;
  if (d.agree) return 'a:' + d.agree;
  if (d.fstage) return 'stage:' + d.fstage;
  if (d.learnNote) return 'learn:' + d.learnNote;
  if (d.dec) return 'decision:' + d.dec;
  if (d.study) return 'aside:' + d.study;
  if (d.studyAsk) return `ask:${d.studyAsk}:${d.step}`;
  if (f.id === 'review-form') return 'reason:' + f.querySelector('[data-reason]').dataset.reason;
  return f.id ? 'id:' + f.id : null;
}
function clearDraft(f){
  const k = formKey(f);
  if (!k) return;
  delete UI.drafts[k]; delete UI.shots[k]; f.dataset.saved = '1'; draftWarning();
}
function draftControls(f){
  return [...f.querySelectorAll('input:not([type=file]):not([type=hidden]),textarea,select')];
}
function draftField(el){
  return JSON.stringify([el.type, el.id || el.name, el.type === 'radio' || el.type === 'checkbox' ? el.value : '']);
}
function draftDefault(el){
  return el.type === 'radio' || el.type === 'checkbox' ? el.defaultChecked
    : el.tagName === 'SELECT' ? ([...el.options].find(o => o.defaultSelected) || el.options[0])?.value
    : el.defaultValue;
}
// Guard an explicit reload/tab close only while something would actually be lost.
// The browser chooses whether to ask. No private draft text is written to storage.
function warnLostDraft(e) {
  e.preventDefault();
  e.returnValue = true;
}
function draftWarning() {
  const dirty = Object.values(UI.drafts).some(d => d.edits.size) || Object.keys(UI.shots).length;
  if (dirty) window.addEventListener('beforeunload', warnLostDraft);
  else window.removeEventListener('beforeunload', warnLostDraft);
}
function saveDraft(f) {
  const k = formKey(f);
  if (!k || f.dataset.saved) return;
  const edits = new Map();
  for (const el of draftControls(f)) {
    const value = el.type === 'radio' || el.type === 'checkbox' ? el.checked : el.value;
    if (value !== draftDefault(el)) edits.set(draftField(el), value);
  }
  const expandable = f.dataset.problem || f.dataset.changesForm || f.dataset.worksForm;
  if (edits.size || (expandable && !f.hidden)) UI.drafts[k] = {edits, hidden:f.hidden, subject:f.dataset.subject};
  else delete UI.drafts[k];
}
function saveDrafts(){
  for (const f of document.querySelectorAll('#main form')) saveDraft(f);
  draftWarning();
}
document.addEventListener('input', e => {
  const f = e.target.form;
  if (f?.closest('#main')) { saveDraft(f); draftWarning(); }
});
function restoreDrafts(){
  for (const f of document.querySelectorAll('#main form')) {
    const draft = UI.drafts[formKey(f)];
    if (!draft) continue;
    for (const el of draftControls(f)) {
      const key = draftField(el);
      if (!draft.edits.has(key)) continue;
      const value = draft.edits.get(key);
      if (el.type === 'radio' || el.type === 'checkbox') el.checked = value;
      else if (el.tagName !== 'SELECT' || [...el.options].some(o => o.value === value)) el.value = value;
    }
    if (f.dataset.q) {
      // Keep draft text when the agent revises a question, but never silently submit a new default.
      const picked = f.querySelector('input[type=radio]:checked');
      if (draft.subject !== f.dataset.subject) {
        if (picked) picked.checked = false;
        f.insertAdjacentHTML('afterbegin', '<p class="note-amber" role="status">The question changed. Choose an answer again.</p>');
      } else if (picked) picked.dispatchEvent(new Event('change', {bubbles:true}));
    }
    if (f.dataset.problem || f.dataset.changesForm || f.dataset.worksForm) f.hidden = draft.hidden;
    if (f.dataset.worksForm) document.querySelector(`[data-works="${f.dataset.worksForm}"]`)?.setAttribute('aria-expanded', !f.hidden);
  }
}
// The owner is in the middle of something: a field has focus, or a form holds input that isn't saved yet.
function editing(){
  const a = document.activeElement;
  if (a && a.closest('#main') && a.matches('input,textarea,select')) return true;
  if (Object.keys(UI.shots).length) return true;
  // A choice list nobody touched shows the option marked selected, or else its first one, without marking it chosen.
  return [...document.querySelectorAll('#main form')].some(f => [...f.elements].some(el => el.type === 'file' ? el.files.length > 0
    : el.type === 'radio' || el.type === 'checkbox' ? el.checked !== el.defaultChecked
    : el.tagName === 'SELECT' ? el.selectedIndex !== Math.max(0, [...el.options].findIndex(o => o.defaultSelected))
    : ['INPUT','TEXTAREA'].includes(el.tagName) && el.value !== el.defaultValue));
}
// Where the focus is, so a redraw can put it back: a field by its id or its place in its form, a button by its data.
function focusOf(){
  const el = document.activeElement;
  if (!el || !el.closest('#main') || el.id === 'main') return null;
  const form = el.closest('form'), data = Object.keys(el.dataset)[0];
  return {id:el.id, form:form && formKey(form), i:form ? [...form.elements].indexOf(el) : -1, start:el.selectionStart, end:el.selectionEnd,
    sel:data ? `${el.tagName}[data-${data.replace(/[A-Z]/g, c => '-' + c.toLowerCase())}="${CSS.escape(el.dataset[data])}"]`
      : el.matches('a[href]') ? `a[href="${CSS.escape(el.getAttribute('href'))}"]` : null};
}
function refocus(f){
  if (!f) return;
  const form = f.form && [...document.querySelectorAll('#main form')].find(x => formKey(x) === f.form);
  const el = (f.id && document.getElementById(f.id)) || (form && form.elements[f.i]) || (f.sel && document.querySelector('#main ' + f.sel));
  if (!el || el.disabled || el.closest('[hidden]')) return;
  el.focus({preventScroll:true});
  if (f.start != null) try { el.setSelectionRange(f.start, f.end); } catch {}
}
let COLL;
function buildColl(){ COLL = {
  activity:{sorts:[['date','Date'],['type','Type'],['title','Title']], filters:[['type','Type',[['all','All types'],...[...new Set(D.log.map(l => l.type))].sort().map(t => [t, t])]],['month','Month',[['all','All months'],...[...new Set(D.log.map(monthOfWork).filter(Boolean))].sort().reverse().map(m => [m, monthName(m)])]],['feature','Feature',[['all','All features'],...D.features.map(f => [f.slug, f.title])]]], label:'activity', noun:['piece of work','pieces of work']},
  decisions:{sorts:[['date','Date'],['title','Title']], filters:[
    ['status','Status',[['all','All statuses'],['proposed','Proposed'],['accepted','Accepted'],['withdrawn','Withdrawn'],['replaced','Replaced'],['rejected','Rejected']],true],
    ['month','Month',[['all','All months'],...[...new Set(D.decisions.map(decisionMonth).filter(Boolean))].sort().reverse().map(m => [m, monthName(m)]),...(D.decisions.some(d => !decisionDay(d)) ? [['undated','Undated']] : [])],true],
    ['reason','Reason',[['all','All reasons'],['given','Given at the time'],['study','From a study'],['added-later','Added later'],['agent-draft','Agent draft'],['unknown','Original reason unknown']],true],
    ['by','Source',[['all','All sources'],['agent','Agent'],['you','You'],['client',D.project.client || 'Client'],['found','Project records'],['team','Team'],['unknown','Unknown source']],true],
    ['feature','Feature',[['all','All features'],...D.features.map(f => [f.slug, f.title])],true]], label:'decisions', noun:['decision'], alwaysFilter:true},
  reqs:{sorts:[['id','ID'],['status','Status'],['feature','Feature']], filters:[['status','Status',[['all','All statuses'],...ORDER.map(k => [k, ST[k].label])]],['feature','Feature',[['all','All features'],...D.features.map(f => [f.slug, f.title])]],['agreement','Agreed or not',[['all','Agreed or not'],['agreed','Agreed'],['draft','Not agreed yet'],['changed','Changed since agreed'],['learned','Built before LAE']]]], label:'requirements', noun:['requirement']},
  history:{sorts:[['date','Date'],['title','Title']], filters:[], label:'history', noun:['item']},
  incidents:{sorts:[['date','Date'],['title','Title']], filters:[['status','Status',[['all','All'],['open','Open'],['closed','Closed']]]], label:'incidents', noun:['incident'], alwaysFilter:true}
};
  // A filter offers only values the records have, and a filter with one value left offers no choice, so it goes.
  const has = {activity:[D.log, {type:l => l.type, month:monthOfWork, feature:l => l.feature}], decisions:[D.decisions, {status:d => d.status, month:d => decisionMonth(d) || 'undated', reason:d => d.reason, by:d => d.by, feature:d => d.feature}],
    reqs:[allReqs(), {status:delivery, feature:r => r.feature.slug, agreement:r => r.agreement}]};
  for (const [kind, [items, of]] of Object.entries(has)) COLL[kind].filters = COLL[kind].filters.map(([k, l, opts, asSelect]) => { const seen = new Set(items.map(of[k]));
    return [k, l, opts.filter(([v]) => v === 'all' || seen.has(v)), asSelect]; }).filter(([, , opts]) => opts.length > 2);
}
function collApply(kind, items, fields){
  const s = UI.coll[kind], q = s.q.trim().toLowerCase();
  let out = items.filter(it => (!q || fields.text(it).toLowerCase().includes(q)) && COLL[kind].filters.every(([k]) => s[k] === 'all' || fields[k](it) === s[k]));
  if (fields.sort) return out.sort(fields.sort);
  const key = fields.sortKey[s.sort];
  out.sort((a,b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * (s.dir === 'asc' ? 1 : -1); });
  return out;
}
// Text for a list row that links to its record: up to `max` letters, cut after a whole word (never "and…") with "…".
// Backticks are kept paired, so a cut never leaves half a code chip.
function wordCut(s, max){
  if (s.length <= max) return s;
  let cut = s.slice(0, max); cut = cut.slice(0, cut.lastIndexOf(' '));
  for (let was = ''; was !== cut;) { was = cut; cut = cut.replace(/[,;:\s]+$/, '').replace(/\s+(?:and|or|but|so|the|a|an|to|of|with|for|in|on|at|by)$/i, ''); }
  if ((cut.match(/`/g) || []).length % 2) cut = cut.slice(0, cut.lastIndexOf('`')).trim();
  return cut + '…';
}
// A note's first clause, if it fits about one row (56 letters), else cut to it; "…" says there is more.
const shortClause = s => { const first = s.split(/[;:.](?=\s|$)/)[0].trim();
  return first.length > 140 ? wordCut(first, 140) : first + (first.length < s.replace(/\.$/, '').trim().length ? '…' : ''); };
const cap = t => t ? t[0].toUpperCase() + t.slice(1) : '';
const lc = t => t ? t[0].toLowerCase() + t.slice(1) : '';
const notFound = () => `<div class="page"><h1>Page not found</h1>${emptyCard('Nothing is at this address. It may have moved or been removed.', action('Go home', { href: '#/home' }))}</div>`;
