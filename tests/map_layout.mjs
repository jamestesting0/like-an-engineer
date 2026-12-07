// Measures the map layout (src/lae/web/static/maplayout.js) on fixed graphs and 300 seeded random ones, with its own
// geometry checks rather than the layout's: no two boxes closer than 12 px, no line through a box it doesn't connect,
// no two lines running along each other, no label touching a box, another label or another line, a label on its own
// line, few bends and crossings, and the same picture for the same input. Then the levels of a large map
// (tests/synthetic_map.py) as the page builds them (mapscope.js, then readable()): each must show its graph on the
// canvas a 1440 × 900 window gives, at 85 % or more, drawn as cleanly; in focus mode, all its boxes on one grid of
// columns, left-aligned, and each of its parts selected has its lines drawn (fan()) as cleanly, every line running at
// least 16 px from the boxes it passes (14 down the middle of a 28 px gap between columns), with no crossings, a part
// beside it in its line joined by one straight segment, and no two line ends nearer than 12 px on one edge of a box.
// Prints a JSON report; exits 1 on a failure.
// Usage: node tests/map_layout.mjs [large-map.json [level,level,…]]
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const STATIC = new URL('../src/lae/web/static/', import.meta.url);
vm.runInThisContext(readFileSync(new URL('vendor/dagre.min.js', STATIC), 'utf8'));
const require = createRequire(import.meta.url);
const { layout, readable, fan } = require(fileURLToPath(new URL('maplayout.js', STATIC)))(globalThis.dagre);
const { level } = require(fileURLToPath(new URL('mapscope.js', STATIC)));

// ----- fixtures -----
const label = text => ({ lw: Math.round(text.length * 6.4) + 16, lh: 20 });
const box = (id, w = 256, h = 96) => ({ id, w, h });
const edge = (from, to, text = 'uses') => ({ id: `${from}>${to}`, from, to, ...label(text) });

// The sample project's levels (tests/sample_project.py): the whole system, then each area with its neighbours.
const sample = {
  'sample · whole system': {
    nodes: [box('ordering', 256, 112), box('for-the-bakery', 256, 112), box('order-store', 256, 96)],
    edges: [edge('ordering', 'order-store', 'saves orders in'), edge('ordering', 'for-the-bakery', 'emails each order through'),
      edge('for-the-bakery', 'order-store', 'reads orders from')],
  },
  'sample · Ordering online': {
    nodes: [box('order-pages'), box('order-server'), box('card-payments', 256, 80), box('order-store', 256, 96), box('for-the-bakery', 256, 112)],
    edges: [edge('order-pages', 'order-server', 'sends orders to'), edge('order-server', 'card-payments', 'will charge cards through'),
      edge('order-server', 'order-store', 'saves orders in'), edge('order-server', 'for-the-bakery', 'emails each order through')],
  },
  'sample · For the bakery': {
    nodes: [box('email-sender', 256, 80), box('order-list'), box('ordering', 256, 112), box('order-store')],
    edges: [edge('ordering', 'email-sender', 'emails each order through'), edge('order-list', 'order-store', 'reads orders from')],
  },
};

// Twelve flat parts with 28 labelled connections, shaped like the flat first map of a real-use trial's project
// (here a lending library's).
const flat = ['desk', 'waitlist', 'returns', 'loans', 'catalogue', 'members', 'events', 'messaging', 'policies', 'database', 'startup', 'tests'];
const flatEdges = [
  ['desk', 'waitlist', 'queues requests through'], ['desk', 'returns', 'records returns through'], ['desk', 'loans', 'lends books through'],
  ['desk', 'catalogue', 'looks up titles in'], ['desk', 'members', 'shows profiles from'], ['desk', 'events', 'runs readings through'],
  ['desk', 'messaging', 'replies through'], ['loans', 'database', 'saves loans in'], ['loans', 'messaging', 'posts through'],
  ['loans', 'waitlist', 'takes holds from'], ['loans', 'returns', 'reports loans to'], ['returns', 'database', 'saves returns in'],
  ['returns', 'policies', 'charges fines with'], ['returns', 'waitlist', 'frees holds in'], ['waitlist', 'database', 'keeps the queue in'],
  ['waitlist', 'policies', 'reads limits from'], ['waitlist', 'messaging', 'sends notices through'], ['events', 'database', 'saves sign-ups in'],
  ['events', 'loans', 'lends kits through'], ['events', 'messaging', 'posts schedules through'], ['catalogue', 'database', 'stores titles in'],
  ['catalogue', 'messaging', 'sends covers through'], ['members', 'database', 'reads members from'], ['members', 'policies', 'groups with'],
  ['startup', 'database', 'connects'], ['startup', 'messaging', 'logs in to'], ['database', 'policies', 'checks terms with'], ['tests', 'policies', 'checks']];
const fixed = {
  ...sample,
  'flat first map · 12 parts, 28 connections': {
    nodes: flat.map((id, i) => box(id, 280, [104, 122, 104, 140, 122, 104, 104, 140, 122, 104, 140, 86][i])),
    edges: flatEdges.map(([a, b, t]) => edge(a, b, t)),
  },
  'cycles and both directions': {
    nodes: ['a', 'b', 'c', 'd', 'e'].map(id => box(id)),
    edges: [edge('a', 'b', 'asks'), edge('b', 'c', 'hands work to'), edge('c', 'a', 'reports back to'), edge('b', 'a', 'answers'),
      edge('d', 'b', 'watches'), edge('c', 'e', 'stores in'), edge('e', 'c', 'notifies')],
  },
  'long labels': {
    nodes: ['web', 'api', 'jobs', 'db', 'mail', 'pay'].map(id => box(id, 280, 110)),
    edges: [
      edge('web', 'api', 'sends every booking and cancellation request to'), edge('api', 'db', 'saves bookings, waitlists and payments in'),
      edge('api', 'jobs', 'queues reminder and receipt work for'), edge('jobs', 'mail', 'sends reminders and receipts through the provider'),
      edge('api', 'pay', 'charges cards and issues refunds through'), edge('jobs', 'db', 'reads tomorrow\'s classes from'),
      { id: 'two-lines', from: 'web', to: 'pay', lw: 150, lh: 36 }],
  },
};

function seeded(seed) {
  return () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
}
function randomGraph(seed) {
  const r = seeded(seed), n = 3 + Math.floor(r() * 7), ids = Array.from({ length: n }, (_, i) => 'n' + i);
  const nodes = ids.map(id => box(id, 232 + 24 * Math.floor(r() * 4), 76 + 6 * Math.floor(r() * 10)));
  const want = Math.min(16, n * (n - 1), 1 + Math.floor(r() * 16)), seen = new Set(), edges = [];
  while (edges.length < want) {
    const a = ids[Math.floor(r() * n)], b = ids[Math.floor(r() * n)];
    if (a === b || seen.has(a + '>' + b)) continue;
    seen.add(a + '>' + b);
    edges.push({ id: a + '>' + b, from: a, to: b, lw: 40 + Math.floor(r() * 130), lh: 20 });
  }
  return { nodes, edges };
}

// ----- geometry, independent of the layout's own -----
const grow = (b, d) => ({ x: b.x - d, y: b.y - d, w: b.w + 2 * d, h: b.h + 2 * d });
const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
function segmentHitsRect([x1, y1], [x2, y2], r) {
  // Axis-aligned segment against the open rectangle.
  const lx = Math.min(x1, x2), hx = Math.max(x1, x2), ly = Math.min(y1, y2), hy = Math.max(y1, y2);
  return hx > r.x && lx < r.x + r.w && hy > r.y && ly < r.y + r.h;
}
const segments = e => e.points.slice(1).map((p, i) => [e.points[i], p]);
const horizontal = ([a, b]) => Math.abs(a[1] - b[1]) < 1e-6;
const vertical = ([a, b]) => Math.abs(a[0] - b[0]) < 1e-6;
function bends(e) {
  let n = 0; const s = segments(e).filter(([a, b]) => a[0] !== b[0] || a[1] !== b[1]);
  for (let i = 1; i < s.length; i++) if (horizontal(s[i]) !== horizontal(s[i - 1])) n++;
  return n;
}
function onBorder([x, y], b) {
  const near = (v, t) => Math.abs(v - t) < 0.6;
  return ((near(x, b.x) || near(x, b.x + b.w)) && y >= b.y - 0.6 && y <= b.y + b.h + 0.6)
    || ((near(y, b.y) || near(y, b.y + b.h)) && x >= b.x - 0.6 && x <= b.x + b.w + 0.6);
}

function measure(input, out) {
  const problems = [], B = out.boxes;
  for (const n of input.nodes) {
    const b = B[n.id];
    if (!b || Math.abs(b.w - n.w) > 0.01 || Math.abs(b.h - n.h) > 0.01) problems.push(`box ${n.id} missing or resized`);
  }
  const ids = Object.keys(B);
  for (let i = 0; i < ids.length; i++) for (let j = i + 1; j < ids.length; j++)
    if (overlaps(grow(B[ids[i]], 12), B[ids[j]])) problems.push(`boxes ${ids[i]} and ${ids[j]} closer than 12 px`);
  const byId = Object.fromEntries(out.edges.map(e => [e.id, e]));
  let crossings = 0;
  const allSegs = [];
  for (const want of input.edges) {
    const e = byId[want.id];
    if (!e || e.from !== want.from || e.to !== want.to) { problems.push(`edge ${want.id} missing`); continue; }
    const segs = segments(e);
    if (segs.some(s => !horizontal(s) && !vertical(s))) problems.push(`edge ${e.id} has a slanted segment`);
    if (!onBorder(e.points[0], B[e.from])) problems.push(`edge ${e.id} doesn't start on its box`);
    if (!onBorder(e.points.at(-1), B[e.to])) problems.push(`edge ${e.id} doesn't end on its box`);
    for (const s of segs) {
      for (const id of ids) {
        const own = id === e.from || id === e.to;
        if (segmentHitsRect(s[0], s[1], own ? grow(B[id], -1) : grow(B[id], 6))) problems.push(`edge ${e.id} runs through box ${id}`);
      }
      allSegs.push([e.id, s]);
    }
    if (want.lw) {
      const l = e.label;
      if (!l || Math.abs(l.w - want.lw) > 0.01 || Math.abs(l.h - want.lh) > 0.01) problems.push(`edge ${e.id} label missing or resized`);
      else if (!segs.some(([a, b]) => segmentHitsRect(a, b, grow(l, 6)))) problems.push(`label of ${e.id} is away from its line`);
    }
  }
  for (let i = 0; i < allSegs.length; i++) for (let j = i + 1; j < allSegs.length; j++) {
    const [ea, a] = allSegs[i], [eb, b] = allSegs[j];
    if (ea === eb) continue;
    if (horizontal(a) && horizontal(b) && Math.abs(a[0][1] - b[0][1]) < 6) {
      const ov = Math.min(Math.max(a[0][0], a[1][0]), Math.max(b[0][0], b[1][0])) - Math.max(Math.min(a[0][0], a[1][0]), Math.min(b[0][0], b[1][0]));
      if (ov > 4) problems.push(`edges ${ea} and ${eb} run along each other`);
    } else if (vertical(a) && vertical(b) && Math.abs(a[0][0] - b[0][0]) < 6) {
      const ov = Math.min(Math.max(a[0][1], a[1][1]), Math.max(b[0][1], b[1][1])) - Math.max(Math.min(a[0][1], a[1][1]), Math.min(b[0][1], b[1][1]));
      if (ov > 4) problems.push(`edges ${ea} and ${eb} run along each other`);
    } else if (horizontal(a) !== horizontal(b)) {
      const [h, v] = horizontal(a) ? [a, b] : [b, a];
      const x = v[0][0], y = h[0][1];
      if (x > Math.min(h[0][0], h[1][0]) && x < Math.max(h[0][0], h[1][0]) && y > Math.min(v[0][1], v[1][1]) && y < Math.max(v[0][1], v[1][1])) crossings++;
    }
  }
  const labelled = out.edges.filter(e => e.label);
  for (const e of labelled) {
    for (const id of ids) if (overlaps(e.label, grow(B[id], 2))) problems.push(`label of ${e.id} touches box ${id}`);
    for (const o of labelled) if (o !== e && overlaps(e.label, o.label)) problems.push(`labels of ${e.id} and ${o.id} overlap`);
    for (const [eid, [a, b]] of allSegs) if (eid !== e.id && segmentHitsRect(a, b, e.label)) problems.push(`edge ${eid} runs under the label of ${e.id}`);
  }
  const bendList = out.edges.map(bends).sort((a, b) => a - b);
  const median = bendList.length ? bendList[Math.floor((bendList.length - 1) / 2)] : 0;
  return { problems: [...new Set(problems)], crossings, median, maxBends: bendList.at(-1) || 0, meanBends: bendList.reduce((a, b) => a + b, 0) / (bendList.length || 1) };
}

// ----- run -----
const report = { fixtures: {}, random: {}, failures: [] };
function check(name, input) {
  const t0 = performance.now(), out = layout(input), ms = performance.now() - t0;
  const m = measure(input, out);
  const again = JSON.stringify(layout(input)) === JSON.stringify(out);
  // The restarts must not do worse than one plain run: dagre's own order, left to right.
  const baseline = measure(input, layout(input, { dirs: ['LR'], seeds: [0] })).crossings;
  const fail = [...m.problems];
  if (!again) fail.push('a second run drew a different picture');
  if (m.median > 2) fail.push(`median bends ${m.median}`);
  if (m.maxBends > 4) fail.push(`an edge with ${m.maxBends} bends`);
  if (m.crossings > 0.15 * input.edges.length && m.crossings > baseline) fail.push(`${m.crossings} crossings (one plain run: ${baseline})`);
  if (fail.length) report.failures.push({ name, fail: fail.slice(0, 8) });
  return { ...m, problems: m.problems.length, baseline, edges: input.edges.length, ms: Math.round(ms), dir: out.dir, size: [Math.round(out.bounds.w), Math.round(out.bounds.h)],
    bendList: out.edges.map(bends) };
}
for (const [name, input] of Object.entries(fixed)) { const { bendList, ...row } = check(name, input); report.fixtures[name] = row; }
const rows = [];
for (let s = 1; s <= 300; s++) rows.push(check(`random #${s}`, randomGraph(s)));
const pooled = rows.flatMap(r => r.bendList).sort((a, b) => a - b), pooledMedian = pooled[Math.floor((pooled.length - 1) / 2)];
if (pooledMedian > 2) report.failures.push({ name: 'random graphs', fail: [`median bends over all edges ${pooledMedian}`] });
const mean = k => Math.round(rows.reduce((a, r) => a + r[k], 0) / rows.length * 100) / 100;
report.random = {
  graphs: rows.length, edges: pooled.length, meanEdges: mean('edges'), meanCrossings: mean('crossings'), meanBaselineCrossings: mean('baseline'),
  maxCrossings: Math.max(...rows.map(r => r.crossings)), crossingsPerEdge: Math.round(rows.reduce((a, r) => a + r.crossings, 0) / pooled.length * 1000) / 1000,
  meanBendsPerEdge: Math.round(pooled.reduce((a, b) => a + b, 0) / pooled.length * 100) / 100, medianBends: pooledMedian, maxBends: pooled.at(-1),
  graphsWithMedianOver2: rows.filter(r => r.median > 2).length, edgesWith4Bends: pooled.filter(b => b === 4).length,
  meanMs: mean('ms'), maxMs: Math.max(...rows.map(r => r.ms)),
};

// ----- a large map's levels, as the page builds them -----
// The canvas at 1440 × 900 is about 780 × 620 px; Fit keeps 16 px each side and the chips of outside parts take about
// 80 px at its top. Boxes are estimated as the page measures them: 256 px wide, 110 px tall in the graph and 64 in the
// rows below it (no summary there); labels 7 px a character, wrapping at 180 px.
const LARGE = process.argv[2];
if (LARGE) {
  const comps = JSON.parse(readFileSync(LARGE, 'utf8'));
  report.large = {};
  for (const scope of process.argv[3] ? process.argv[3].split(',') : ['root', 'classes', 'class-running', 'exams-and-rewards']) {
    const L = level(comps, scope), chips = L.outside.uses.length || L.outside.usedBy.length ? 80 : 0;
    const view = [780 - 32, 620 - chips - 32].map(v => Math.floor(v / 20) * 20);
    const box = (id, h) => ({ id, w: 256, h, small: { w: 256, h: 64 } });
    const line = e => { const w = Math.min(180, e.label.length * 7 + 16); return { id: e.id, from: e.from, to: e.to, lw: w, lh: e.label.length * 7 + 16 > 180 ? 37 : 20 }; };
    const within = ids => L.lines.filter(e => ids.includes(e.from) && ids.includes(e.to)).map(line);
    const spec = { core: { nodes: L.core.map(id => box(id, 110)), edges: within(L.core) },
      rows: [['shared', L.shared], ['support', L.support]].map(([key, ids]) => ({ key, title: key, nodes: ids.map(id => box(id, 64)), edges: within(ids) })) };
    const opts = { view, pad: 20 };
    const out = readable(spec, opts);
    const shrink = ns => out.compact ? ns.map(n => ({ ...n, ...n.small })) : ns, shown = shrink(spec.core.nodes);
    const drawn = out.focus ? { nodes: [...shown, ...shrink(spec.rows.flatMap(r => r.nodes))], edges: [] }
      : { nodes: [...spec.core.nodes, ...spec.rows.flatMap(r => r.nodes)], edges: [...spec.core.edges, ...spec.rows.flatMap(r => r.edges)] };
    const m = measure(drawn, out), fail = [...m.problems];
    if (out.zoom < 0.85) fail.push(`shown at ${Math.round(out.zoom * 100)} %`);
    if (m.maxBends > 4) fail.push(`an edge with ${m.maxBends} bends`);
    if (JSON.stringify(readable(spec, opts)) !== JSON.stringify(out)) fail.push('a second run drew a different picture');
    // Focus mode: every box on the graph's columns, each line of boxes starting at the left; and every part of the
    // graph, selected, has all its lines to the others drawn, clear of every box, none crossing another.
    const fans = { lines: 0, crossings: 0, maxBends: 0, nearest: Infinity, nearestDown: Infinity, across: 0, closestEnds: Infinity };
    if (out.focus) {
      const cols = new Set(out.grid.colX), xs = Object.values(out.boxes).map(b => b.x);
      if (!xs.every(x => cols.has(x)) || Math.min(...xs) !== out.grid.colX[0]) fail.push(`boxes off the grid's columns: ${[...new Set(xs)].join(', ')} vs ${out.grid.colX.join(', ')}`);
      for (const id of L.core) {
        const mine = spec.core.edges.filter(e => e.from === id || e.to === id).map(({ id: eid, from, to }) => ({ id: eid, from, to }));
        const lines = fan(out, id, mine), f = measure({ nodes: drawn.nodes, edges: mine }, { boxes: out.boxes, edges: lines });
        fail.push(...f.problems.map(p => `selecting ${id}: ${p}`));
        if (f.crossings) fail.push(`selecting ${id}: ${f.crossings} crossings`);
        // How near each line comes to a box: along a gap, to any box; down from or into a box, to the others.
        for (const l of lines) segments(l).forEach(([a, b], i, all) => {
          for (const [bid, r] of Object.entries(out.boxes)) {
            if ((i === 0 && bid === l.from) || (i === all.length - 1 && bid === l.to)) continue;
            const dx = Math.max(r.x - Math.max(a[0], b[0]), Math.min(a[0], b[0]) - (r.x + r.w), 0);
            const dy = Math.max(r.y - Math.max(a[1], b[1]), Math.min(a[1], b[1]) - (r.y + r.h), 0);
            const d = Math.hypot(dx, dy);
            if (horizontal([a, b])) fans.nearest = Math.min(fans.nearest, d); else fans.nearestDown = Math.min(fans.nearestDown, d);
          }
        });
        // A part beside it in its line: one straight segment across the gap between them.
        for (const l of lines) {
          const [ra, ca] = out.grid.cell[l.from], [rb, cb] = out.grid.cell[l.to];
          if (ra === rb && Math.abs(ca - cb) === 1) { fans.across++; if (!(l.points.length === 2 && horizontal(l.points))) fail.push(`selecting ${id}: ${l.id} isn't straight across to the part beside`); }
        }
        // The line ends on one edge of a box, at least 12 px apart.
        const ends = new Map();
        for (const l of lines) [[l.points[0], l.from], [l.points.at(-1), l.to]].forEach(([pt, bid]) => {
          const r = out.boxes[bid], near = (v, t) => Math.abs(v - t) < 0.6;
          const edge = near(pt[1], r.y) ? 'top' : near(pt[1], r.y + r.h) ? 'bottom' : near(pt[0], r.x) ? 'left' : 'right';
          const key = `${bid} ${edge}`;
          if (!ends.has(key)) ends.set(key, []);
          ends.get(key).push(edge === 'top' || edge === 'bottom' ? pt[0] : pt[1]);
        });
        ends.forEach((at, key) => {
          at.sort((a, b) => a - b);
          for (let i = 1; i < at.length; i++) {
            fans.closestEnds = Math.min(fans.closestEnds, at[i] - at[i - 1]);
            if (at[i] - at[i - 1] < 12) fail.push(`selecting ${id}: two line ends ${Math.round(at[i] - at[i - 1])} px apart on ${key}`);
          }
        });
        fans.lines += lines.length; fans.crossings = Math.max(fans.crossings, f.crossings); fans.maxBends = Math.max(fans.maxBends, f.maxBends);
      }
      if (fans.nearest < 16) fail.push(`a line runs ${fans.nearest} px from a box`);
      if (fans.nearestDown < 14) fail.push(`a line runs down ${fans.nearestDown} px from a box`);
    }
    if (fans.maxBends > 4) fail.push(`a selected part's line with ${fans.maxBends} bends`);
    if (fail.length) report.failures.push({ name: `large map · ${scope}`, fail: fail.slice(0, 8) });
    report.large[scope] = { parts: L.members.length, graph: L.core.length, shared: L.shared.length, support: L.support.length,
      compact: !!out.compact, lines: drawn.edges.length, connections: L.edges.filter(e => !e.out).reduce((n, e) => n + e.under.length, 0), focus: out.focus,
      zoom: Math.round(out.zoom * 100) / 100, crossings: m.crossings, maxBends: m.maxBends, problems: m.problems.length,
      ...(out.focus ? { focusLines: fans.lines, focusMaxCrossings: fans.crossings, focusMaxBends: fans.maxBends, focusNearest: fans.nearest, focusNearestDown: fans.nearestDown, focusAcross: fans.across, focusClosestEnds: fans.closestEnds } : {}) };
  }
}
// A map sorted into layers (map.md, Shape), as the page draws its whole system: one row per lane, top to bottom, each
// lane's boxes level with one another and right of the lane icons' gutter, only lines to the next lane down drawn, and
// those as cleanly as any level's; it shows on a 1440 × 900 window's canvas without focus mode's grid.
{
  const part = (layer, deps = [], role = 'internal') => ({title: layer, parent: null, layer, role, support: layer === 'support', deps});
  const comps = {
    pages: part('entry', [['features', 'sends orders to'], ['database', 'reads menus from']]),
    features: part('logic', [['rules', 'prices with'], ['database', 'saves orders in'], ['payments', 'charges through'], ['emails', 'emails through']]),
    rules: part('logic'), database: part('data', [['postgres', 'stores in']]), payments: part('data', [['stripe', 'charges cards in']]),
    emails: part('data', [['resend', 'sends through']]), postgres: part('service', [], 'service'), stripe: part('service', [], 'service'),
    resend: part('service', [], 'service'), startup: part('setup', [['pages', 'starts']]), tests: part('support', [['features', 'checks']], 'support'),
  };
  const G = level(comps, 'root'), fail = [];
  if (JSON.stringify((G.lanes || []).map(l => l.key)) !== JSON.stringify(['entry', 'logic', 'data', 'service'])) fail.push(`lanes ${JSON.stringify(G.lanes)}`);
  const lane = id => G.lanes.findIndex(l => l.ids.includes(id));
  if (G.lines.some(e => lane(e.to) - lane(e.from) !== 1)) fail.push('a line drawn that skips a lane or stays in one');
  if (!G.support.includes('startup') || !G.support.includes('tests')) fail.push('setup and support are not behind the scenes');
  const core = {nodes: G.core.map(id => ({...box(id, 180, 60), rank: G.rank(id)})), edges: G.lines.map(e => ({id: e.id, from: e.from, to: e.to, lw: 0, lh: 0}))};
  const rows = [{key: 'support', title: 'Behind the scenes', nodes: G.support.map(id => box(id, 160, 50)), edges: []}];
  const L = readable({core, rows}, {view: [740, 610], pad: 20, lanes: G.lanes, dirs: ['TB']});
  if (L.focus) fail.push('fell back to focus mode');
  else {
    const m = measure(core, {boxes: Object.fromEntries(G.core.map(id => [id, L.boxes[id]])), edges: L.edges});
    fail.push(...m.problems);
    G.lanes.forEach((l, i) => {
      if (new Set(l.ids.map(id => L.boxes[id].y)).size > 1) fail.push(`lane ${l.key}'s boxes aren't level`);
      const next = G.lanes[i + 1];
      if (next && Math.max(...l.ids.map(id => L.boxes[id].y + L.boxes[id].h)) >= Math.min(...next.ids.map(id => L.boxes[id].y))) fail.push(`lane ${l.key} runs into the next`);
    });
    if (Object.values(L.boxes).some(b => b.x < 44)) fail.push('a box sits in the lane icons\' gutter');  // 48 px: a 32 px icon and its margin
    if ((L.lanes || []).map(l => l.title).join('|') !== 'Ways in|What it does|Storage and connections|Outside services|Behind the scenes') fail.push(`lane titles ${JSON.stringify(L.lanes)}`);
  }
  report.lanes = {zoom: L.zoom, focus: L.focus};
  if (fail.length) report.failures.push({name: 'lanes', fail: fail.slice(0, 8)});
}
console.log(JSON.stringify(report, null, 1));
process.exit(report.failures.length ? 1 : 0);
