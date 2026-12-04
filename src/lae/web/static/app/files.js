// How it works: the Files tab.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

// Every file that needs a line has one (a package file that only re-exports, or a file that isn't code, needs none).
const allDescribed = c => c.fileCount > 0 && c.described > 0 && c.described >= c.fileCount - (c.needNone || 0);
// A part with no parts inside opens to its files: grouped by folder, each with what it's responsible for.
function partFiles(id){
  const c = D.comps[id], described = c.described;
  const tool = `<div class="maptool"><span class="scope"><a class="btn small" href="${partHref(id)}" aria-label="Up one level">${icon('up')}Up</a>${crumbs(id)}</span></div>`;
  return `<div class="mapgrid"><section class="panel mappanel" aria-labelledby="files-h"><h2 id="files-h" class="sr">Files of ${esc(c.title)}</h2>${tool}
    <div class="mfiles" id="mfiles">${partStory(c)}${c.does || c.canDo ? '<h3 class="mfiles-h">Files</h3>' : ''}${c.fileCount ? `<p class="small soft fsum mfilesline">${[plural(c.fileCount, 'file'), allDescribed(c) ? 'all described by your agent' : described ? `${described} described by your agent` : '', c.files.length < c.fileCount ? `${c.files.length} listed here` : ''].filter(Boolean).join(' · ')}<a class="btn small quiet" href="#/map/files/${id}">Show in Files</a></p>${fileList(c, '', 3)}` : '<p class="soft">No files belong to this part yet.</p>'}${c.paths.length ? `<details class="tech"><summary>Where its files are</summary><p class="mono" style="margin-top:8px">${esc(c.paths.join(', '))}</p></details>` : ''}${authoredSections(c, id, false)}</div></section>
    <article class="panel detail" id="compdetail" aria-labelledby="ct">${compDetail(id, parentOf(id), true)}</article></div>`;
}
// Files grouped by folder. A folder of more than 15 files shows the described ones and folds the rest away.
// `href`: where each row leads (its part on the map); `bare`: list names only (files on no part have no description).
// Which files still need a line is `lae map files`' rule (mapping.file_roles): a folder line that counts covers the
// files under it (`covered`), and its words go once on the folder's heading; files that need no line (`noLine`: a
// package file that only re-exports, anything that isn't code) say so quietly. Only the rest say "Not described yet".
const NO_LINE = {'package file': 'Package file, nothing to describe', 'not code': 'Not code, no description needed'};
function fileList(c, href, level, bare){
  const role = new Map(c.keyFiles.filter(([p, r]) => r && !p.endsWith('/'))), covered = c.covered || {}, noLine = c.noLine || {};
  const folders = c.keyFiles.filter(([p, r]) => r && p.endsWith('/'));
  const folderLine = dir => folders.filter(([p]) => (dir + '/').startsWith(p)).sort((a, b) => b[0].length - a[0].length)[0];
  const folderRole = dir => folderLine(dir)?.[1], said = new Set();
  // A folder line's words go on the first heading it covers, not again on each folder inside it.
  const headingRole = dir => { const line = !bare && folderLine(dir); if (!line || said.has(line[0])) return ''; said.add(line[0]); return line[1]; };
  // When none of a part's files is described, that is said once rather than on every row.
  const none = !bare && !c.files.some(f => role.has(f) || covered[f]);
  bare = bare || none;
  const groups = new Map();
  c.files.forEach(f => { const dir = f.includes('/') ? f.slice(0, f.lastIndexOf('/')) : ''; if (!groups.has(dir)) groups.set(dir, []); groups.get(dir).push(f); });
  const row = f => { const r = role.get(f), body = `<span class="fn mono">${esc(f.slice(f.lastIndexOf('/') + 1)).replace(/[_-]/g, '$&<wbr>').replace(/\.(?=[^.]+$)/, '<wbr>.')}</span>${bare || covered[f] ? '' : r ? `<span class="fr">${rich(r)}</span>` : `<span class="fr muted">${noLine[f] ? NO_LINE[noLine[f]] || 'No description needed' : 'Not described yet'}</span>`}`;
    return `<li data-find="${esc((f + ' ' + (r || (covered[f] && folderRole(f.slice(0, f.lastIndexOf('/')))) || '')).toLowerCase())}" title="${esc(f)}">${href ? `<a class="frow" href="${href}">${body}</a>` : `<div class="frow">${body}</div>`}</li>`; };
  // A folder's path, kept to its last 32 characters (from a "/"), the whole path on hover.
  const path = d => { const full = d + '/'; if (full.length <= 34) return `<span class="mono fpath">${esc(full)}</span>`;
    const tail = full.slice(-33), cut = tail.indexOf('/'); return `<span class="mono fpath" title="${esc(full)}">…${esc(cut >= 0 && cut < tail.length - 1 ? tail.slice(cut) : tail)}</span>`; };
  // Its own line first, then those its folder's line covers, those that need none, and last the ones waiting for a line.
  const rank = f => role.has(f) ? 0 : covered[f] ? 1 : noLine[f] ? 2 : 3, described = fs => [...fs].sort((a, b) => rank(a) - rank(b));
  return (none ? '<p class="small muted fnone">Not described yet: your agent adds what each file is for when it next updates the map.</p>' : '') + [...groups.keys()].sort().map(dir => {
    const fs = groups.get(dir), fr = headingRole(dir), many = fs.length > 15, shown = many ? fs.filter(f => role.has(f)) : described(fs), rest = many ? fs.filter(f => !role.has(f)) : [];
    return `<div class="fgroup"><h${level + 1} class="fdir">${dir ? path(dir) : '<span>Project folder</span>'}${fr ? `<span class="fr">${rich(fr)}</span>` : ''}</h${level + 1}>${shown.length ? `<ul class="flist">${shown.map(row).join('')}</ul>` : ''}${rest.length ? `<details class="fmore"><summary>${plural(rest.length, shown.length ? 'more file' : 'file')}</summary><ul class="flist">${rest.map(row).join('')}</ul></details>` : ''}</div>`;
  }).join('');
}
// Which files are responsible for what, by top-level part and then by part (UI-CLARITY-REQUIREMENTS.md §6.1: the
// project's own structure, not a folder tree). The areas start closed, each its name, one line and how many files; one
// opens at a time (initFiles), the filter opens those with a match, and `#/map/files/<part>` opens at that part.
function vFiles(){
  const head = `<div class="page"><div class="head"><h1>How it works</h1></div>${mapTabs('files')}`;
  if (!Object.keys(D.comps).length) return head + `<section class="panel empty">The files appear once there’s a map. Your agent draws it as the project takes shape.</section></div>`;
  const comps = Object.values(D.comps), shown = comps.reduce((n, c) => n + c.files.length, 0), total = comps.reduce((n, c) => n + c.fileCount, 0);
  // How many files a part has and how many say what they're for ("all described": every one that needs a line).
  const count = c => `<span class="fcount small muted">${plural(c.fileCount, 'file')}${allDescribed(c) ? ' · all described' : c.described ? ` · ${c.described} described` : ''}</span>`;
  // A part in an open area: a heading with its name, how many files and its summary, the button that opens its files;
  // one part opens at a time (an area's whole list ran to thousands of pixels). `self`: the own files of a part with
  // parts inside ("In Ordering online itself"). `depth`: how many levels under its area (`--ind`, so what each file does still
  // starts on one line down the page). An area's own files, when it has no parts inside, show as they are.
  const part = (id, depth, self) => { const c = D.comps[id];
    const files = `${c.files.length ? fileList(c, partHref(id), self && !depth && !children(id).length ? 2 : 3) : '<p class="small muted">No files yet.</p>'}${c.files.length < c.fileCount ? `<p class="small muted">and ${c.fileCount - c.files.length} more not listed</p>` : ''}`;
    if (self && !children(id).length) return `<div class="fpart">${files}</div>`;
    return `<div class="fpart"${self ? '' : ` id="files-${esc(id)}"`} data-fp="${esc(id)}${self ? ':self' : ''}" style="--ind:${depth * 16}px"><h3 class="fpart-h"><button class="fpart-t" type="button" data-fpart="${esc(id)}${self ? ':self' : ''}" aria-expanded="false" aria-controls="fpb-${esc(id)}"><span class="fpart-n">${self ? `In ${rich(c.title)} itself` : rich(c.title)}</span>${count(c)}${self ? '' : `<span class="small soft fpart-sum">${rich(c.summary)}</span>`}</button></h3><div class="fpart-b" id="fpb-${esc(id)}" hidden>${self ? '' : `<p class="small fsec-map"><a href="${partHref(id)}">Show ${rich(c.title)} on the map</a></p>`}${files}</div></div>`; };
  // An area's parts, as many as its heading says: a part with parts inside is a heading with its count, and its parts
  // under it one indent (16 px, a rule line) further in; its own files first, as "In … itself". The same at every level.
  const level = (id, depth) => children(id).map(k => children(k).length
    ? `<div class="fgrp" id="files-${esc(k)}" style="--ind:${depth * 16}px"><h3 class="fgrp-h">${rich(D.comps[k].title)} <span class="fcount small muted">${plural(children(k).length, 'part')} inside · ${plural(allFiles(k), 'file')}</span></h3><div class="fgrp-b">${D.comps[k].files.length ? part(k, depth + 1, true) : ''}${level(k, depth + 1)}</div></div>`
    : part(k, depth, false)).join('');
  // An area's heading is the button that opens it: its name, how many files, and its summary in one line.
  const area = (id, title, line, count, body, link) => `<section class="panel fsec" id="files-${esc(id)}" data-area="${esc(id)}"><div class="panel-h"><h2><button class="fsec-t" type="button" data-farea="${esc(id)}" aria-expanded="false" aria-controls="fbody-${esc(id)}"><span class="fsec-n">${title}</span><span class="small muted fsec-c">${count}</span><span class="small soft fsec-sum">${line}</span></button></h2></div><div class="fbody" id="fbody-${esc(id)}" hidden>${link}${body}</div></section>`;
  const section = id => { const c = D.comps[id], n = allFiles(id), k = children(id).length;
    return area(id, rich(c.title), rich(c.summary), [k && plural(k, 'part') + ' inside', plural(n, 'file')].filter(Boolean).join(' · '),
      (c.files.length ? part(id, 0, true) : '') + level(id, 0) || '<p class="small soft">No files yet.</p>', `<p class="small fsec-map"><a href="${partHref(id)}">Show ${rich(c.title)} on the map</a></p>`); };
  const M = D.mapFiles || {unmapped: [], unmappedN: 0};
  const none = M.unmappedN ? area('none', 'Not in any part', 'These files belong to no part yet, so the map doesn’t show them. Your agent adds them to a part when it next updates the map.', plural(M.unmappedN, 'file'),
    `${fileList({files: M.unmapped, keyFiles: []}, '', 2, true)}${M.unmappedN > M.unmapped.length ? `<p class="small muted">and ${M.unmappedN - M.unmapped.length} more</p>` : ''}`, '') : '';
  return head + `<div class="fbar"><label class="sr" for="filefind">Find a file</label><input class="search" id="filefind" type="search" placeholder="Find a file, or what it does" autocomplete="off" value="${esc(UI.fileQ || '')}"><span class="small muted" id="filecount" aria-live="polite"></span></div>
    ${shown < total ? `<p class="small soft" style="margin:-6px 0 14px">Listing ${shown} of ${total} files; each part lists its described files first.</p>` : ''}
    <div class="fsecs">${children('root').filter(id => allFiles(id)).map(section).join('')}${none}</div><p class="panel empty" id="filenone" hidden>No file matches.</p></div>`;
}
const FILE_TEXT = new WeakMap();
// Wrap each place a word appears in an element's text in <mark>, leaving its markup (code, line breaks) as it is.
function markWords(el, words){
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), nodes = [];
  while (walk.nextNode()) nodes.push(walk.currentNode);
  const re = new RegExp(words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'gi');
  nodes.forEach(t => { if (!re.test(t.data)) return; re.lastIndex = 0;
    const span = document.createElement('span'); span.innerHTML = esc(t.data).replace(re, m => `<mark>${m}</mark>`); t.replaceWith(...span.childNodes); });
}
function initFiles(){
  const q = document.getElementById('filefind');
  if (!q) return;
  const apply = () => {
    UI.fileQ = q.value;
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    let n = 0, all = 0;
    document.querySelectorAll('.fsecs li[data-find]').forEach(li => { all++; li.hidden = !words.every(w => li.dataset.find.includes(w)); if (!li.hidden) n++; });
    document.querySelectorAll('.fsecs details.fmore, .fsecs .fgroup, .fsecs .fpart, .fsecs .fgrp, .fsecs .fsec').forEach(g => {
      const any = !!g.querySelector('li[data-find]:not([hidden])');
      g.hidden = words.length > 0 && !any;
      if (g.matches('details') && words.length && any) g.open = true;
    });
    document.getElementById('filecount').textContent = words.length ? `${n} of ${plural(all, 'file')}` : plural(all, 'file');
    // What matched, marked in each shown file's name and what it does.
    document.querySelectorAll('.fsecs li[data-find] .fn, .fsecs li[data-find] .fr').forEach(el => {
      if (!FILE_TEXT.has(el)) FILE_TEXT.set(el, el.innerHTML);
      el.innerHTML = FILE_TEXT.get(el);
      if (words.length && !el.closest('li').hidden) markWords(el, words);
    });
    document.getElementById('filenone').hidden = !words.length || n > 0;
    // Open: the area chosen, or while filtering, every area with a match.
    document.querySelectorAll('.fsecs .fsec').forEach(sec => { const open = words.length ? !sec.hidden : sec.dataset.area === UI.fileArea;
      sec.querySelector('.fbody').hidden = !open; sec.classList.toggle('open', open); sec.querySelector('[data-farea]').setAttribute('aria-expanded', open); });
    document.querySelectorAll('.fsecs .fpart[data-fp]').forEach(pt => { const open = words.length ? !pt.hidden : pt.dataset.fp === UI.filePart;
      pt.querySelector('.fpart-b').hidden = !open; pt.classList.toggle('open', open); pt.querySelector('[data-fpart]').setAttribute('aria-expanded', open); });
  };
  q.addEventListener('input', apply);
  // A part's address opens its area at it.
  const part = location.hash.split('/')[3];
  if (part && D.comps[part]) { UI.fileArea = lineage(part)[0]; UI.filePart = part; }
  apply();
  // render() scrolls a newly opened page to the top after this runs.
  if (part) setTimeout(() => { const el = document.getElementById('files-' + part); if (!el) return;
    el.scrollIntoView({block: 'start'}); const head = el.closest('.fsec')?.querySelector('.panel-h'); if (head && el !== head.parentElement) window.scrollBy(0, -head.offsetHeight - 8); });
}
