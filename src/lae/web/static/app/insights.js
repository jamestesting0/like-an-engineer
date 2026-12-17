// Real project links and benchmarks. Read-only; no signals are inferred from commit messages.
'use strict';

const seriesList = () => D.measurements?.series || [];
const metricHref = (s, p) => `#/history/performance/${s.id}${p ? '/' + p.key : ''}`;
function publicSource(file, label) {
  const gh = D.measurements?.github;
  const path = file.split('/');
  if (!gh || path.some(p => !p || p === '.' || p === '..')) return label;
  const href = `https://github.com/${gh.repo}/blob/${gh.revision}/${path.map(encodeURIComponent).join('/')}`;
  return `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer" title="Reference: ${gh.revision.slice(0,7)}" aria-label="${plainOf(label)}: ${esc(file)} at ${gh.revision.slice(0,7)} on GitHub">${label}</a>`;
}
// A short, directed path through actual connections, using the very same root graph as How it works.
// Not a second layout engine: the whole graph, neighbouring layers and the inspector live on the map.
function homeMap(){
  if (!Object.keys(D.comps).length) return '';
  const g = scopeGraph('root');
  if (!g.members.length) return '';
  const usable = g.edges.filter(e => !e.out && !e.planned && e.from !== e.to).sort((a,b) => b.weight - a.weight);
  const next = new Map();
  for (const e of usable) {
    if (!next.has(e.from)) next.set(e.from, []);
    if (next.get(e.from).length < 2) next.get(e.from).push(e.to);
  }
  let path = [];
  for (const e of usable) {
    const end = next.get(e.to)?.find(to => to !== e.from);
    if (end) { path = [e.from, e.to, end]; break; }
    if (!path.length) path = [e.from, e.to];
  }
  const link = id => `<a href="${partHref(id)}" data-open-map>${rich(D.comps[id].title)}</a>`;
  const pathHtml = path.length ? `<div class="system-path" role="group" aria-label="Connected parts">${path.map(link).join(icon('go') + '<span class="sr">uses</span>')}</div>` : '';
  const sites = [
    ['#/map/flows', plural(systemFlows().length, 'flow'), 'workflow'],
    ['#/map/files', plural(D.coverage.files, 'file'), 'folder']
  ].filter(([, label]) => !label.startsWith('0 '));
  return `<section class="panel home-map" aria-labelledby="h-map">
    ${cardHead('Dependencies', action('Open map',{href:'#/map/root',attrs:'data-open-map',ic:'map'}), 'h-map')}
    ${pathHtml}
    <div class="path-meta small">${sites.map(([href,title,ic]) => `<a href="${href}">${icon(ic)}${title}</a>`).join('')}
    <a href="#/guide/g-health">${icon('guide')}Risks</a></div>
  </section>`;
}
const perfNum = x => x.toLocaleString('en-GB', {maximumSignificantDigits:6});
const perfValue = p => `${perfNum(p.median)} ${esc(p.unit)}`;
const perfDate = at => new Date(at).toLocaleString('en-GB', {day:'numeric', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit', timeZone:'UTC'}) + ' UTC';
const perfSource = s => s.kind === 'production' ? 'Production' : 'Benchmark';
function perfChange(p, prev){
  if (p.reset.length) return 'New baseline';
  if (!prev) return 'Baseline';
  const diff = p.median - prev.median;
  if (!diff) return 'Same median';
  const pct = Math.abs(100 * diff / (prev.median || 1));
  const magnitude = prev.median ? (pct < .01 ? '&lt;0.01' : pct.toLocaleString('en-GB', {maximumFractionDigits:2})) + '%'
    : perfNum(Math.abs(diff)) + ' ' + esc(p.unit);
  return `${magnitude} ${diff < 0 ? 'lower' : 'higher'}`;
}
function homePerformance() {
  const s = seriesList()[0];
  if (!s && !D.measurements?.error) return '';
  const body = s ? `<a class="rowlink perf-summary" href="${metricHref(s)}"><span>
    <strong>${esc(s.name)}</strong><span class="small soft">${perfSource(s)} · ${s.points.at(-1).revision.slice(0,7)}</span></span>
    <span><strong>${perfValue(s.points.at(-1))}</strong><span class="small soft">${s.points.at(-1).reset.length === 1 && s.points.at(-1).reset[0] === 'output contract' ? 'Output changed' : perfChange(s.points.at(-1),s.points.at(-2))}</span></span></a>` : emptyLine(esc(D.measurements.error));
  return `<section class="panel" aria-labelledby="h-perf">${cardHead('Performance',iconLink('go','Performance history','#/history/performance'),'h-perf')}${body}</section>`;
}
// Equally spaced revisions, not elapsed time. The zero line and units are meaningful only within a metric.
// A reset never shares a line with an earlier measurement, even when its values happen to be close.
function perfChart(s, selected){
  const n = s.points.length, start = Math.max(0, Math.min(n - 10, selected - 5)), points = s.points.slice(start, start + 10);
  const sameUnit = points.every(p => p.unit === points[0].unit);
  if (!sameUnit) return `<p class="note-amber">Units changed. Compare the readings separately below.</p>`;
  const top = Math.max(...points.map(p => p.median)) || 1;
  const x = i => (i + .5) / points.length * 100;
  const axis = x => x > 0 && x < .01 ? x.toExponential(1) : x.toLocaleString('en-GB',{notation:'compact',maximumSignificantDigits:3});
  const y = p => 93 - 85 * p.median / top;
  const marks = points.map((p, i) => {
    const here = start + i === selected;
    const label = `${p.revision.slice(0,7)}, ${perfDate(p.at)}: ${perfValue(p)}${p.reset.length ? '. New baseline: ' + p.reset.join(', ') : ''}`;
    return `<a class="perf-point" data-reading-target="chart" href="${metricHref(s,p)}" ${here ? 'aria-current="true"' : ''} title="${label}" aria-label="${label}" style="--y:${y(p)}%">
      <span class="perf-dot"></span><span class="mono">${p.revision.slice(0,7)}</span></a>`;
  });
  const lines = points.map((p,i) => !i ? '' : p.reset.length
    ? `<line class="perf-break" x1="${(x(i-1)+x(i))/2}" x2="${(x(i-1)+x(i))/2}" y1="0" y2="100"/>`
    : `<line x1="${x(i-1)}" x2="${x(i)}" y1="${y(points[i-1])}" y2="${y(p)}"/>`);
  const count = n > points.length ? `<p class="small soft metric-sub">${start + 1}–${start + points.length} of ${n} revisions</p>` : '';
  return `${count}<div class="perf-window"><div class="perf-chart" style="--n:${points.length}" role="group" aria-label="Median ${esc(points[0].unit)} by revision">
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <path d="M0 8H100M0 50.5H100M0 93H100"/>${lines.join('')}</svg>
    <div class="perf-axis small" aria-hidden="true"><span>${axis(top)}</span><span>${axis(top/2)}</span><span>0</span></div>
    ${marks.join('')}</div></div>`;
}
// Join a named history revision only on an explicit full SHA. A change title or similar time is not evidence.
function namesRevision(l, revision){
  return l.origin && l.details?.split('\n').some(line => line.trim().toLowerCase() === 'commit ' + revision);
}
// Return to the exact selected observation, not the current/latest point. Regenerate the
// address from the snapshot; a deleted reading or an unrelated page is never a return link.
function readingCrumb(l) {
  if (!UI.readingOrigin || !l.origin) return '';
  const [, , , id, key] = UI.readingOrigin.split('/');
  const s = id ? seriesList().find(s => s.id === id) : seriesList()[0];
  const p = key ? s?.points.find(p => p.key === key) : s?.points.at(-1);
  return p && namesRevision(l,p.revision)
    ? `<a class="crumb" href="${metricHref(s,p)}">${icon('back')}${esc(s.name)} · ${p.revision.slice(0,7)}</a>` : '';
}
function entryReadings(l){
  if (!l.origin || !l.details) return '';
  const matches = seriesList().flatMap(s => s.points.filter(p => namesRevision(l,p.revision)).map(p =>
    `<a href="${metricHref(s,p)}">${esc(s.name)} · ${perfValue(p)}</a>`));
  return matches.length ? `<div class="actions small">${matches.join('')}</div>` : '';
}
function perfPoint(s, i) {
  const p = s.points[i], prev = s.points[i-1], repo = D.measurements?.github?.repo;
  const work = D.log.find(l => namesRevision(l, p.revision));
  const comparable = prev && !p.reset.length;
  const revision = p.revision.slice(0,7);
  const link = repo ? `<a class="perf-commit" href="https://github.com/${repo}/commit/${p.revision}" rel="noopener noreferrer" target="_blank" aria-label="Commit ${revision} on GitHub"><code>${revision}</code>${icon('leaves')}</a>` : `<code>${revision}</code>`;
  const match = p.reset.length ? `<span class="t-warn">New baseline: ${p.reset.join(', ')} changed</span>`
    : comparable ? `${p.median === prev.median ? 'Same median' : 'Median ' + perfChange(p,prev)} vs ${prev.revision.slice(0,7)} (${perfValue(prev)})` : 'Baseline';
  const rows = [['Revision',p.revision],['Code date',perfDate(p.at)],['Measured',perfDate(p.measured)],['Workload',p.workload],
    ['Machine',p.environment],['Method',p.method],['Direction',p.direction + ' is better'],[s.kind === 'benchmark' ? 'Output SHA-256' : 'Output contract',p.output],
    [`${p.samples.length} values (${p.unit})`,p.samples.join(', ')]];
  if (p.paired) {
    const {lower, higher} = p.paired;
    const ties = p.samples.length - lower - higher;
    rows.splice(-1, 0, ['Paired rounds', `${lower} lower, ${higher} higher, ${ties} equal vs ${prev.revision.slice(0,7)} (${p.pairing})`]);
  }
  return `<section class="perf-picked" id="selected-reading" aria-label="Selected reading" tabindex="-1">
    <div class="perf-reading-meta">${link}<time datetime="${esc(p.at)}">${perfDate(p.at)}</time></div>
    <div class="perf-stat"><strong>${perfValue(p)}</strong><div class="perf-comparison"><span>${match}</span>${p.paired ? `<span class="perf-rounds">${p.paired.lower}/${p.samples.length} rounds lower</span>` : ''}</div></div>
    <p class="perf-change-note">${work ? `<a href="#/activity/${esc(work.id)}">${esc(p.change)}${icon('chev')}</a>` : esc(p.change)}</p>
    ${disclosure('Measurement details', `<dl class="perf-receipt">${rows.map(([key,value]) => `<dt>${esc(key)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>`, 'more', JSON.stringify(['reading', s.id, p.key]))}
  </section>`;
}
// Preserve the chart's position on a normal tap; reveal the nearest readable combination
// of value and chosen mark when the dock or a short viewport would cut both apart.
function positionReading(jump, main){
  const value = main.querySelector('.perf-stat'), dot = main.querySelector('.perf-point[aria-current] .perf-dot');
  if (!value || !dot) return;
  const y = window.scrollY, dock = document.querySelector('.top'), box = dock.getBoundingClientRect();
  const floor = box.height && getComputedStyle(dock).visibility === 'visible' ? box.top : innerHeight;
  const min = Math.max(0, y + dot.getBoundingClientRect().bottom + 10 - floor);
  const max = Math.max(0, y + value.getBoundingClientRect().top - 10);
  window.scrollTo(0, Math.min(max, Math.max(min, jump.y)));
}
function vPerformance(id, key) {
  const series = seriesList(), s = id ? series.find(s => s.id === id) : series[0];
  const head = `<div class="page">${historyHead('performance')}`;
  if (!s) return head + emptyCard(esc(D.measurements?.error || (id ? 'This measurement is not available.' : 'No measurements yet.'))) + '</div>';
  const i = key ? s.points.findIndex(p => p.key === key) : s.points.length-1;
  if (i < 0) return head + emptyCard('This reading is not available.',action('See latest',{href:metricHref(s)})) + '</div>';
  const groups = series.length < 2 ? '' : `<label class="metric-picker">Measure <select id="metric-choice">${series.map(t => `<option value="${t.id}" ${s === t ? 'selected':''}>${esc(t.name)} · ${perfSource(t)}</option>`).join('')}</select></label>`;
  const rows = s.points.map((p,j) => `<li${j === i ? ' class="sel"' : ''}><a href="${metricHref(s,p)}" data-reading-target="list" class="rowlink perf-row" ${j === i ? 'aria-current="true"' : ''}>
    <span class="perf-code"><span class="mono">${p.revision.slice(0,7)}</span><time datetime="${esc(p.at)}">${perfDate(p.at).replace(', ',' · ')}</time></span><span class="perf-change">${esc(p.change)}</span>
    <span>${perfValue(p)}</span><span class="small soft">${perfChange(p,s.points[j-1])}</span></a></li>`).reverse().join('');
  return head + `${groups}<div class="stack"><section class="panel metric-panel" aria-labelledby="metric-h">
    ${cardHead(esc(s.name),chip(perfSource(s)), 'metric-h')}
    <p class="small soft metric-sub">${esc(s.points[i].workload)} · median ${esc(s.points[i].unit)} by revision</p>
    ${perfPoint(s,i)}${perfChart(s,i)}
    </section><section class="panel">${cardHead('Revision history',countBadge(s.points.length,'measurement'))}
    <ul class="list perf-list">${rows}</ul></section></div></div>`;
}
document.addEventListener('click', e => {
  const jump = e.target.closest?.('[data-reading-target]');
  if (!jump || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
  const href = jump.getAttribute('href'), from = jump.dataset.readingTarget;
  if (href === location.hash) {
    if (from === 'list') document.getElementById('selected-reading')?.focus();
    return;
  }
  UI.readingJump = {href, from, y:window.scrollY, keyboard:!e.detail};
});
document.addEventListener('change', e => {
  if (e.target.id === 'metric-choice') location.hash = `#/history/performance/${e.target.value}`;
});
