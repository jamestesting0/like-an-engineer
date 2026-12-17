// How it works: the map's model, a part's details, map levels and the canvas.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

/* ----- map ----- */
// One level at a time (web-app.md, How it works): a part's parts as boxes, their connections rolled up from the parts
// inside them, and the parts outside it that connect in, faded. maplayout.js places them after the boxes are
// measured, so no title or summary is ever cut. A part without parts inside opens to its files.
const parentOf = id => { const p = D.comps[id]?.parent; return p && D.comps[p] ? p : 'root'; };
function children(id){ return Object.keys(D.comps).filter(k => parentOf(k) === id); }
// The part and the parts around it, outermost first. A parent loop (`lae check` reports it) still ends.
function lineage(id){ const out = []; for (let x = id; x && x !== 'root' && !out.includes(x); x = parentOf(x)) out.unshift(x); return out; }
// Where a level of the map is: the whole system, or a part's level under #/map/part/, so a part called "files" or
// "flows" never meets the tabs of those names (old #/map/<id> links still arrive). `sel`: the part selected there.
const mapHref = (scope, sel) => (scope === 'root' ? '#/map/root' : `#/map/part/${scope}`) + (sel ? '/' + sel : '');
const partHref = id => mapHref(parentOf(id), id);
// A title as plain text, for labels and attributes: its `code` marks dropped.
const plain = s => String(s).replace(/`/g, '');
function allFiles(id, seen = new Set()){ if (seen.has(id)) return 0; seen.add(id); return D.comps[id].fileCount + children(id).reduce((n, k) => n + allFiles(k, seen), 0); }
const canOpen = id => children(id).length > 0 || D.comps[id].fileCount > 0;
// "Open" alone: the kind line beside it already says how many parts or files (a count said once, DESIGN.md).
const openLabel = id => children(id).length ? 'Open parts' : 'Open overview';
// Whether the project's ways in are slash commands (a chat bot's `/orders list`): only then is a lone `/word` a
// command; a web shop's `/checkout` is a page.
const slashCommands = () => Object.values(D.comps).some(c => (c.canDoLines || []).some(l => /^`\/[^`\s/]+ [^`]+`/.test(l.text)));
// A box's kind line. It may wrap at its " · ", never inside "20 files".
function kindLine(id){
  const c = D.comps[id], n = children(id).length, keep = x => x.replace(/ (?!· )(?<! ·)/g, '\u00a0');
  // An outside service named after its maker ("Stripe", run by Stripe; "PostgreSQL database", PostgreSQL) says the
  // name once: "Outside service".
  if (c.role === 'service' || c.planned) return c.kind.split(' · ').filter((w, i) => !i || !plain(c.title).toLowerCase().includes(w.toLowerCase())).map(keep).join(' · ');
  const what = c.support ? 'Support' : 'Part';
  // A group of ways in (a command group, a set of pages) says what it holds for people: "12 commands · 2 jobs".
  if (n && c.layer === 'entry' && parentOf(id) === 'root') return keep(plural(n, slashCommands() ? 'command group' : /page/i.test(plain(c.title)) ? 'page group' : 'group'));
  const R = !n && c.layer === 'entry' && parentOf(id) !== 'root' ? entryRuns(c) : null;
  if (R && R.people.length + R.jobs.length) return [R.people.length && (slashCommands() && c.canDoLines.some(l => /^`\/[^`/]*`/.test(l.text)) ? plural(R.people.length, 'command') : plural(R.people.length, 'way in', 'ways in')), R.jobs.length && plural(R.jobs.length, 'job')].filter(Boolean).map(keep).join(' · ');
  return n ? `${what} · ${keep(plural(n, 'part') + ' inside')}` : c.fileCount ? `${what} · ${keep(plural(c.fileCount, 'file'))}` : `${what} · no\u00a0files\u00a0yet`;
}
function rounded(pts, r = 8){
  let d = `M${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [px, py] = pts[i - 1], [x, y] = pts[i], [nx, ny] = pts[i + 1];
    const k1 = Math.min(r, Math.hypot(x - px, y - py) / 2), k2 = Math.min(r, Math.hypot(nx - x, ny - y) / 2);
    const ax = x - Math.sign(x - px) * k1, ay = y - Math.sign(y - py) * k1, bx = x + Math.sign(nx - x) * k2, by = y + Math.sign(ny - y) * k2;
    d += ` L${ax} ${ay} Q${x} ${y} ${bx} ${by}`;
  }
  return d + ` L${pts.at(-1)[0]} ${pts.at(-1)[1]}`;
}
const said = l => l || 'uses';
// What one level shows (mapscope.js): its parts in the graph or in the rows under it, the connections between them,
// and the parts outside it that connect in, counted per part for the chips above the canvas.
const scopeGraph = scope => MapScope.level(D.comps, scope);
const crumbs = scope => `<nav class="crumbs" aria-label="Where you are on the map">${scope === 'root' ? '<strong aria-current="page">Whole system</strong>' : `<a href="#/map/root">Whole system</a>`}${lineage(scope).map((x, i, all) => ` <span class="muted" aria-hidden="true">/</span> ${i === all.length - 1 ? `<strong aria-current="page">${rich(D.comps[x].title)}</strong>` : `<a href="${mapHref(x)}">${rich(D.comps[x].title)}</a>`}`).join('')}</nav>`;
// A part's connections with one other part, as one row in one format, from the point of view of `id`: an arrow for
// which way (→ it uses that part, ← that part uses it, ⇄ both), the part, how many links; inside, each link in words
// with its own arrow: "→ saves orders in Saved orders", "← Order pages sends orders to it".
function connRow(id, other, es){
  const out = es.some(e => e.from === id), inn = es.some(e => e.to === id), n = es.reduce((k, e) => k + e.under.length, 0);
  // A link into this part whose words end "through" or "via" ("emails each order through") ends at its verb:
  // "…through it" said nothing the row doesn't.
  const into = w => { const cut = w.replace(/\s+(through|via)$/i, ''); return cut !== w && cut ? esc(cut) : `${esc(w)} it`; };
  const me = rich(D.comps[id].title);
  // The words and the part they lead to stay on one line ("hands work to" never ends a line before "Leaderboards").
  const each = es.flatMap(e => e.under.map(u => `<li>${u.a === id ? me : rich(D.comps[u.a].title)} ${u.b === id ? into(said(u.label)) : `${esc(said(u.label))}\u00a0${rich(D.comps[u.b].title)}`}</li>`)).join('');
  // Said in words (a judge: arrows and bare numbers were cryptic): which way, and how many links.
  const way = out && inn ? 'both ways' : out ? 'uses' : 'used by';
  return `<details class="card crow"${keepDisclosure(JSON.stringify(['connection',id,other]))}><summary><span class="tname"><strong class="cname">${rich(D.comps[other].title)}</strong><span class="small soft cway">${way} · ${plural(n, 'link')}</span></span></summary><ul>${each}</ul><a class="btn quiet cmap" href="${partHref(other)}" aria-label="Show ${esc(bare(D.comps[other].title))} on the map">${icon('map')}Show part</a></details>`;
}
// A part's "What people can do here", one entry point a line: "- `/data reset` — what it does (senior staff)". The
// trailing "(…)" is who can use it. A sentence among the lines is a note, said above them (entryNotes). Null when the
// section has no such line.
const isItem = l => /^[-*] /.test(l);
function entryPoints(text){
  const items = (text || '').split('\n').map(l => l.trim()).filter(isItem);
  return items.length ? items.map(l => entryPoint(l.slice(2))) : null;
}
const entryNotes = text => (text || '').split('\n').map(l => l.trim()).filter(l => l && !isItem(l));
function entryPoint(line){
  let t = line.trim(), who = null;
  const w = t.match(/\s*\(([^()`]{2,80})\)\s*\.?$/);
  if (w) { who = cap(w[1].trim()); t = t.slice(0, w.index).trim(); }
  const [what, ...rest] = t.split(/\s+[—–]\s+/);
  return {what, does: rest.join(' — '), who};
}
// A part's entry points in three runs (state.py canDoLines, `lae map entrypoints`): the commands people use (and any
// line whose words don't say who starts it), what runs by itself, and what maintainers run by hand. Nobody starts a job
// and only maintainers run a script, so neither says who can use it. Null when the section isn't such a list.
function entryRuns(c){
  const lines = c.canDoLines || [];
  if (!lines.length || !entryPoints(c.canDo)) return null;
  const run = group => lines.filter(l => group === 'command' ? !['job', 'script'].includes(l.group) : l.group === group)
    .map(l => ({...entryPoint(l.text), ...(group === 'command' ? {} : {who: null})}));
  return {people: run('command'), jobs: run('job'), scripts: run('script')};
}
// A run as a table, for the part's own level: what · what it does · who (a quiet tag, from the "(…)" that ends the
// line). Every row has the same columns, so what each does wraps at one width; a line that names no one leaves its
// "who" empty.
// A long run of one command's subcommands (`/orders list`, `/orders clear day`…) is grouped by its second word under
// small headings (`/orders clear`), the groups in the order they first appear, so the rows read by what they're for
// rather than by the files they're written in.
function entryTable(rows){
  const who = rows.some(r => r.who), cols = who ? 3 : 2;
  const row = r => `<tr><td class="cwhat">${rich(r.what)}</td><td>${ownerRich(r.does)}</td>${who ? `<td class="cwho">${r.who ? `<span class="whotag">${esc(r.who)}</span>` : ''}</td>` : ''}</tr>`;
  const words = r => plain(r.what).trim().split(/\s+/), sub = r => { const w = words(r); return /^\//.test(w[0]) && w.length > 2 ? `${w[0]} ${w[1]}` : ''; };
  // The plain commands (`/orders new`) come first, under the command itself; then each subcommand's.
  const base = rows.map(r => words(r)[0]).find(w => /^\//.test(w)) || '', groups = new Map([['', []]]);
  rows.forEach(r => { const k = sub(r); groups.set(k, [...groups.get(k) || [], r]); });
  if (!groups.get('').length) groups.delete('');
  // The columns' widths are set once, for every group: a group's heading row spans them all, so the table can't take
  // its widths from the rows (an owner's review: what each command does was squeezed beside an empty gap).
  // The first column as wide as its longest command (code: about 8.4 px a character, plus its chip and the cell's
  // padding), between 32 % and 55 % of the narrowest table it appears in (about 580 px, a part's page beside its
  // details), so a command such as `python tools/print_settings.py` stays on one line where there's room. A column
  // takes no min() or max() in Chrome, so the share is worked out here.
  const longest = Math.max(...rows.map(r => plain(r.what).length));
  const share = Math.round(Math.min(55, Math.max(32, (longest * 8.4 + 40) / 580 * 100)));
  const colgroup = `<colgroup><col class="ccw" style="width:${share}%"><col>${who ? '<col class="ccwho">' : ''}</colgroup>`;
  if (rows.length <= 12 || groups.size < 2) return `<table class="ctable">${colgroup}<tbody>${rows.map(row).join('')}</tbody></table>`;
  return `<table class="ctable">${colgroup}${[...groups].map(([k, rs]) => `<tbody>${k || base ? `<tr class="csub"><th colspan="${cols}" scope="rowgroup"><code>${esc(k || base)}</code></th></tr>` : ''}${rs.map(row).join('')}</tbody>`).join('')}</table>`;
}
// All of it, on the part's own level: the commands people use, then what runs by itself, each under its own small
// heading when there is more than one run, and what maintainers run by hand folded away.
function entryAll(c){
  const R = entryRuns(c);
  if (!R) return `<div class="prose">${prose(c.canDo)}</div>`;
  const notes = entryNotes(c.canDo), named = (R.people.length > 0) + (R.jobs.length > 0) + (R.scripts.length > 0) > 1;
  return `${notes.length ? `<div class="prose">${prose(notes.join('\n'))}</div>` : ''}${R.people.length ? `${named ? '<h4 class="crun">People use</h4>' : ''}${entryTable(R.people)}` : ''}${R.jobs.length ? `${named ? '<h4 class="crun">Runs by itself</h4>' : ''}${entryTable(R.jobs)}` : ''}${R.scripts.length ? disclosure(`Maintainers run by hand ${countBadge(R.scripts.length, 'command')}`, entryTable(R.scripts), 'more crun technical-toggle') : ''}`;
}
// The short version, for the details beside a diagram: the first five commands people use as a plain list (a command
// shown as code in its line, however long the line), what else there is in a sentence, and a link to all of it.
function entryChips(c, id){
  const R = entryRuns(c);
  if (!R) return `<section class="mcan"><h3>What people can do here</h3>${proseCap(c.canDo, id)}</section>`;
  const also = [R.jobs.length && `${R.jobs.length} ${R.jobs.length === 1 ? 'thing runs' : 'things run'} by ${R.jobs.length === 1 ? 'itself' : 'themselves'}`,
    R.scripts.length && `${plural(R.scripts.length, 'command')} for maintainers`].filter(Boolean);
  const more = R.people.length > 5 || also.length;
  return `<section class="mcan"><h3>What people can do here${R.people.length ? ' ' + countBadge(R.people.length, ['thing people can do', 'things people can do']) : ''}</h3>${R.people.length ? `<ul class="cando">${R.people.slice(0, 5).map(r => `<li>${rich(r.what)}</li>`).join('')}</ul>` : ''}${also.length ? `<p class="small soft">${R.people.length ? 'Also ' : ''}${also.join(' and ')}.</p>` : ''}${more ? action('See all', { href: mapHref(id) }) : ''}</section>`;
}
// Authored text in the side panel: a list of more than five items keeps its first five and links to the part's level.
function proseCap(text, id){
  const lines = text.split('\n').map(l => l.trim()).filter(Boolean);
  if (lines.length > 5 && lines.every(l => /^([-*]|\d+[.)]) /.test(l)))
    return `<div class="prose">${prose(lines.slice(0, 5).join('\n'))}</div>${action('See all', { href: mapHref(id) })}`;
  return `<div class="prose">${prose(text)}</div>`;
}
// A part's own words on its level, above its files: what it does, what people can do there, how it works. Under a
// level's diagram (`named`) they are the level's, not the selected part's beside them, so they say whose they are.
function partStory(c, named){
  const t = named ? rich(c.title) : '';
  return `${c.does ? `<section class="mdoes"><h3>${named ? `What ${t} does` : 'What it does'}</h3><div class="prose">${prose(c.does)}</div></section>` : ''}${c.canDo ? `<section class="mcando" id="cando"><h3>${named ? `What people can do in ${t}` : 'What people can do here'}</h3>${entryAll(c)}</section>` : ''}`;
}
// How it works, Watch out for and any other section, each a named disclosure; in the side panel (`side`) a long list
// keeps its first five items and links to the part's level.
function authoredSections(c, id, side){
  // The page's "How it works" is shown as "Inside the code": on the How it works page its own name read as a link back.
  return [['Inside the code', c.details], ['Watch out for', c.watch], ...(c.more || [])].filter(([, text]) => text)
    .map(([head, text]) => `<details class="tech authored"${keepDisclosure(JSON.stringify(['part-detail',id,head]))}><summary>${esc(head)}</summary>${side ? proseCap(text, id) : `<div class="prose">${prose(text)}</div>`}</details>`).join('');
}
// Text a part's page holds under a heading ("How it works"), as paragraphs and lists.
function prose(text){
  return text.split(/\n\s*\n/).map(block => {
    const lines = block.split('\n').map(l => l.trim()).filter(Boolean);
    if (lines.length && lines.every(l => /^[-*] /.test(l))) return `<ul>${lines.map(l => `<li>${rich(l.slice(2))}</li>`).join('')}</ul>`;
    if (lines.length && lines.every(l => /^\d+[.)] /.test(l))) return `<ol>${lines.map(l => `<li>${rich(l.replace(/^\d+[.)] /, ''))}</li>`).join('')}</ol>`;
    return `<p>${rich(lines.map(l => l.replace(/^#+\s*/, '')).join(' '))}</p>`;
  }).join('');
}
// A part's key files in the details: each folder once, then its files' names under it, so a path breaks only after a
// "/" and a name never at all (a name split as "orders.p|y" read as two words).
// A path breaks only after a "/": each name whole (a hyphen in "setup-python-deps" is not a place to break).
const slashBreaks = p => esc(p).split('/').map(x => x ? `<span class="w">${x}</span>` : '').join('/<wbr>');
// How many files the details list of the part's files, when that isn't all of them: "6 of 8 files shown". A folder's
// line stands for files the list doesn't name, so then only the total is said.
function listedOf(c, n){
  const keys = c.keyFiles.filter(([, r]) => r).slice(0, 6), names = keys.filter(([p]) => !p.endsWith('/')).length;
  return names && names < n && names === keys.length ? `${names} of ${plural(n, 'file')} shown` : plural(n, 'file');
}
function keyFilesList(c){
  const keys = c.keyFiles.filter(([, r]) => r).slice(0, 6), dirs = new Map();
  keys.forEach(([p, r]) => { const folder = p.endsWith('/'), d = folder ? p : p.includes('/') ? p.slice(0, p.lastIndexOf('/') + 1) : '';
    if (!dirs.has(d)) dirs.set(d, {role: null, files: []}); if (folder) dirs.get(d).role = r; else dirs.get(d).files.push([p.slice(d.length), r]); });
  return keys.length ? `<ul class="kfiles">${[...dirs].map(([d, g]) => `<li>${d ? `<span class="mono kdir">${slashBreaks(d)}</span>${g.role ? `<span class="soft">${rich(g.role)}</span>` : ''}` : ''}${g.files.length ? `<ul class="kfnames">${g.files.map(([f, r]) => `<li><span class="mono">${publicSource(d+f,esc(f))}</span><span class="soft">${rich(r)}</span></li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>` : '';
}
// An outside service some parts reach only through a part in another area (an order part through Card payment link,
// in Shared services): the service's details say who reaches it and how, and so do the details of a part reaching
// one that way, so the picture never reads as a service nothing uses.
function throughSection(id, G){
  const say = t => `${rich(D.comps[t.part].title)}${t.part !== t.via ? ` in ${rich(D.comps[t.via].title)}` : ''}`;
  // One row per part: through one part, the row names it ("via Order server"); through more, it says how many and
  // opens to them ("through 21 parts": a row per link said the same words 21 times over).
  const rows = (title, groups) => groups.size ? `<section><h3>${title} ${countBadge(groups.size, 'part')}</h3><ul class="conns thru">${[...groups].map(([k, ts]) => {
    const parts = [...new Set(ts.map(t => t.part))], name = `<strong class="cname">${rich(D.comps[k].title)}</strong>`;
    if (parts.length === 1) return `<li><div class="trow">${name}<span class="small soft thru-n">via ${say(ts[0])}</span></div></li>`;
    return `<li><details class="card crow"><summary><span class="tname">${name}<span class="small soft thru-n">through ${parts.length} parts</span></span></summary><ul>${parts.map(x => `<li>${say(ts.find(t => t.part === x))}</li>`).join('')}</ul></details></li>`; }).join('')}</ul></section>` : '';
  const group = (ts, key) => ts.reduce((m, t) => m.set(t[key], [...m.get(t[key]) || [], t]), new Map());
  if (D.comps[id].role === 'service') return rows('Reached through other parts', group(G.through(id), 'by'));
  const ts = G.members.filter(m => D.comps[m].role === 'service').flatMap(m => G.through(m).filter(t => t.by === id).map(t => ({...t, svc: m})));
  return rows('Reaches through other parts', group(ts, 'svc'));
}
// "Used by 1 · 5 more through it": the parts here that use it directly, then those that reach it through them. The
// same words on its box and in the list; its details count the first under Connections, the rest under Reached through.
function usedWords(G, id){
  const direct = G.usedDirect(id), more = new Set(G.through(id).map(t => t.by)).size;
  return `Used by ${direct}${more ? ` · ${more} more through ${direct === 1 ? 'it' : 'them'}` : ''}`;
}
// The side panel lists a part's most-linked connections first; past six, "Show all" opens the rest in place (the
// heading says how many). Only one or two more: they all show, as hiding them would save no room.
const CONNS = 6, capConns = n => n > CONNS + 2;
// The details while no part is chosen: the level, and how to see a part's.
function levelDetail(scope, G){
  const c = scope === 'root' ? null : D.comps[scope], lines = G.edges.filter(e => !e.out).length;
  return `<h2 id="ct">${c ? rich(c.title) : 'Whole system'}</h2><p class="soft mdo">${c ? rich(c.summary) : D.project?.summary ? rich(D.project.summary) : ''}</p>${c ? '' : `<p class="small soft">${plural(G.members.length, 'part')}, ${plural(lines, 'connection')} between them.${G.lanes ? '<span class="lanesnote"> The lines show work handed down a layer; choosing a part shows all of its own.</span>' : ''}</p>`}
    <p class="small muted pchoose">Choose a part to see what it does and what it connects to.</p>`;
}
// The note on a part that may be out of date: why, and that the agent reviews it.
const staleNote = c => c.fresh ? '' : `<p class="proofline"><span class="t-warn">${icon('alert')}</span><span><strong style="font-weight:600">May be out of date.</strong> ${esc(c.staleWhy)} Waiting for agent to review it.</span></p>`;
// Name each part of the inspector once; code, behavior and decisions no longer hide behind “More”.
// 'here' means this is beside the part’s own files, which already show its name and what it does.
function compDetail(id, scope, here){
  const c = D.comps[id], G = scopeGraph(scope), decs = D.decisions.filter(d => d.comp === id), plans = D.plans.filter(p => p.comp === id || (parentOf(id) === 'root' && c.features.includes(p.feature))), flows = D.flows.filter(fl => fl.lanes.includes(id));
  const byPart = new Map();
  G.edges.filter(e => e.from === id || e.to === id).forEach(e => { const o = e.from === id ? e.to : e.from; byPart.set(o, [...byPart.get(o) || [], e]); });
  const conns = [...byPart].map(([o, es]) => ({o, es, n: es.reduce((k, e) => k + e.under.length, 0)})).sort((a, b) => b.n - a.n), all = UI.allConns === id;
  const n = allFiles(id), opens = !here && canOpen(id);
  // Primary files and entry points stay directly visible. Other detail is grouped by what it answers.
  const shown = [c.canDo && !here ? entryChips(c, id) : '',
    here || c.role === 'service' || (!c.paths.length && !children(id).length) ? '' : `<section class="pfiles"><h3>Files</h3>${keyFilesList(c)}<p class="small soft mfilesline">${n ? `<span>${listedOf(c,n)}</span><a class="btn quiet small part-file-link" href="#/map/files/${esc(id)}" aria-label="Show its files in Files">${icon('folder')}View files</a>` : 'No files yet'}</p></section>`].join('');
  const contextList = (label, key, items, cap, target, title, foot) => items.length ? disclosure(`${label}${countBadge(items.length,{features:'feature',decisions:'decision',plans:'plan',flows:'flow'}[key])}`, `<ul class="list plinks">${items.slice(0,cap).map(x => listRow({href:target(x), title:rich(title(x))})).join('')}</ul>${items.length > cap ? `<p class="small soft">and ${items.length-cap} more${foot || ''}</p>` : ''}`, 'more context-section', JSON.stringify(['part-related',id,key])) : '';
  const context = [here ? '' : authoredSections(c,id,true),
    contextList('Features','features',c.features,8,s=>'#/features/'+s,s=>feat(s).title),
    contextList('Decisions','decisions',decs,6,d=>'#/decisions/'+d.id,d=>d.title),
    contextList('Plans','plans',plans,6,p=>'#/plans/'+p.key,p=>p.title),
    contextList('Flows','flows',flows,6,fl=>'#/map/flows/'+fl.id,fl=>fl.title,' in Flows')
  ].join('');
  const view = UI.mapViewAt?.[scope] ?? UI.mapView;
  return `<p class="narrow-only return-map"><button type="button" class="btn quiet small" data-tomap="1" aria-label="Back to ${view === 'list' ? 'parts' : 'map'}">${icon('back')}${view === 'list' ? 'Parts' : 'Map'}</button></p>
    ${here ? `<h2 id="ct" class="sr">${rich(c.title)}: connections and context</h2>` : `<h2 id="ct" tabindex="-1">${rich(c.title)}</h2><p class="soft mdo">${rich(c.summary)}</p>${staleNote(c)}`}
    ${opens ? `<div class="actions" style="margin-top:14px"><a class="btn" href="${mapHref(id)}" data-open="${id}">${openLabel(id)}</a></div>` : ''}
    ${shown}
    ${conns.length ? `<section class="pconns"><h3>Connections ${countBadge(conns.length, 'connection')}</h3><ul class="conns">${conns.map((r, i) => `<li${i >= CONNS && !all && capConns(conns.length) ? ' hidden' : ''}>${connRow(id, r.o, r.es)}</li>`).join('')}</ul>${capConns(conns.length) ? action(all ? 'Show fewer' : 'Show all', { attrs: `data-allconns="${id}" aria-expanded="${all}"` }) : ''}</section>` : ''}
    ${throughSection(id, G)}
    ${context ? `<section class="part-context" aria-label="About this part">${context}</section>` : ''}`;
}
// What a part reaches, lane by lane down the whole system (map.md, Shape), on a map sorted into layers: the parts it
// connects to, and what those reach in the lanes below them ("/orders" → its features → the database and the payment
// client → the card service). How one group of commands travels through the system, without opening a flow.
const LANE_KEYS = ['entry', 'logic', 'data', 'service'];
const laneOf = id => LANE_KEYS.indexOf(D.comps[id].role === 'service' ? 'service' : D.comps[id].layer);
const layeredMap = () => children('root').some(x => ['entry', 'logic', 'data'].includes(D.comps[x].layer));
function reachStrip(id){
  if (!layeredMap() || laneOf(id) < 0) return '';
  const reached = new Set(), first = (D.comps[id].deps || []).map(([t]) => t).filter(t => D.comps[t] && t !== id && laneOf(t) >= laneOf(id));
  first.forEach(t => reached.add(t));
  first.forEach(t => (D.comps[t].deps || []).forEach(([u]) => { if (D.comps[u] && u !== id && laneOf(u) > laneOf(t)) reached.add(u); }));
  const cols = LANE_KEYS.map((k, i) => ({k, ids: [...reached].filter(x => laneOf(x) === i)})).filter(col => col.ids.length);
  if (!cols.length) return '';
  const SHOW = 8, head = {entry: 'Ways in', logic: 'Features', data: 'Storage and connections', service: 'Outside services'};
  // The flows a group of commands starts, or that pass through it or the features it hands work to: how its work
  // goes step by step.
  // A flow that starts at another group of ways in (another command group) is that group's, not this one's.
  const otherWay = fl => fl.lanes.some(x => x !== id && D.comps[x] && D.comps[x].layer === 'entry' && parentOf(x) !== 'root');
  const near = [id, ...first], flows = D.flows.filter(fl => fl.lanes.includes(id) || !otherWay(fl)).map(fl => ({fl, n: fl.lanes.filter(x => near.includes(x)).length, own: fl.lanes.includes(id)}))
    .filter(f => f.n).sort((a, b) => b.own - a.own || b.n - a.n).filter((f, i, all) => f.own || !all[0].own).slice(0, 4);
  return `<section class="reach" aria-labelledby="reach-h"><h3 id="reach-h">What it reaches</h3><div class="reachcols">${cols.map(col => `<div><h4>${esc(head[col.k])}</h4><div class="reachchips">${col.ids.map((x, i) => `<a class="mchip" href="${partHref(x)}"${i >= SHOW ? ' hidden' : ''}>${rich(D.comps[x].title)}</a>`).join('')}${col.ids.length > SHOW ? `<button class="mchipmore" type="button" data-reachmore aria-label="Show ${col.ids.length - SHOW} more">+${col.ids.length - SHOW} more</button>` : ''}</div></div>`).join('')}</div>${flows.length ? `<p class="reachflows"><span class="soft">Step by step</span>${flows.map(f => `<a class="mchip" href="#/map/flows/${esc(f.fl.id)}">${rich(f.fl.title)}</a>`).join('')}</p>` : ''}</section>`;
}
document.addEventListener('click', e => { const b = e.target.closest?.('[data-reachmore]'); if (!b) return; b.parentElement.querySelectorAll('.mchip[hidden]').forEach(c => { c.hidden = false; }); b.remove(); });
// Find a part: the box on the toolbar; on a phone an icon that opens it (CSS), so the toolbar keeps to one row.
const findTool = () => `<button class="btn icon small findbtn" type="button" popovertarget="findpop" title="Find a part" aria-label="Find a part">${icon('search')}</button><div class="pop findpop" id="findpop" popover>${findPart()}</div>`;
document.addEventListener('toggle', e => { if (e.target.id === 'findpop' && e.newState === 'open') document.getElementById('findpart')?.focus(); }, true);
const mapTabs = cur => tabBar('How it works', [['parts', '#/map/root', 'Parts'], ['flows', '#/map/flows', 'Flows'], ['files', '#/map/files', 'Files']], cur);
// `part`: the address named a part's level (#/map/part/<id>), so "flows" and "files" there are parts, not the tabs.
function vMap(scope, sel, extra, part){
  if (UI.fs) UI.mapView = 'canvas';  // full screen is the diagram's
  if (scope === 'flows' && !part) return vFlows(sel, extra);
  if (scope === 'files' && !part) return vFiles();
  const head = `<div class="page"><div class="head"><h1>How it works</h1></div>${mapTabs('parts')}`;
  if (!Object.keys(D.comps).length) return head + `${emptyCard(`The map appears once there’s code. Your agent draws it as the project takes shape.`)}</div>`;
  // An address naming no part says so (it once showed the whole system as if it were the part asked for).
  scope = scope || 'root';
  const missing = scope !== 'root' && !D.comps[scope] ? scope : sel && sel !== 'root' && !D.comps[sel] ? sel : null;
  if (missing) return head + emptyCard(`No part called “${esc(decodeURIComponent(missing))}” is on the map. It may have been renamed or removed.`, iconLink('map', 'Show the whole system on the map', '#/map/root')) + '</div>';
  if (scope !== 'root' && !children(scope).length) return head + partFiles(scope) + '</div>';
  const G = scopeGraph(scope), named = G.members.includes(sel);
  // Nothing is chosen for the owner (judges, round 0): a level opens with no part selected and its details say what
  // the level is, until the owner picks a part or the address names one; Back to a level keeps the part chosen there.
  sel = named ? sel : (UI.mapChosen || {})[scope] && G.members.includes(UI.mapSel[scope]) ? UI.mapSel[scope] : null;
  UI.mapSel[scope] = sel;
  // How many parts may be out of date is said once, in a chip on the toolbar that opens the list of them; never marked
  // on every part.
  const staleIds = G.members.filter(id => !D.comps[id].fresh), stale = staleIds.length, all = G.members.length;
  const staleLine = !stale ? '' : stale === all ? (stale === 1 ? 'This part may be out of date' : `All ${stale} parts may be out of date`) : `${stale} of ${all} parts may be out of date`;
  const staleSaid = `${stale} ${stale === 1 ? 'part' : 'parts'} may be out of date`;
  const staleChip = !stale ? '' : popover('stalepop', `${icon('alert')}${stale}<span class="bt"> ${stale === 1 ? 'part' : 'parts'} may be out of date</span>`,
    `<p class="pop-h">${staleLine}</p><ul class="poplist">${staleIds.map(id => `<li><a href="${mapHref(scope, id)}">${rich(D.comps[id].title)}</a><span class="small soft">${esc(D.comps[id].staleWhy)}</span></li>`).join('')}</ul><p class="small soft">Your agent reviews them when it next updates the map.</p>`,
    {cls: 'chip warn', label: staleSaid});
  // The key to the picture: what a line means, and how to move the map. The arrows' meaning only where tags show (on
  // the rows below the graph, and on any part in focus mode).
  const key = popover('keypop', `${icon('key')}<span class="bt">Key</span>`, `<p class="pop-h">Key</p><ul class="keylist">${[
    // The layers' icons with their names: the gutter shows only the icons (each opens its meaning).
    ...(G.lanes ? [['', 'Layers, top to bottom, each marked by its icon: each hands its work to the one below. Choose an icon to see what its layer holds.'],
      ...G.lanes.map(l => [icon(MapScope.LANE_ICONS[l.key] || 'map', 'i keyicon'), esc(l.title)]),
      ...(G.support.length ? [[icon('tool', 'i keyicon'), 'Behind the scenes']] : [])] : []),
    ['<svg width="30" height="10"><path d="M1 5h20" stroke="var(--ink3)" stroke-width="1.5"/><path d="M20 1.6 28 5 20 8.4z" fill="var(--ink3)"/></svg>', G.lanes ? 'Work handed to the next layer down; thicker for more links' : 'Thicker arrows show more links'],
    G.lines.some(e => e.planned) && ['<svg width="30" height="10"><path d="M1 5h26" stroke="var(--ink3)" stroke-width="1.5" stroke-dasharray="5 4"/></svg>', 'Planned connection'],
    ['<svg width="30" height="10"><path d="M1 5h26" stroke="var(--ink3)" stroke-width="1.5" stroke-dasharray="2 4" opacity=".7"/></svg>', G.lanes ? 'Dashed: the chosen part’s other connections, within its layer or past the next' : 'Quiet dashes: the chosen part’s connections to rows below the map'],
    ['<span class="keybox sel"></span>', 'The part chosen, with its connections highlighted'],
    ['<span class="keybox linked"></span>', 'Connected to the chosen part. See the tooltip for the link.'],
    ['<span class="keybox planned"></span>', 'A planned part, not built yet'],
    (G.outside.uses.length || G.outside.usedBy.length) && ['<span class="keychip">2</span>', 'Part outside this level, highlighted when linked to the chosen part. The number counts its links.'],
    G.shared.length && ['<span class="keyused">Used by 5</span>', 'How many parts here use it']
  ].filter(Boolean).map(([sample, label]) => `<li><span class="key-sample" aria-hidden="true">${sample}</span><span>${label}</span></li>`).join('')}</ul>
    <p class="small soft hint-mouse">Drag to move · Ctrl/⌘ + scroll to zoom · Double-click opens a part</p><p class="small soft hint-touch">Drag to move · + or − to zoom · Open in details</p>`,
    {label: 'Key to the map'});
  // A way in of many groups (22 command groups) has no lines between them to follow: it opens as the list, where each
  // group says what it is for; the map is one click away, and the choice is kept for that level.
  const many = scope !== 'root' && D.comps[scope].layer === 'entry' && children(scope).length > 12;
  const list = (UI.mapViewAt?.[scope] ?? (many && !UI.fs ? 'list' : UI.mapView)) === 'list';
  // One row on every size: where you are, then what's out of date, Find, the list or the diagram, and the key. On a
  // phone the buttons are icons and the breadcrumb is the level's own name (Up goes back).
  const tool = `<div class="maptool"><span class="scope">${scope === 'root' ? '' : `<a class="btn small upbtn" href="${partHref(scope)}" aria-label="Up one level" title="Up one level">${icon('up')}<span class="bt">Up</span></a>`}${crumbs(scope)}</span>${staleChip}${Object.keys(D.comps).length > 12 ? findTool() : ''}
    ${UI.fs ? `<button class="btn small" type="button" data-fsdetail="${UI.fsDetail ? 0 : 1}" aria-pressed="${!!UI.fsDetail}">Details</button>` : `<button class="btn small" type="button" data-mapview="${list ? 'canvas' : 'list'}" data-scope="${esc(scope)}" aria-label="${list ? 'Show map' : 'Show list'}">${icon(list ? 'map' : 'list')}<span class="bt">${list ? 'Diagram' : 'List'}</span></button>`}${list ? '' : key}</div>`;
  const mapctl = `<div class="mapctl"><span class="zoomctl" role="group" aria-label="Zoom"><button class="btn icon" type="button" data-zoom="-1" aria-label="Zoom out" title="Zoom out">${icon('minus')}</button><button class="btn small zoom" type="button" data-fit="1" title="Fit the map" aria-label="Fit the map"><span id="zoomlbl">100%</span></button><button class="btn icon" type="button" data-zoom="1" aria-label="Zoom in" title="Zoom in">${icon('plus')}</button></span>${fullButton()}</div>`;
  const box = id => { const c = D.comps[id], band = G.band(id), open = canOpen(id), kind = kindLine(id), used = band === 'shared' && G.usedBy(id) >= 3 ? usedWords(G, id) : '';
    // In lanes an outside service says its name only: its lane is titled "Outside services", and its kind line
    // ("Outside service · SMTP email server") would make the lane too wide for one row. The rest is its tooltip.
    const lsvc = G.lanes && c.role === 'service';
    return `<button type="button" class="mbox ${band}${id === sel ? ' sel' : ''}${c.planned ? ' planned' : ''}${lsvc ? ' lsvc' : ''}" data-part="${esc(id)}"${band === 'core' && !G.lanes ? '' : ` title="${esc(lsvc ? `${kind}. ${c.summary}` : c.summary)}"`} aria-pressed="${id === sel}" aria-label="${esc(plain(c.title))}. ${esc(kind)}${used ? `. ${used}` : ''}${open ? '. Enter opens it' : ''}"><span class="mk"><span class="mkt">${esc(kind)}</span></span>${open ? icon('chev', 'i mchev') : ''}${used ? `<span class="mtl"><span class="mt">${rich(c.title)}</span><span class="mused">${used}</span></span>` : `<span class="mt">${rich(c.title)}</span>`}<span class="ms">${rich(c.summary)}</span></button>`; };
  // The chips of parts outside the level sit in a band above the canvas, so they never cover a box.
  const canvas = `${G.outside.uses.length || G.outside.usedBy.length ? `<div class="mchipband">${outsideChips(G)}</div>` : ''}<div class="canvaswrap">${mapctl}<div class="canvas${G.lines.length > 14 ? ' busy' : ''}" id="canvas" data-scope="${esc(scope)}" data-named="${named ? 1 : ''}" tabindex="-1" role="group" aria-label="${esc(scope === 'root' ? 'Whole system' : plain(D.comps[scope].title))}: ${plural(all, 'part')}, ${plural(G.edges.filter(e => !e.out).length, 'connection')} between them"><div class="mstage" id="cam"><svg class="medges" aria-hidden="true"></svg>${G.members.map(box).join('')}${G.lines.map((e, i) => `<span class="mlabel${e.planned ? ' planned' : ''}" data-edge="${i}" data-a="${esc(e.from)}" data-b="${esc(e.to)}" aria-hidden="true">${esc(e.label)}</span>`).join('')}</div></div></div>`;
  // A part's own words (What it does) sit right under its diagram, in the same column; the details beside them stay in
  // view on their own, so a long panel leaves no gap under the diagram.
  return head + `<div class="mapgrid fullable${UI.fs && !UI.fsDetail ? ' nodetail' : ''}"><div class="mapcol"><section class="panel mappanel" aria-labelledby="map-h"><h2 id="map-h" class="sr">Parts and connections</h2>${tool}${list ? outsideChips(G) + partList(G, named || (UI.mapChosen || {})[scope] ? sel : null) : canvas}</section>${scope !== 'root' && (D.comps[scope].does || D.comps[scope].canDo) ? `<section class="panel mstory">${partStory(D.comps[scope], true)}</section>` : ''}</div>
    <article class="panel detail" id="compdetail" aria-labelledby="ct" aria-live="polite">${sel ? compDetail(sel, scope) : levelDetail(scope, G)}</article></div></div>`;
}
// Parts outside the level that it uses, or that use it, as chips with how many connections each: links to their place.
function outsideChips(G){
  const row = (title, list) => list.length ? `<div class="mchips"><span class="mchips-t">${title}</span>${list.map(c => `<a class="mchip" href="${partHref(c.id)}" data-chip="${esc(c.id)}">${esc(D.comps[c.id].title)}${countBadge(c.n, 'link')}</a>`).join('')}</div>` : '';
  return row('Uses outside', G.outside.uses) + row('Used from outside by', G.outside.usedBy);
}
// The list alternative to the diagram, and the first view on a phone: the same parts with their connections in words,
// in the same groups as the diagram.
function partList(G, sel){
  // A card names the parts it connects to, with a count badge when more than one connection; its details say them in full.
  const names = list => list.sort((p, q) => q[1] - p[1]).map(([x, n], i, all) => `<span class="nowrap"><a href="${partHref(x)}">${esc(D.comps[x].title)}</a>${n > 1 ? ` ${countBadge(n, 'link')}` : ''}${i < all.length - 1 ? ',' : ''}</span>`).map((x, i, all) => i ? (i === all.length - 1 ? '\u00a0' : ' ') + x : x).join('');  // the last name keeps the one before it company
  // A service some parts reach only through another part: how many more, as on its box ("· 5 more through it").
  const more = id => D.comps[id].role === 'service' ? new Set(G.through(id).map(t => t.by)).size : 0;
  const card = id => { const c = D.comps[id], uses = G.edges.filter(e => e.from === id).map(e => [e.to, e.under.length]), used = G.edges.filter(e => e.to === id).map(e => [e.from, e.under.length]);
    return `<li class="mcard${id === sel ? ' sel' : ''}"><a class="rowlink mct" href="${canOpen(id) ? `#/map/${id}` : mapHref(G.scope, id)}" ${id === sel ? 'aria-current="true"' : ''}><span class="t">${rich(c.title)}</span></a><span class="mk">${esc(kindLine(id))}</span><p class="small soft">${rich(c.summary)}</p>${uses.length || used.length || more(id) ? `<details class="mcconn"><summary>Connections</summary>${uses.length ? `<p class="small mcardc"><span class="muted">Uses</span> ${names(uses)}</p>` : ''}${used.length || more(id) ? `<p class="small mcardc"><span class="muted">Used by</span> ${used.length ? names(used) : 'no part directly'}${more(id) ? ` · ${more(id)} more through ${used.length === 1 ? 'it' : 'them'}` : ''}</p>` : ''}</details>` : ''}</li>`; };
  const group = (title, ids) => ids.length ? `${title ? `<h3 class="mcards-h">${title}</h3>` : ''}<ul class="list mcards">${ids.map(card).join('')}</ul>` : '';
  if (G.lanes) return G.lanes.map(l => group(esc(l.title), l.ids)).join('') + group('Behind the scenes', G.support);
  return group('', G.core) + group(BAND.shared, G.shared) + group(BAND.support, G.support);
}
const BAND = {shared: 'Used across', support: 'Support: tests, checks and guides'};
/* A lane's card: one popover in the top layer for every lane icon, so the canvas's zoom never shrinks it and its edge
   never clips it (UI-CLARITY §2.5: the titles also head the list view and the Key explains the layers, so the card
   isn't the only place the meaning is). Shown on hover or keyboard focus, kept on a click or tap; Escape, a click
   elsewhere or moving the map closes it; the pointer can move onto it without it closing. */
const LANETIP = {button: null, pinned: false, leave: 0};
function laneTipEl(){
  let tip = document.getElementById('lanetip');
  if (!tip) { tip = document.createElement('div'); tip.id = 'lanetip'; tip.className = 'lanetip'; tip.setAttribute('popover', 'manual'); tip.setAttribute('role', 'tooltip');
    tip.addEventListener('pointerenter', () => clearTimeout(LANETIP.leave)); tip.addEventListener('pointerleave', laneTipLeave);
    document.body.append(tip); }
  return tip;
}
function laneTipOf(){ return LANETIP.button && LANETIP.button.isConnected ? LANETIP.button : null; }
function laneTipLeave(){ clearTimeout(LANETIP.leave); if (!LANETIP.pinned) LANETIP.leave = setTimeout(() => laneTip(null), 200); }
function laneTip(button, pin){
  clearTimeout(LANETIP.leave);
  const tip = document.getElementById('lanetip');
  if (LANETIP.button) LANETIP.button.setAttribute('aria-expanded', 'false');
  if (!button) { LANETIP.button = null; LANETIP.pinned = false; if (tip?.matches(':popover-open')) tip.hidePopover(); return; }
  const el = laneTipEl(), key = button.dataset.lane;
  el.innerHTML = `<strong>${esc(button.dataset.laneTitle)}</strong><span>${esc(MapScope.LANE_HINTS[key] || '')}</span>`;
  LANETIP.button = button; LANETIP.pinned = !!pin; button.setAttribute('aria-expanded', 'true');
  if (!el.matches(':popover-open')) el.showPopover();
  // Beside the icon: in the canvas's empty margin left of it when that fits, so it doesn't cover the parts it
  // describes; otherwise right of it; never past the window's edge.
  const r = button.getBoundingClientRect(), c = button.closest('#canvas')?.getBoundingClientRect(), gap = 8;
  const margin = c ? r.left - gap - c.left - 8 : 0;
  el.style.width = margin >= 180 ? Math.min(240, margin) + 'px' : '';  // narrower to fit the margin, never cramped
  const w = el.offsetWidth, h = el.offsetHeight;
  const left = margin >= 180 ? r.left - gap - w : r.right + gap + w <= innerWidth - 8 ? r.right + gap : Math.max(8, r.left - gap - w);
  el.style.left = left + 'px'; el.style.top = Math.max(8, Math.min(innerHeight - h - 8, r.top + r.height / 2 - h / 2)) + 'px';
}
// Escape closes the card first, and only the card (not full screen as well).
document.addEventListener('keydown', e => { if (e.key === 'Escape' && laneTipOf()) { e.stopImmediatePropagation(); laneTip(null); } }, true);
document.addEventListener('pointerdown', e => { if (LANETIP.button && !e.target.closest?.('.mlane-i, #lanetip')) laneTip(null); }, true);
// Where the box that was opened sat on the canvas, so the next level grows out of it.
function drillFrom(b){ const c = document.getElementById('canvas').getBoundingClientRect(), r = b.getBoundingClientRect();
  UI.drill = {to: b.dataset.part, x: r.left - c.left, y: r.top - c.top, w: r.width, h: r.height}; }
document.addEventListener('click', e => { const a = e.target.closest?.('[data-open]'), b = a && document.querySelector(`#canvas .mbox[data-part="${CSS.escape(a.dataset.open)}"]`); if (b) drillFrom(b); }, true);
const LAYOUTS = new Map(), PLACED = new WeakMap();  // PLACED: each drawn canvas's layout, for focus mode's lines
// A connection's line on the canvas, thicker the more connections it stands for; in focus mode (`fan`) thin and
// muted, 1.5 to 2 px, with larger arrowheads.
const edgePath = (e, points, fan, pad) => `<path class="medge${fan ? ' fan' : ''}${e.planned ? ' planned' : ''}" style="--w:${(fan ? 1.5 + Math.min(.5, Math.log2(e.weight) * .2) : 1.5 + Math.min(2, Math.log2(e.weight)) * 0.7).toFixed(2)}" data-a="${esc(e.from)}" data-b="${esc(e.to)}" d="${rounded(points.map(([x, y]) => [x + pad, y + pad]))}" marker-end="url(#${fan ? 'marf' : 'marr'})"${e.both ? ` marker-start="url(#${fan ? 'marf' : 'marr'})"` : ''}/>`;
const PAD = 20;  // around the drawing (focus mode keeps less: its layout's `pad`)
// The selected part's connections and neighbours stand out: its lines are marked on a busy level (whose labels show
// for those only) and once the owner has chosen it; focus mode draws its lines to the graph's other parts, thin and
// muted. A connection the level doesn't draw (to a row below, or any in focus mode) shows as a quiet tag in the kind
// line of the box at its other end. The rest of the level fades (to 70 %) only when the owner chose a part that
// connects to something here, never on arrival. Only classes, tags and focus mode's lines change, so a double-click's
// second click lands on the box it started on.
// In lanes, the chosen part's connections the picture doesn't draw (within a lane, or past one) as quiet dashed lines: out of its box into the gap beside its lane, along the corridor right of every
// box (clear of the lanes' titles on the left), and into the other part from the gap beside its lane, so no line
// crosses a box or a title. Each line keeps a few pixels from the last.
function laneReach(L, id, es){
  const P = L.pad, B = L.boxes, lanes = L.lanes, corridor = Math.max(...Object.values(B).map(b => b.x + b.w)) + 12;
  const laneAt = b => lanes.findIndex(l => b.y >= l.top - 1 && b.y <= l.bottom + 1);
  const gap = (i, below) => below ? (i + 1 < lanes.length ? (lanes[i].bottom + lanes[i + 1].top) / 2 : lanes[i].bottom + 14) : (i > 0 ? (lanes[i - 1].bottom + lanes[i].top) / 2 : lanes[i].top - 14);
  return es.map((e, k) => {
    const a = B[e.from], b = B[e.to]; if (!a || !b) return '';
    const la = laneAt(a), lb = laneAt(b), d = 6 * (k % 4), ax = a.x + a.w / 2 - 12 + d, bx = b.x + b.w / 2 + 12 - d, cx = corridor + d;
    let pts;
    if (la === lb) { const g = gap(la, true) + d / 2; pts = [[ax, a.y + a.h], [ax, g], [bx, g], [bx, b.y + b.h]]; }
    else if (lb > la) { const g1 = gap(la, true) + d / 2, g2 = gap(lb, false) - d / 2; pts = [[ax, a.y + a.h], [ax, g1], [cx, g1], [cx, g2], [bx, g2], [bx, b.y]]; }
    else { const g1 = gap(la, false) - d / 2, g2 = gap(lb, true) + d / 2; pts = [[ax, a.y], [ax, g1], [cx, g1], [cx, g2], [bx, g2], [bx, b.y + b.h]]; }
    return `<path class="medge fan reach lreach" data-a="${esc(e.from)}" data-b="${esc(e.to)}" d="${rounded(pts.map(([x, y]) => [x + P, y + P]))}" marker-end="url(#marf)"/>`;
  }).join('');
}
// Lanes in rows (a narrow canvas) draw each line to the next lane down in the one gap between the two lanes: out of
// the box's foot, along the gap, into the other box's top, so it crosses no box. A lane that wraps has gaps between
// its rows too: a line from a box above its lane's last row leaves by the gap under its row, a line to a box below
// its lane's first row arrives by the gap over its row, and between the two it runs down the corridor right of every
// box. Parts sharing a gap or the corridor keep 6 px apart.
function laneSteps(L, lines){
  const B = L.boxes, lanes = L.lanes, laneAt = b => lanes.findIndex(l => b.y >= l.top - 1 && b.y <= l.bottom + 1), used = new Map();
  const corridor = Math.max(...Object.values(B).map(b => b.x + b.w)) + 12; let far = 0;
  const inLane = i => Object.values(B).filter(o => laneAt(o) === i);
  // The gap under a box's row (or over it), within its lane.
  const under = (b, i) => { const row = inLane(i).filter(o => Math.abs(o.y - b.y) < 2), next = inLane(i).filter(o => o.y > b.y + 1);
    return (Math.max(...row.map(o => o.y + o.h)) + Math.min(...next.map(o => o.y))) / 2; };
  const over = (b, i) => (Math.max(...inLane(i).filter(o => o.y + o.h < b.y).map(o => o.y + o.h)) + b.y) / 2;
  // One track per part in each gap: a part's lines share it and fan out where they turn down.
  const tracks = new Map(), slot = (gap, from) => { const key = gap + '|' + from;
    if (!tracks.has(key)) { const k = used.get(gap) || 0; used.set(gap, k + 1); tracks.set(key, (k % 5 - 2) * 6); } return tracks.get(key); };
  return lines.map(e => { const a = B[e.from], b = B[e.to]; if (!a || !b) return null;
    const la = laneAt(a), lb = laneAt(b);
    if (lb !== la + 1) { (L.unshown = L.unshown || new Set()).add(e.from + '>' + e.to); return null; }
    const g = (lanes[la].bottom + lanes[lb].top) / 2 + slot(la, e.from), ax = a.x + a.w / 2, bx = b.x + b.w / 2;
    const low = inLane(la).some(o => o.y > a.y + a.h), high = inLane(lb).some(o => o.y + o.h < b.y), line = {...e, weight: Math.min(e.weight, 4)};
    if (!low && !high) return [line, [[ax, a.y + a.h], [ax, g], [bx, g], [bx, b.y]]];
    const cx = corridor + 6 * (far++ % 4), out = low ? under(a, la) + slot('u' + a.y, e.from) : g, into = high ? over(b, lb) + slot('o' + b.y, e.from) : g;
    return [line, [[ax, a.y + a.h], [ax, out], [cx, out], [cx, into], [bx, into], [bx, b.y]]]; }).filter(Boolean);
}
function highlight(cv, id, chosen){
  const G = scopeGraph(cv.dataset.scope), focus = cv.classList.contains('focus'), near = new Set([id]), svg = cv.querySelector('.medges');
  if (!id) { svg.querySelectorAll('.medge.fan, .medge.lreach').forEach(p => p.remove()); cv.querySelectorAll('.medge, .mlabel, .mbox').forEach(el => el.classList.remove('on', 'dim', 'sel'));
    const L = PLACED.get(cv);
    if (focus && L) { const drawn = new Set();
      G.core.forEach(p => { const mine = G.lines.filter(e => (e.from === p || e.to === p) && !drawn.has(e.id) && G.band(e.from) === 'core' && G.band(e.to) === 'core');
        mine.forEach(e => drawn.add(e.id));
        svg.insertAdjacentHTML('beforeend', MapLayout.fan(L, p, mine).map(f => edgePath(mine.find(e => e.id === f.id), f.points, true, L.pad).replace('class="medge fan', 'class="medge fan idle')).join('')); }); }
    cv.querySelectorAll('.mbox').forEach(b => b.setAttribute('aria-pressed', 'false')); return; }
  if (focus) {
    svg.querySelectorAll('.medge').forEach(p => p.remove());
    const L = PLACED.get(cv), mine = G.lines.filter(e => (e.from === id || e.to === id) && G.band(e.from) === 'core' && G.band(e.to) === 'core');
    if (L && G.band(id) === 'core') svg.insertAdjacentHTML('beforeend', MapLayout.fan(L, id, mine).map(f => edgePath(mine.find(e => e.id === f.id), f.points, true, L.pad)).join(''));
    // Its lines across the divide between the graph and the rows under it (a graph part's to the rows, a row part's to
    // the graph or another row) are drawn too, dashed and quiet, one to each part it connects to.
    const far = L ? [...new Set(G.edges.filter(e => !e.out && (e.from === id || e.to === id)).map(e => e.from === id ? e.to : e.from))]
      .filter(o => !(G.band(o) === 'core' && G.band(id) === 'core') && L.boxes[o]) : [];
    if (L && L.boxes[id]) svg.insertAdjacentHTML('beforeend', MapLayout.reach(L, id, far.map(o => ({id: o, other: o}))).map(r => {
      const es = G.edges.filter(e => (e.from === id && e.to === r.id) || (e.to === id && e.from === r.id)), out = es.some(e => e.from === id), inn = es.some(e => e.to === id);
      const pts = out ? r.points : [...r.points].reverse();
      return `<path class="medge fan reach" data-a="${esc(out ? id : r.id)}" data-b="${esc(out ? r.id : id)}" d="${rounded(pts.map(([x, y]) => [x + L.pad, y + L.pad]))}" marker-end="url(#marf)"${out && inn ? ' marker-start="url(#marf)"' : ''}/>`; }).join(''));
  }
  const lit = chosen || focus || cv.classList.contains('busy'), els = [...cv.querySelectorAll('.medge, .mlabel')], mark = el => el.dataset.a === id || el.dataset.b === id;
  els.filter(mark).forEach(el => { near.add(el.dataset.a); near.add(el.dataset.b); });
  // A part connected to the selected one by a line the level doesn't draw (to a row below, or any in focus mode), or
  // reached through another area, stands out (`linked`), its kind line kept as it is (a judge: "⇄ 20" and "→ via …"
  // in place of it said too much); what links them is in its tooltip and accessible name, and in the details.
  cv.querySelectorAll('.mbox.linked').forEach(b => { b.classList.remove('linked'); b.title = b.dataset.tip0 || ''; if (!b.dataset.tip0) b.removeAttribute('title'); b.setAttribute('aria-label', b.dataset.aria0 || b.getAttribute('aria-label')); });
  const name = plain(D.comps[id].title), link = (other, said) => { const box = cv.querySelector(`.mbox[data-part="${CSS.escape(other)}"]`); near.add(other); if (!box) return;
    if (!box.classList.contains('linked')) { box.dataset.tip0 = box.getAttribute('title') || ''; box.dataset.aria0 = box.getAttribute('aria-label'); }
    box.classList.add('linked'); box.title = said; box.setAttribute('aria-label', `${box.dataset.aria0}. ${said}`); };
  const tags = new Map();
  const lanes = !!PLACED.get(cv)?.lanes;
  if (chosen || focus) G.edges.filter(e => !e.out && (focus || lanes || !e.drawn) && (e.from === id || e.to === id)).forEach(e => {
    const other = e.from === id ? e.to : e.from, t = tags.get(other) || {out: false, in: false, n: 0};
    t[e.from === id ? 'out' : 'in'] = true; t.n += e.under.length; tags.set(other, t); });
  tags.forEach((t, other) => link(other, `${t.out && t.in ? `Both ways with ${name}` : t.out ? `${name} uses it` : `It uses ${name}`} · ${plural(t.n, 'link')}`));
  // A service reached only through a part in another area, and the parts reaching it that way, aren't faded: the
  // picture shows them connected.
  if (chosen || focus) {
    const via = D.comps[id].role === 'service' ? G.through(id).map(t => [t.by, t.via, 'in']) : G.members.filter(m => D.comps[m].role === 'service').flatMap(m => G.through(m).filter(t => t.by === id).map(t => [m, t.via, 'out']));
    via.forEach(([other, by, way]) => { if (tags.has(other) || near.has(other)) return;
      link(other, way === 'out' ? `${name} reaches it via ${plain(D.comps[by].title)}` : `It reaches ${name} via ${plain(D.comps[by].title)}`); });
  }
  svg.querySelectorAll('.medge.lreach').forEach(p => p.remove());
  if (lanes && (chosen || focus)) svg.insertAdjacentHTML('beforeend', laneReach(PLACED.get(cv), id, G.edges.filter(e => !e.out && (!e.drawn || PLACED.get(cv).unshown?.has(e.from + '>' + e.to)) && (e.from === id || e.to === id))
    .filter((e, i, all) => all.findIndex(o => (o.from === e.from && o.to === e.to) || (o.from === e.to && o.to === e.from)) === i)));
  const fade = chosen && near.size > 1;
  els.forEach(el => { const on = mark(el);
    el.classList.toggle('on', lit && on && !focus); el.classList.toggle('dim', fade && !on);
    if (el.matches('.medge')) { const m = focus ? 'marf' : lit && on ? 'marr-on' : 'marr'; el.setAttribute('marker-end', `url(#${m})`); if (el.hasAttribute('marker-start')) el.setAttribute('marker-start', `url(#${m})`); if (on) svg.append(el); } });
  cv.querySelectorAll('.mbox').forEach(b => { const on = b.dataset.part === id; b.classList.toggle('sel', on); b.setAttribute('aria-pressed', on); b.classList.toggle('dim', fade && !near.has(b.dataset.part)); });
  const out = new Set(G.edges.filter(e => e.out && (e.from === id || e.to === id)).map(e => e.from === id ? e.to : e.from));
  document.querySelectorAll('.mchip').forEach(c => { c.classList.toggle('on', chosen && out.has(c.dataset.chip)); c.classList.toggle('dim', chosen && out.size > 0 && !out.has(c.dataset.chip)); });
}
// Each row of chips keeps to one line of chips (the next line when not even one fits beside its title); the chips
// that don't fit fold into "+n more", which shows them all. At least one chip always shows.
function foldChips(){
  document.querySelectorAll('.mappanel .mchips').forEach(row => {
    const chips = [...row.querySelectorAll('.mchip')];
    if (!chips.length) return;
    const right = row.getBoundingClientRect().right, top = chips[0].getBoundingClientRect().top;
    const past = limit => chips.findIndex(c => { const r = c.getBoundingClientRect(); return r.right > limit + 0.5 || r.top > top + 2; });
    if (past(right) < 0) return;
    const cut = Math.max(1, past(right - 100));  // room for "+n more" at the end of the line
    chips.slice(cut).forEach(c => { c.hidden = true; });
    row.insertAdjacentHTML('beforeend', `<button class="mchipmore" type="button" aria-label="Show ${chips.length - cut} more (${esc(row.querySelector('.mchips-t')?.textContent || '')})">+${chips.length - cut} more</button>`);
    row.querySelector('.mchipmore').onclick = e => { e.stopPropagation(); chips.forEach(c => { c.hidden = false; }); e.target.remove(); };
  });
}
// A details panel taller than the window sticks by its end (a negative top), so all of it can be read as the page
// scrolls; a shorter one sticks 20 px from the top.
const PANEL_OBS = new ResizeObserver(() => stickPanel());
function stickPanel(){
  const d = document.querySelector('.mapgrid>#compdetail'); if (!d) return;
  d.style.top = Math.min(20, innerHeight - d.offsetHeight - 20) + 'px';
  fadePanel(d);
}
// The full-screen details sheet fades at its foot while there's more of it below.
const fadePanel = d => d.classList.toggle('more', !!UI.fs && d.scrollHeight - d.scrollTop - d.clientHeight > 2);
document.addEventListener('scroll', e => { if (e.target.id === 'compdetail') fadePanel(e.target); }, true);
// Opening a row or a section inside the sheet makes it longer.
document.addEventListener('toggle', e => { const d = e.target.closest?.('#compdetail'); if (d) fadePanel(d); }, true);
addEventListener('resize', stickPanel);
// The toolbar keeps to one row whatever the fonts make of its words: while its breadcrumb would wrap, Find becomes an
// icon that opens it (`t1`), then the buttons show their icons alone (`t2`), as on a phone. Measured, since how wide
// a font sets the words isn't known beforehand (Linux's fonts wrapped a row macOS's kept). A deep level's breadcrumb
// that still doesn't fit wraps, never cut.
function fitToolbar(){
  const t = document.querySelector('.maptool'), c = t?.querySelector('.crumbs'); if (!c) return;
  const wraps = () => c.offsetHeight > parseFloat(getComputedStyle(c).lineHeight) * 1.5;
  t.classList.remove('t1', 't2');
  for (const k of ['t1', 't2']) if (wraps()) t.classList.add(k);
}
addEventListener('resize', fitToolbar);
document.fonts?.ready.then(fitToolbar);
function initCanvas(){
  initFiles();
  fitToolbar();
  const panel = document.querySelector('.mapgrid>#compdetail'); if (panel) { PANEL_OBS.disconnect(); PANEL_OBS.observe(panel); stickPanel(); }
  foldChips();
  const mf = document.getElementById('mfiles');
  if (mf && UI.drill && location.hash.split('/').slice(2).filter(x => x !== 'part')[0] === UI.drill.to && !matchMedia('(prefers-reduced-motion: reduce)').matches) mf.animate([{opacity: 0, transform: 'scale(.97)'}, {opacity: 1, transform: 'none'}], {duration: 300, easing: 'ease-out'});
  const cv = document.getElementById('canvas');
  if (!cv) { UI.drill = null; return; }
  const scope = cv.dataset.scope, G = scopeGraph(scope), stage = document.getElementById('cam');
  const boxes = [...stage.querySelectorAll('.mbox')], pills = [...stage.querySelectorAll('.mlabel')];
  // Boxes as narrow as lets every title fit in two lines and every summary in three; a longer summary makes its box
  // taller, never cut. Measured as drawn, with the page's own fonts.
  stage.style.width = '4000px';
  // In lanes each box shows its kind and name only: the whole system reads at full size, and choosing a part shows
  // its summary beside the map.
  const svc = () => !!G.lanes;
  boxes.forEach(b => b.classList.toggle('slim', svc(b.dataset.part)));
  const lines = el => Math.round(el.offsetHeight / parseFloat(getComputedStyle(el).lineHeight));
  // "Used by 5 · 2 more through them" stays whole, inside its box.
  const inside = el => !el || el.getBoundingClientRect().right <= el.closest('.mbox').getBoundingClientRect().right - 10;
  const fits = summary => boxes.every(b => lines(b.querySelector('.mt')) <= 2 && (!summary || lines(b.querySelector('.ms')) <= 3) && lines(b.querySelector('.mkt')) <= 1
    && (!b.querySelector('.mtl') || lines(b.querySelector('.mt')) <= 1) && inside(b.querySelector('.mused')));
  const WIDTHS = [216, 232, 256, 280, 304, 328], widest = w => boxes.forEach(b => { b.style.width = w + 'px'; });
  const full = WIDTHS.find(w => (widest(w), fits(true))) || WIDTHS.at(-1);
  // Without their summaries (when even focus mode needs the room, maplayout.js readable()) boxes can be narrower: as
  // narrow as keeps every title to two lines.
  boxes.forEach(b => b.classList.add('compact'));
  const slim = WIDTHS.find(w => w >= full || (widest(w), fits(false))) || full;
  boxes.forEach(b => b.classList.remove('compact')); widest(full);
  const size = el => [Math.ceil(el.offsetWidth), Math.ceil(el.offsetHeight)];
  // Each box's size, and its size without the summary.
  const node = id => { const b = boxes.find(x => x.dataset.part === id), [w, h] = size(b);
    b.classList.add('compact'); b.style.width = slim + 'px'; const [sw, sh] = size(b); b.classList.remove('compact'); b.style.width = full + 'px';
    return {id, w, h, small: {w: sw, h: sh}}; };
  // Lanes draw their lines without labels: between rows each label took a slot of its own, and at this level they
  // say only how many links ("35 links"); choosing a part says its connections in words.
  const line = (e, i) => { const [lw, lh] = G.lanes ? [0, 0] : size(pills[i]); return {id: e.id, from: e.from, to: e.to, lw, lh}; };
  const within = ids => G.lines.map(line).filter(e => ids.includes(e.from) && ids.includes(e.to));
  // The layout favours a picture the canvas shows near full size. Its size is rounded, so a small resize keeps the picture.
  // The chips' band above the canvas takes its height from the canvas, so the panel keeps its height.
  cv.closest('.mappanel').style.setProperty('--band', (document.querySelector('.mappanel .mchipband')?.offsetHeight || 0) + 'px');
  // Beside the details, the map's panel ends inside the window (web-app.md, Readable first view) whatever the fonts
  // make of the page above it: the canvas gives up what the panel would run past the window's foot.
  if (!UI.fs && !single()) { const over = cv.closest('.mappanel').getBoundingClientRect().bottom + scrollY - innerHeight;
    if (over > 0) cv.style.height = Math.max(380, cv.clientHeight - Math.ceil(over)) + 'px'; }
  // The room Fit has (the canvas less its margins), rounded down so a small resize keeps the picture. The layout
  // favours a picture shown near full size; a graph that can't be read whole at 85 % is focus mode (maplayout.js
  // readable()), its parts in a grid with the selected part's lines and tags.
  // The map's own controls cover its lower right corner; the drawing is fitted above them.
  const PADF = 16, foot = () => { const m = document.querySelector('.mapctl'); return m && getComputedStyle(m).position === 'absolute' ? Math.max(PADF, m.offsetHeight + 16) : PADF; };
  const view = [cv.clientWidth - 2 * PADF, cv.clientHeight - PADF - foot()].map(v => Math.max(200, Math.floor(v / 10) * 10));
  // In lanes (the whole system of a map sorted into layers) each part keeps its lane's rows.
  // A box in lanes is as wide as its name and kind line need, with room for its chevron when it opens. The boxes of
  // the project's own lanes share the widest of those; the outside services (their names alone) and the quiet row keep
  // their own.
  const own = id => { const b = boxes.find(x => x.dataset.part === id); b.style.width = 'max-content'; const w = Math.max(G.lanes && D.comps[id].role === 'service' ? 0 : 132, Math.min(slim, Math.ceil(b.offsetWidth) + 1 + (canOpen(id) ? 20 : 0))); b.style.width = full + 'px'; return w; };  // offsetWidth rounds down: +1 keeps a name that just fits on its line
  const ours = G.lanes ? G.core.filter(id => D.comps[id].role !== 'service') : [], laneW = ours.length ? Math.min(168, Math.max(...ours.map(own))) : 0;  // a long name wraps to two lines rather than widen every box
  // A lane's box at its width: as tall as its name needs there.
  const tallAt = (id, w) => { const b = boxes.find(x => x.dataset.part === id); b.style.width = w + 'px'; const h = Math.ceil(b.offsetHeight); b.style.width = full + 'px'; return h; };
  const laneBox = (id, w) => ({...node(id), w, h: tallAt(id, w), small: {w, h: tallAt(id, w)}});
  const coreNode = id => G.lanes ? {...laneBox(id, ours.includes(id) ? laneW : own(id)), rank: G.rank(id)} : node(id);
  const rows = [['shared', G.shared], ['support', G.support]].map(([key, ids]) => ({key, title: G.lanes && key === 'support' ? 'Behind the scenes' : BAND[key], nodes: ids.map(id => svc(id) ? laneBox(id, own(id)) : node(id)), edges: within(ids)}));
  const spec = {core: {nodes: G.core.map(coreNode), edges: within(G.core)}, rows}, key = JSON.stringify([spec, view]);
  if (!LAYOUTS.has(key)) LAYOUTS.set(key, MapLayout.readable(spec, {view, pad: PAD, services: G.core.filter(id => D.comps[id].role === 'service'),
    ...(G.lanes ? {lanes: G.lanes, dirs: ['TB']} : {})}));
  const L = LAYOUTS.get(key), P = L.pad;  // this layout's margin round the drawing
  cv.classList.toggle('focus', L.focus);
  if (L.compact) G.core.forEach(id => { const b = boxes.find(x => x.dataset.part === id); b.classList.add('compact'); b.title = D.comps[id].summary; });
  const W = L.bounds.w + 2 * P, H = L.bounds.h + 2 * P, byId = new Map(L.edges.map(e => [e.id, e])), lay = `${view}|${W}x${H}|${L.focus}`;
  const at = (el, r) => { el.style.left = r.x + P + 'px'; el.style.top = r.y + P + 'px'; };
  boxes.forEach(b => { const r = L.boxes[b.dataset.part]; at(b, r); b.style.width = r.w + 'px'; });
  G.lines.forEach((e, i) => { const placed = byId.get(e.id); if (placed && placed.label) at(pills[i], placed.label); else pills[i].hidden = true; });
  stage.querySelectorAll('.mband-t, .mlane-i, .mlane-sep').forEach(t => t.remove());
  L.titles.filter(t => t.title).forEach(t => stage.insertAdjacentHTML('beforeend', `<p class="mband-t" style="left:${t.x + P}px;top:${t.y + P}px">${esc(t.title)}</p>`));
  // Each lane's icon in the gutter, level with its first row (its title and what it means open from it: laneTip), and
  // a quiet rule between two lanes, under the lines.
  laneTip(null);
  (L.lanes || []).forEach((l, i, all) => {
    stage.insertAdjacentHTML('beforeend', `<button type="button" class="mlane-i" data-lane="${esc(l.key)}" data-lane-title="${esc(l.title)}" aria-label="${esc(l.title)}" aria-expanded="false" aria-controls="lanetip" style="left:${P}px;top:${l.top + P + 4}px">${icon(MapScope.LANE_ICONS[l.key] || 'map')}</button>`);
    if (i) stage.insertAdjacentHTML('afterbegin', `<span class="mlane-sep" aria-hidden="true" style="left:${P}px;width:${L.bounds.w}px;top:${Math.round((all[i - 1].bottom + l.top) / 2) + P}px"></span>`);
  });
  const svg = stage.querySelector('.medges'), arrow = (id, cls, s = 8) => `<marker id="${id}" viewBox="0 0 10 10" refX="9.6" refY="5" markerWidth="${s}" markerHeight="${s}" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0 1 10 5 0 9z" class="${cls}"/></marker>`;
  svg.setAttribute('width', W); svg.setAttribute('height', H); svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.innerHTML = `<defs>${arrow('marr', 'marr')}${arrow('marr-on', 'marr on')}${arrow('marf', 'marr', 11)}</defs>` + G.lines.filter(e => byId.has(e.id)).map(e => edgePath(e, byId.get(e.id).points, false, P)).join('')
    + (L.rowsOnly ? laneSteps(L, G.lines).map(([e, pts]) => edgePath(e, pts, false, P)).join('') : '');
  stage.style.width = W + 'px'; stage.style.height = H + 'px';
  PLACED.set(cv, L);
  highlight(cv, UI.mapSel[scope], !!cv.dataset.named);
  stage.classList.add('placed');

  const zl = document.getElementById('zoomlbl'), fitBtn = document.querySelector('[data-fit]');
  // A level whose drawing shows whole at 85 % or more in less than the canvas's height gets a canvas as tall as the
  // drawing (two parts had a 640 px canvas, mostly empty); full screen keeps the whole window.
  if (!UI.fs && !L.tall) { const k1 = Math.min(1, (cv.clientWidth - 2 * PADF) / W), need = Math.ceil(PADF + H * k1 + foot());
    if (k1 >= 0.85 && need < cv.clientHeight) cv.style.height = Math.max(need, 180) + 'px'; }
  // Lanes that don't all fit (the quiet row past the canvas's foot, or lanes in rows on a narrow canvas) get a canvas
  // as tall as all of them at the zoom they're shown at, so none sits under the map's controls; the page scrolls.
  if (!UI.fs && L.lanes && (L.tall || L.rowsOnly)) { const k1 = Math.min(1, (cv.clientWidth - 2 * PADF) / W);  // the canvas grows to fit, so only its width limits
    cv.style.height = Math.ceil(PADF + H * k1 + foot()) + 'px'; }
  const seen = (b, k, c) => k.x + (b.x + P) * k.k >= -1 && k.y + (b.y + P) * k.k >= -1 && k.x + (b.x + P + b.w) * k.k <= c.width + 1 && k.y + (b.y + P + b.h) * k.k <= c.height + 1;
  const apply = () => { if (laneTipOf()) laneTip(null);  // the card stays by its icon: moving the map closes it
    const k = UI.cam[scope], c = cv.getBoundingClientRect(), pct = Math.round(k.k * 100) + '%';
    stage.style.transform = `translate(${k.x}px, ${k.y}px) scale(${k.k})`; zl.textContent = pct; fitBtn.setAttribute('aria-label', `Fit the map (now ${pct})`);
    k.cw = c.width; k.ch = c.height; };
  // When the canvas changes size (a resize, or a view kept from a wider window), what was in its middle stays there.
  const keepCentre = () => { const k = UI.cam[scope], c = cv.getBoundingClientRect();
    if (k.cw && (k.cw !== c.width || k.ch !== c.height)) { k.x += (c.width - k.cw) / 2; k.y += (c.height - k.ch) / 2; } };
  UI.mapActive = false;
  // A press on the map lets the wheel move it; nothing marks the map for it (a box after a click reads as focus).
  cv.addEventListener('pointerdown', e => { UI.mapActive = true; UI.pointer = e.pointerType; });
  // A graph whose rows don't fit under it (`tall`) is shown whole, at the top; the rows are reached by moving the map.
  // `overview`: the Fit button, which shows the level from its top; the first view keeps the selected part in sight,
  // moving the map as little as brings it whole into view (on a phone it was out of sight below the graph's top).
  const fit = overview => { const c = cv.getBoundingClientRect(), pad = PADF, top = 0, room = c.height - foot();
    const k = Math.min(1, (c.width - 2 * pad) / W, (room - pad) / (L.tall && !L.lanes ? L.head + 2 * P : H));
    // Lanes in rows (a narrow canvas) are shown as wide as the canvas, from their top; the map moves down to the rest.
    if (L.rowsOnly) { UI.cam[scope] = {k, x: (c.width - W * k) / 2, y: top + pad}; }
    else if (L.lanes || k >= 0.85) UI.cam[scope] = {k, x: (c.width - W * k) / 2, y: L.tall ? top + pad : top + pad + (room - pad - H * k) / 2};
    else if (cv.classList.contains('focus')) {
      const kf = 0.85, b = L.boxes[UI.mapSel[scope]], x = (c.width - W * kf) / 2;
      let y = top + pad;
      if (b && overview !== true && y + (b.y + P + b.h) * kf > room - 2) {
        const above = Math.max(-Infinity, ...Object.values(L.boxes).filter(o => o.y + o.h <= b.y && o.x < b.x + b.w && o.x + o.w > b.x).map(o => o.y + o.h));
        const room = above === -Infinity ? pad : Math.min(pad, Math.max(2, (b.y - above) * kf - 2));
        y = top + room - (b.y + P) * kf;
      }
      UI.cam[scope] = {k: kf, x, y};
    }
    // Lanes too wide to show whole start at their left, where their titles are.
    else if (!UI.mapSel[scope]) UI.cam[scope] = {k: 0.85, x: L.lanes ? Math.min(pad, (c.width - W * 0.85) / 2) : (c.width - W * 0.85) / 2, y: top + pad};
    else {
      const sel = UI.mapSel[scope], near = new Set([sel]);
      G.edges.forEach(e => { if (e.from === sel) near.add(e.to); if (e.to === sel) near.add(e.from); });
      const bs = [...near].map(id => L.boxes[id]), x0 = Math.min(...bs.map(b => b.x)) + P, y0 = Math.min(...bs.map(b => b.y)) + P;
      const x1 = Math.max(...bs.map(b => b.x + b.w)) + P, y1 = Math.max(...bs.map(b => b.y + b.h)) + P;
      const want = Math.min(1, (c.width - 2 * pad) / (x1 - x0), (room - pad) / (y1 - y0)), kn = Math.max(0.85, want);
      // When even the neighbours don't fit, the selected part itself is what's centred.
      const b = L.boxes[sel], [mx, my] = want >= 0.85 ? [(x0 + x1) / 2, (y0 + y1) / 2] : [b.x + P + b.w / 2, b.y + P + b.h / 2];
      UI.cam[scope] = {k: kn, x: c.width / 2 - mx * kn, y: (pad + room) / 2 - my * kn};
    }
    const sb = overview !== true && L.boxes[UI.mapSel[scope]], cam = UI.cam[scope];
    if (sb) { const edge = (lo, hi, a, z) => hi > z ? z - hi : lo < a ? a - lo : 0;
      cam.y += edge(cam.y + (sb.y + P) * cam.k, cam.y + (sb.y + P + sb.h) * cam.k, pad, room); cam.y += Math.max(0, pad - (cam.y + (sb.y + P) * cam.k));
      cam.x += edge(cam.x + (sb.x + P) * cam.k, cam.x + (sb.x + P + sb.w) * cam.k, pad, c.width - pad); }
    cam.lay = lay;
    apply(); };
  const zoomAt = (f, px, py) => { const c = UI.cam[scope], k = Math.max(.3, Math.min(2, c.k * f)); c.x = px - (px - c.x) * (k / c.k); c.y = py - (py - c.y) * (k / c.k); c.k = k; apply(); };
  const drill = UI.drill && UI.drill.to === scope ? UI.drill : null;
  UI.drill = null;
  // A camera kept from another picture of this level (another canvas size, so another layout) means nothing here.
  if (UI.cam[scope] && UI.cam[scope].lay === lay) { keepCentre(); apply(); } else fit();
  // A canvas whose width changes much (the window resized) is laid out again for its new room; its height is the
  // page's own doing and never does.
  const laidW = cv.clientWidth;
  new ResizeObserver(() => { if (!cv.isConnected || !cv.clientWidth) return; keepCentre(); apply();
    if (Math.abs(cv.clientWidth - laidW) > 40 && !UI.fs) { clearTimeout(UI.relayout); UI.relayout = setTimeout(() => { if (cv.isConnected) render(true); }, 200); } }).observe(cv);
  // Opening a part grows its level out of the box that was opened.
  if (drill && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const end = stage.style.transform, k0 = Math.min(drill.w / W, drill.h / H);
    stage.style.transition = 'none'; stage.style.opacity = '.3';
    stage.style.transform = `translate(${drill.x + (drill.w - W * k0) / 2}px, ${drill.y + (drill.h - H * k0) / 2}px) scale(${k0})`;
    stage.getBoundingClientRect();
    stage.style.transition = 'transform 300ms ease-out, opacity 300ms ease-out'; stage.style.transform = end; stage.style.opacity = '';
    setTimeout(() => { stage.style.transition = ''; }, 320);
  }
  // A part off the canvas is brought into view when the keyboard reaches it. A click never moves the map.
  const show = id => { const b = L.boxes[id], k = UI.cam[scope], c = cv.getBoundingClientRect();
    if (b && !seen(b, k, c)) { k.x = c.width / 2 - (b.x + P + b.w / 2) * k.k; k.y = c.height / 2 - (b.y + P + b.h / 2) * k.k; apply(); } };
  cv.addEventListener('focusin', e => { const b = e.target.closest('.mbox'); if (b && b.matches(':focus-visible')) show(b.dataset.part); });
  // Moves the map as little as brings a part whole between two heights of the window (`lo`, `hi`), when it isn't.
  cv.reveal = (id, lo, hi) => { const b = L.boxes[id], k = UI.cam[scope], c = cv.getBoundingClientRect(); if (!b || hi - lo < 40) return;
    const y0 = c.top + k.y + (b.y + P) * k.k, y1 = y0 + b.h * k.k, x0 = c.left + k.x + (b.x + P) * k.k, x1 = x0 + b.w * k.k;
    if (y0 < lo || y1 > hi) k.y += (lo + hi) / 2 - (y0 + y1) / 2;
    if (x0 < c.left || x1 > c.right) k.x += (c.left + c.right) / 2 - (x0 + x1) / 2;
    apply(); };
  // Focus would scroll the canvas itself to a box out of view (where `overflow: clip` isn't supported); the camera does that.
  cv.addEventListener('scroll', () => { cv.scrollLeft = 0; cv.scrollTop = 0; });
  let drag = null;
  cv.addEventListener('pointerdown', e => { if (e.button !== 0) return; drag = {x:e.clientX, y:e.clientY, cx:UI.cam[scope].x, cy:UI.cam[scope].y, id:e.pointerId, moved:false}; });
  cv.addEventListener('pointermove', e => { if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;   // a small wobble is still a click
    if (!drag.moved) { drag.moved = true; cv.setPointerCapture(drag.id); cv.classList.add('dragging'); }
    UI.cam[scope].x = drag.cx + dx; UI.cam[scope].y = drag.cy + dy; apply(); });
  const end = () => { if (drag && drag.moved) { UI.dragged = true; setTimeout(() => { UI.dragged = false; }); } drag = null; cv.classList.remove('dragging'); };
  cv.addEventListener('pointerup', end); cv.addEventListener('pointercancel', end);
  // A lane's icon: its card shows on hover (after a moment) and keyboard focus, and stays on a click or tap.
  let hover = 0;
  cv.addEventListener('pointerover', e => { const b = e.target.closest?.('.mlane-i'); if (!b || e.pointerType !== 'mouse' || laneTipOf() === b) return;
    clearTimeout(hover); hover = setTimeout(() => laneTip(b, false), 250); });
  cv.addEventListener('pointerout', e => { const b = e.target.closest?.('.mlane-i'); if (!b || b.contains(e.relatedTarget)) return; clearTimeout(hover); laneTipLeave(); });
  cv.addEventListener('focusin', e => { const b = e.target.closest?.('.mlane-i'); if (b && b.matches(':focus-visible')) laneTip(b, false); });
  cv.addEventListener('focusout', e => { if (e.target.closest?.('.mlane-i')) laneTipLeave(); });
  cv.addEventListener('click', e => { const b = e.target.closest('.mlane-i'); if (!b || UI.dragged) return;
    clearTimeout(hover); laneTip(laneTipOf() === b && LANETIP.pinned ? null : b, true); });
  cv.addEventListener('wheel', e => { const r = cv.getBoundingClientRect();
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * .0025), e.clientX - r.left, e.clientY - r.top); }
    else if (UI.mapActive) { e.preventDefault(); UI.cam[scope].x -= e.deltaX; UI.cam[scope].y -= e.deltaY; apply(); } }, {passive:false});
  const open = b => { clearTimeout(detailScroll); drillFrom(b); location.hash = mapHref(b.dataset.part); };
  cv.addEventListener('click', e => { const b = e.target.closest('.mbox'); if (b && !UI.dragged) selectNode(b.dataset.part, UI.pointer !== 'touch'); });
  // In full screen a part with parts inside opens in place; a leaf's own page has no diagram, so there it shows the
  // leaf's details (with its Open button) rather than leaving full screen.
  const enter = b => { const id = b.dataset.part;
    if (UI.fs && !children(id).length) { selectNode(id); if (!UI.fsDetail) { UI.fsDetail = true; render(true); } return; }
    if (canOpen(id)) open(b); else selectNode(id); };
  cv.addEventListener('dblclick', e => { const b = e.target.closest('.mbox'); if (b) enter(b); });
  // Enter opens a part; Space selects it, as a click does; the arrow keys select the next part that way.
  cv.addEventListener('keydown', e => { const b = e.target.closest?.('.mbox'); if (!b) return;
    if (ARROWS[e.key]) { e.preventDefault(); stepPart(ARROWS[e.key]); return; }
    if (e.key !== 'Enter') return; e.preventDefault(); enter(b); });
  document.querySelector('[data-fit]').onclick = () => fit(true);
  document.querySelectorAll('[data-zoom]').forEach(b => b.onclick = () => { const r = cv.getBoundingClientRect(); zoomAt(b.dataset.zoom > 0 ? 1.2 : 1/1.2, r.width/2, r.height/2); });
}
// Full screen (DESIGN.md, Detail standard): the diagram fills the window, its details a sheet beside it (below it in
// one column) that can be hidden; the button or F enters, Esc or the button leaves. The level is laid out again for the
// bigger canvas (more levels drawn whole), the selection kept; leaving puts the page back as it was (its scroll, and
// each level's camera from before). The browser's own full screen when it allows it, the page's overlay always.
const fullButton = () => `<button class="btn icon" type="button" data-fullscreen aria-pressed="${!!UI.fs}" aria-label="${UI.fs ? 'Leave full screen' : 'Full screen'}" title="${UI.fs ? 'Leave full screen (Esc)' : 'Full screen (F)'}">${icon(UI.fs ? 'shrink' : 'full')}</button>`;
function setFull(on, quiet){
  if (!!on === !!UI.fs) return;
  if (on) {
    UI.fsBack = {y: scrollY, cam: Object.fromEntries(Object.entries(UI.cam).map(([k, v]) => [k, {...v}]))};
    // The details sheet starts open beside a wide diagram, hidden under a narrow one (it would take half of it).
    UI.fs = true; UI.fsDetail = !matchMedia('(max-width:1080px)').matches;
    document.body.classList.add('fullmap');
    document.documentElement.requestFullscreen?.().catch(() => {});
  } else {
    UI.fs = false;
    document.body.classList.remove('fullmap');
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    const back = UI.fsBack; UI.fsBack = null;
    if (back) Object.entries(back.cam).forEach(([k, v]) => { UI.cam[k] = v; });
    if (quiet) return;
    render(true);
    if (back) window.scrollTo(0, back.y);
    return;
  }
  render(true);
}
// The browser's Esc leaves its own full screen first; the page follows.
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && UI.fs) setFull(false); });
document.addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.('input, textarea, select, [contenteditable]')) return;
  if (e.key === 'Escape' && UI.fs) { e.preventDefault(); setFull(false); return; }
  if ((e.key === 'f' || e.key === 'F') && document.querySelector('[data-fullscreen]')) { e.preventDefault(); setFull(!UI.fs); }
});
// The arrow keys move the selection to the nearest part that way (the nearer in line, the better), and the focus with
// it, as they move a flow's step; in full screen wherever the focus is (it starts on Leave full screen).
const ARROWS = {ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1]};
function stepPart([dx, dy]){
  const cv = document.getElementById('canvas'); if (!cv) return;
  const mid = b => { const r = b.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const cur = cv.querySelector('.mbox.sel') || cv.querySelector('.mbox'); if (!cur) return;
  const [x, y] = mid(cur);
  const next = [...cv.querySelectorAll('.mbox')].filter(b => b !== cur).map(b => { const [bx, by] = mid(b), along = (bx - x) * dx + (by - y) * dy, across = Math.abs((bx - x) * dy + (by - y) * dx);
    return {b, along, score: along + 2 * across}; }).filter(o => o.along > 10).sort((a, b) => a.score - b.score)[0];
  if (!next) return;
  selectNode(next.b.dataset.part);
  next.b.focus();
}
document.addEventListener('keydown', e => {
  if (!UI.fs || !ARROWS[e.key] || e.altKey || e.ctrlKey || e.metaKey || e.target.closest?.('input, textarea, select, [contenteditable], .mbox, [data-fstep]') || !document.getElementById('canvas')) return;
  e.preventDefault(); stepPart(ARROWS[e.key]); });
// On touch the disclosure may sit at the screen’s foot. Opening it should show its first content
// above the dock, without moving the canvas or toggling the summary on Back.
document.addEventListener('click', e => {
  const summary = e.target.closest?.('#compdetail :is(.part-context,.pconns) summary');
  if (!summary || summary.parentElement.open || !matchMedia(PHONE).matches || UI.fs) return;
  const detail = summary.parentElement;
  requestAnimationFrame(() => {
    if (!detail.open || !detail.isConnected) return;
    const first = detail.querySelector('.disclosure-body .list li, .prose p, .prose li, ul li, .small.soft');
    const dock = document.querySelector('.top');
    const end = getComputedStyle(dock).visibility === 'hidden' ? innerHeight : dock.getBoundingClientRect().top;
    const enough = (first || summary).getBoundingClientRect().bottom + 8;
    if (enough > end) window.scrollBy(0, enough - end);
  });
});
let detailScroll;
function selectNode(id, mouse){
  const cv = document.getElementById('canvas'), scope = cv.dataset.scope;
  UI.mapSel[scope] = id; cv.dataset.named = '1'; (UI.mapChosen = UI.mapChosen || {})[scope] = true;
  highlight(cv, id, true);
  const detail = document.getElementById('compdetail');
  detail.innerHTML = compDetail(id, scope);
  stickPanel();
  history.replaceState(null, '', mapHref(scope, id));
  // Show the whole inspector header and its primary action. Never move the map camera
  // merely to fit selected text next to the viewport chrome.
  clearTimeout(detailScroll);
  const show = () => {
    const phone = matchMedia(PHONE).matches;
    if (phone) {
      const t = document.querySelector('.top').getBoundingClientRect().top;
      const frame = cv.getBoundingClientRect(), box = cv.querySelector('.mbox.sel').getBoundingClientRect();
      const action = detail.querySelector('[data-open]') || detail.querySelector('.part-file-link') || detail.querySelector('.mdo');
      const last = action?.getBoundingClientRect().bottom;
      // Preserve the shared view when there is room for the visible part AND an actionable inspector.
      // Otherwise show the inspector and offer a return to the exact selected graph position.
      const bounds = [Math.max(0,(last ?? t) + 10 - t), Math.max(0,box.top - 10)];
      if (box.top >= frame.top && box.bottom <= frame.bottom && bounds[0] <= bounds[1]) {
        if (bounds[0]) window.scrollBy(0,bounds[0]);
        return;
      }
    }
    detail.scrollIntoView({block:'start'});
    if (phone) detail.querySelector('h2')?.focus({preventScroll:true});
  };
  if (single()) { if (mouse) detailScroll = setTimeout(show, 310); else if (UI.pointer === 'touch') show(); }
}
