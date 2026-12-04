// How it works: the Files tab.
// Loaded by app.html as a classic script, in order; top-level names are shared across the files.
'use strict';

// Every file that needs a line has one (a package file that only re-exports, or a file that isn't code, needs none).
const allDescribed = c => c.fileCount > 0 && c.described > 0 && c.described >= c.fileCount - (c.needNone || 0);
// A part with no parts inside opens to its files: its title and summary first (its page's main column names it), what
// it does and what people can do there, then its files grouped by folder, each with what it's responsible for. The
// details beside it hold its connections and the rest.
function partFiles(id){
  const c = D.comps[id], described = c.described;
  const tool = `<div class="maptool"><span class="scope"><a class="btn small upbtn" href="${partHref(id)}" aria-label="Up one level" title="Up one level">${icon('up')}<span class="bt">Up</span></a>${crumbs(id)}</span></div>`;
  return `<div class="mapgrid"><section class="panel mappanel" aria-labelledby="files-h">${tool}
    <div class="mfiles" id="mfiles"><div class="mhead"><h2 id="files-h">${rich(c.title)}</h2><p class="soft">${rich(c.summary)}</p>${staleNote(c)}</div>${partStory(c)}<h3 class="mfiles-h">Files</h3>${c.fileCount ? `<p class="small soft fsum">${[plural(c.fileCount, 'file'), allDescribed(c) ? 'all described by your agent' : described ? `${described} described by your agent` : '', c.files.length < c.fileCount ? `${c.files.length} listed here` : ''].filter(Boolean).join(' · ')}</p>${fileList(c, '', 3)}` : '<p class="soft">No files belong to this part yet.</p>'}${authoredSections(c, id, false)}</div></section>
    <article class="panel detail" id="compdetail" aria-labelledby="ct">${compDetail(id, parentOf(id), true)}</article></div>`;
}
// Files grouped by folder. A folder of more than 15 files shows the described ones and folds the rest away.
// `href`: where each row leads (its part on the map); `bare`: list names only (files on no part have no description).
// Which files still need a line is `lae map files`' rule (mapping.file_roles): a folder line that counts covers the
// files under it (`covered`), and its words go once on the folder's heading; files that need no line (`noLine`: a
// package file that only re-exports, anything that isn't code) say so quietly. Only the rest say "Not described yet".
// A file's row: it opens in place to the file's whole path, with Copy (its path) and Show map (its part, when it has one),
// each its icon, named in its tooltip.
const fileOpen = (f, body, href, open = false) => `<details class="whole fdet"${open ? ' open' : ''}><summary class="frow">${body}</summary><div class="fopen"><span class="mono fwhole">${f.split('/').map((part, i, parts) => `<span>${esc(part)}${i + 1 < parts.length ? '/' : ''}</span>`).join('<wbr>')}</span>${iconButton('copy', `Copy the path ${esc(f)}`, `data-copypath="${esc(f)}"`)}${href ? iconLink('map', `Show the part ${esc(f)} belongs to on the map`, href) : ''}</div></details>`;
document.addEventListener('click', e => { const b = e.target.closest?.('[data-copypath]'); if (b) copy(b.dataset.copypath, 'Path copied');
  const m = e.target.closest?.('[data-filemore]'); if (m) { UI.fileHits = (UI.fileHits || 20) + 20; document.getElementById('filefind')?.dispatchEvent(new Event('input')); } });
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
  const dirs = [...groups.keys()].sort();
  // A compact tree (owner review): the folders' common start is said once, and each folder by the rest of its path; a
  // folder with one file is one row, "templates/orders.html", under no heading of its own.
  const common = dirs.map(d => d ? d + '/' : '').reduce((a, b) => { let i = 0; while (i < a.length && a[i] === b[i]) i++; return a.slice(0, i); });
  const pre = common.slice(0, common.lastIndexOf('/') + 1), rel = d => (d ? d + '/' : '').slice(pre.length);
  // `lead`: the folder path a collapsed row puts before the file's name; such a row says what its folder's line says
  // when it has no line of its own.
  const row = (f, lead = '') => { const dir = f.slice(0, Math.max(0, f.lastIndexOf('/'))), r = role.get(f) || (lead && covered[f] ? folderRole(dir) : null);
    const body = `<span class="fn mono">${esc(lead + f.slice(f.lastIndexOf('/') + 1)).replace(/[_/-]/g, '$&<wbr>').replace(/\.(?=[^.]+$)/, '<wbr>.')}</span>${bare || (covered[f] && !lead) ? '' : r ? `<span class="fr">${rich(r)}</span>` : `<span class="fr muted">${noLine[f] ? NO_LINE[noLine[f]] || 'No description needed' : 'Not described yet'}</span>`}`;
    return `<li data-find="${esc((f + ' ' + (r || (covered[f] && folderRole(dir)) || '')).toLowerCase())}" title="${esc(f)}">${fileOpen(f, body, href)}</li>`; };
  // A folder's path, kept to its last 32 characters (from a "/"), the whole path on hover.
  const path = d => { const full = d + '/'; if (full.length <= 34) return `<span class="mono fpath">${esc(full)}</span>`;
    const tail = full.slice(-33), cut = tail.indexOf('/'); return `<span class="mono fpath" title="${esc(full)}">…${esc(cut >= 0 && cut < tail.length - 1 ? tail.slice(cut) : tail)}</span>`; };
  // `dir`: the folder a heading stands for (its words come from that folder's line); `shown`: how the heading says it.
  const H = `h${level + 1}`, heading = (dir, shown) => { const fr = headingRole(dir); return `<${H} class="fdir" data-dir="${esc(dir)}">${shown}${fr ? `<span class="fr">${rich(fr)}</span>` : ''}</${H}>`; };
  // Its own line first, then those its folder's line covers, those that need none, and last the ones waiting for a line.
  const rank = f => role.has(f) ? 0 : covered[f] ? 1 : noLine[f] ? 2 : 3, described = fs => [...fs].sort((a, b) => rank(a) - rank(b));
  const rows = fs => { const many = fs.length > 15, shown = many ? fs.filter(f => role.has(f)) : described(fs), rest = many ? fs.filter(f => !role.has(f)) : [];
    return `${shown.length ? `<ul class="flist">${shown.map(f => row(f)).join('')}</ul>` : ''}${rest.length ? `<details class="fmore"><summary>${plural(rest.length, shown.length ? 'more file' : 'file')}</summary><ul class="flist">${rest.map(f => row(f)).join('')}</ul></details>` : ''}`; };
  // The groups, each under its own heading, all headings at one level: the files right in the common start's folder
  // ("Top level"), every other folder, then the folders of one file, each a row saying the rest of its path ("Other
  // files"; with files right in the common start, those rows go with them). With more than one group the common start
  // is a quiet line above them ("in shop/"), never a heading, so no heading sits beside a folder inside it; with one
  // group, its heading is the whole path.
  const topDir = pre.slice(0, -1), alone = d => groups.get(d).length === 1 && rel(d), headed = dirs.filter(d => rel(d) && !alone(d));
  const own = groups.get(topDir) || [], loose = dirs.filter(alone).map(d => row(groups.get(d)[0], rel(d))).join('');
  const several = (own.length || loose ? 1 : 0) + headed.length > 1;
  const caption = several && pre ? `<p class="fpre small soft">in <span class="mono">${esc(pre)}</span>${(r => r ? ` · ${rich(r)}` : '')(headingRole(topDir))}</p>` : '';
  const top = own.length || loose ? `<div class="fgroup">${heading(topDir, !several ? (pre ? path(topDir) : '<span>Project folder</span>') : own.length ? '<span>Top level</span>' : '<span>Other files</span>')}${rows(own)}${loose ? `<ul class="flist">${loose}</ul>` : ''}</div>` : '';
  const subs = headed.map(dir => `<div class="fgroup">${heading(dir, path(rel(dir).slice(0, -1)))}${rows(groups.get(dir))}</div>`).join('');
  return (none ? '<p class="small muted fnone">Not described yet: your agent adds what each file is for when it next updates the map.</p>' : '') + caption
    + (own.length || !several ? top + subs : subs + top);
}
// Which files are responsible for what, by top-level part and then by part (UI-CLARITY-REQUIREMENTS.md §6.1: the
// project's own structure, not a folder tree). The areas start closed, each its name, one line and how many files; one
// opens at a time (initFiles), the filter opens those with a match, and `#/map/files/<part>` opens at that part.
function vFiles(){
  // The search is in the address (#/map/files/find/<words>), so Back and a link keep it.
  const found = location.hash.match(/^#\/map\/files\/(?:find|open)\/(.*)$/);
  if (found) UI.fileQ = decodeURIComponent(found[1]);
  const head = `<div class="page"><div class="head"><h1>How it works</h1></div>${mapTabs('files')}`;
  if (!Object.keys(D.comps).length) return head + `${emptyCard(`The files appear once there’s a map. Your agent draws it as the project takes shape.`)}</div>`;
  const comps = Object.values(D.comps), shown = comps.reduce((n, c) => n + c.files.length, 0), total = comps.reduce((n, c) => n + c.fileCount, 0);
  // How many files a part has and how many say what they're for ("all described": every one that needs a line).
  // How many files, and how many still need a line only when some do ("all described" everywhere was noise).
  const undescribed = c => Math.max(0, c.fileCount - (c.needNone || 0) - (c.described || 0));
  const count = c => `<span class="fcount small muted">${plural(c.fileCount, 'file')}${c.fileCount && !allDescribed(c) && undescribed(c) ? ` · ${undescribed(c)} not described` : ''}</span>`;
  // A part in an open area: a heading with its name, how many files and its summary, the button that opens its files;
  // one part opens at a time (an area's whole list ran to thousands of pixels). `self`: the own files of a part with
  // parts inside ("In Ordering online itself"). `depth`: how many levels under its area (`--ind`, so what each file does still
  // starts on one line down the page). An area's own files, when it has no parts inside, show as they are.
  const part = (id, depth, self) => { const c = D.comps[id];
    const files = `${c.files.length ? fileList(c, partHref(id), self && !depth && !children(id).length ? 2 : 3) : '<p class="small muted">No files yet.</p>'}${c.files.length < c.fileCount ? `<p class="small muted">and ${c.fileCount - c.files.length} more not listed</p>` : ''}`;
    if (self && !children(id).length) return `<div class="fpart">${files}</div>`;
    return `<div class="fpart"${self ? '' : ` id="files-${esc(id)}"`} data-fp="${esc(id)}${self ? ':self' : ''}" style="--ind:${depth * 16}px"><h3 class="fpart-h"><button class="fpart-t" type="button" data-fpart="${esc(id)}${self ? ':self' : ''}" aria-expanded="false" aria-controls="fpb-${esc(id)}"><span class="fpart-n">${self ? `In ${rich(c.title)} itself` : rich(c.title)}</span>${count(c)}${self ? '' : `<span class="small soft fpart-sum">${rich(c.summary)}</span>`}</button>${self ? '' : iconLink('map', `Show ${esc(bare(c.title))} on the map`, partHref(id))}</h3><div class="fpart-b" id="fpb-${esc(id)}" hidden>${files}</div></div>`; };
  // An area's parts, as many as its heading says: a part with parts inside is a heading with its count, and its parts
  // under it one indent (16 px, a rule line) further in; its own files first, as "In … itself". The same at every level.
  const level = (id, depth) => children(id).map(k => children(k).length
    ? `<div class="fgrp" id="files-${esc(k)}" style="--ind:${depth * 16}px"><h3 class="fgrp-h">${rich(D.comps[k].title)} <span class="fcount small muted">${plural(children(k).length, 'part')} · ${plural(allFiles(k), 'file')}</span></h3><div class="fgrp-b">${D.comps[k].files.length ? part(k, depth + 1, true) : ''}${level(k, depth + 1)}</div></div>`
    : part(k, depth, false)).join('');
  // An area's heading is the button that opens it: its name, how many files, and its summary in one line.
  const area = (id, title, line, count, body, link) => `<section class="panel fsec" id="files-${esc(id)}" data-area="${esc(id)}"><div class="panel-h"><h2><button class="fsec-t" type="button" data-farea="${esc(id)}" aria-expanded="false" aria-controls="fbody-${esc(id)}"><span class="fsec-n">${title}</span><span class="small muted fsec-c">${count}</span><span class="small soft fsec-sum">${line}</span></button></h2>${link}</div><div class="fbody" id="fbody-${esc(id)}" hidden>${body}</div></section>`;
  const section = id => { const c = D.comps[id], n = allFiles(id), k = children(id).length;
    // How many parts and files, said one way on every area and part: a sentence with its units ("5 parts · 44 files",
    // "13 files"; a bare badge beside "5 parts inside" read as two kinds of count).
    return area(id, rich(c.title), rich(c.summary), k ? `${plural(k, 'part')} · ${plural(n, 'file')}` : plural(n, 'file'),
      (c.files.length ? part(id, 0, true) : '') + level(id, 0) || '<p class="small soft">No files yet.</p>', iconLink('map', `Show ${esc(bare(c.title))} on the map`, partHref(id))); };
  const M = D.mapFiles || {unmapped: [], unmappedN: 0};
  const none = M.unmappedN ? area('none', 'Not in any part', 'These files belong to no part yet, so the map doesn’t show them. Your agent adds them to a part when it next updates the map.', plural(M.unmappedN, 'file'),
    `${fileList({files: M.unmapped, keyFiles: []}, '', 2, true)}${M.unmappedN > M.unmapped.length ? `<p class="small muted">and ${M.unmappedN - M.unmapped.length} more</p>` : ''}`, '') : '';
  return head + `<div class="fbar"><label class="sr" for="filefind">Find a file</label><input class="search" id="filefind" type="search" placeholder="Find a file, or what it does" autocomplete="off" value="${esc(UI.fileQ || '')}"><span class="small muted" id="filecount" aria-live="polite"></span></div>
    ${shown < total ? `<p class="small soft" style="margin:-6px 0 14px">Listing ${shown} of ${total} files; each part lists its described files first.</p>` : ''}
    <div class="fsecs">${children('root').filter(id => allFiles(id)).map(section).join('')}${none}</div><section class="panel fresults" id="fresults" aria-label="Files that match" hidden></section><p class="panel empty" id="filenone" hidden>No file matches.</p></div>`;
}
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
    const exact = q.value === UI.fileQ && location.hash.startsWith('#/map/files/open/');
    if (q.value !== UI.fileQ) UI.fileHits = 20;
    UI.fileQ = q.value;
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean), lis = [...document.querySelectorAll('.fsecs li[data-find]')];
    // Ranked (a usability review: alphabetical put test files first): the name, then what it does, then its folders;
    // what matched is marked in the row. Twenty at a time.
    const name = li => li.title.slice(li.title.lastIndexOf('/') + 1).toLowerCase(), said = li => (li.querySelector('.fr:not(.muted)')?.textContent || '').toLowerCase();
    const rank = li => words.every(w => name(li).includes(w)) ? 0 : words.every(w => name(li).includes(w) || said(li).includes(w)) ? 1 : 2;
    const hits = exact ? lis.filter(li => li.title === q.value) : words.length ? lis.filter(li => words.every(w => li.dataset.find.includes(w))).map((li, i) => [rank(li), i, li]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2]) : [];
    if (!words.length) UI.fileHits = 20;
    const cap = UI.fileHits || 20;
    document.getElementById('filecount').textContent = words.length ? `${hits.length} of ${plural(lis.length, 'file')}` : plural(lis.length, 'file');
    const box = document.getElementById('fresults'), where = li => { const sec = li.closest('.fsec'), fp = li.closest('.fpart')?.dataset.fp?.split(':')[0];
      if (sec.dataset.area === 'none') return 'Not in any part';
      const area = D.comps[sec.dataset.area].title, partT = fp && fp !== sec.dataset.area ? D.comps[fp].title : null;
      return partT ? `${rich(area)} › ${rich(partT)}` : rich(area); };
    const row = li => { const href = li.querySelector('.fopen a.btn')?.getAttribute('href'), what = li.querySelector('.fr:not(.muted)')?.innerHTML || '';
      const body = `<span class="t mono fhit">${esc(li.title).replace(/\//g, '/<wbr>')}</span><span class="small soft fwhere">${where(li)}${what ? ` · ${what}` : ''}</span>`;
      return `<li>${fileOpen(li.title, body, href, exact)}</li>`; };
    box.innerHTML = hits.length ? `<ul class="list fhits">${hits.slice(0, cap).map(row).join('')}</ul>${hits.length > cap ? `<div class="morerow">${action('Show more', { attrs: 'data-filemore="1"', aria: `Show ${Math.min(20, hits.length - cap)} more files` })}<span class="small muted">${cap} of ${hits.length}</span></div>` : ''}` : '';
    if (words.length) box.querySelectorAll('.fhit, .fwhere').forEach(el => markWords(el, words));
    box.hidden = !hits.length;
    const addr = words.length ? `#/map/files/find/${encodeURIComponent(q.value.trim())}` : '#/map/files';
    if (!exact && /^#\/map\/files(?:$|\/(?:find|open)\/)/.test(location.hash) && location.hash !== addr) { history.replaceState(null, '', addr); lastHash = location.hash; }
    document.querySelector('.fsecs').hidden = words.length > 0;
    document.getElementById('filenone').hidden = !words.length || hits.length > 0;
    // Open: the area and part chosen.
    document.querySelectorAll('.fsecs .fsec').forEach(sec => { const open = sec.dataset.area === UI.fileArea;
      sec.querySelector('.fbody').hidden = !open; sec.classList.toggle('open', open); sec.querySelector('[data-farea]').setAttribute('aria-expanded', open); });
    document.querySelectorAll('.fsecs .fpart[data-fp]').forEach(pt => { const open = pt.dataset.fp === UI.filePart;
      pt.querySelector('.fpart-b').hidden = !open; pt.classList.toggle('open', open); pt.querySelector('[data-fpart]').setAttribute('aria-expanded', open); });
  };
  q.addEventListener('input', apply);
  // A part's address opens its area at it.
  const part = /^#\/map\/files\/([^/]+)$/.exec(location.hash)?.[1];
  if (part && D.comps[part]) { UI.fileArea = lineage(part)[0]; UI.filePart = part; }
  apply();
  // render() scrolls a newly opened page to the top after this runs.
  if (part) setTimeout(() => { const el = document.getElementById('files-' + part); if (!el) return;
    el.scrollIntoView({block: 'start'}); const head = el.closest('.fsec')?.querySelector('.panel-h'); if (head && el !== head.parentElement) window.scrollBy(0, -head.offsetHeight - 8); });
}
