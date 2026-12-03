/* Where the boxes of one map level go and how each connection runs (web-app.md, How it works).

   dagre (vendor/dagre.min.js, MIT) picks the columns, the order within each column and the heights, and reserves a
   slot for every connection's label. Our router then draws each connection with right angles: out of a port on the
   box's side (the ports on a side ordered by where their lines go next, and level with that when the box allows, so
   most lines run straight), along its own track in each gap between columns, and through its reserved slot in every
   column it passes. Lines therefore never cross a box, never run along each other and never pass under a label.
   A few deterministic restarts (other input orders, columns or rows) are scored and the best kept.

   Pure: no DOM. The page loads it after dagre (window.MapLayout); the tests load it under node:
   require('./maplayout.js')(dagre). layout({nodes:[{id,w,h}], edges:[{id,from,to,lw,lh}]}, {view:[w,h]}) gives
   {boxes:{id:{x,y,w,h}}, edges:[{id,from,to,points:[[x,y],…],label:{x,y,w,h}|null}], bounds:{x,y,w,h}, dir}.
   Edges must not start and end at the same box. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory;
  else root.MapLayout = factory(root.dagre);
})(typeof self !== 'undefined' ? self : this, function (dagre) {
  'use strict';
  const NODE_SEP = 36;     // between boxes in one column
  const EDGE_SEP = 18;     // between lines passing through a column, and between a line and a label
  const TRACK = 18;        // between the vertical runs in a gap between columns
  const MIN_GAP = 36;      // the narrowest gap between columns: room for an arrowhead
  const PORT_MARGIN = 14;  // ports keep clear of a box's rounded corners
  const PORT_GAP = 12;     // between two ports on one side
  const TRACK_PAD = 24;    // two vertical runs share a track only this far apart

  function random(seed) {
    return () => {
      seed = (seed + 0x6D2B79F5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function reorder(xs, seed) {
    if (seed === 0) return xs.slice();
    if (seed === -1) return xs.slice().reverse();
    const next = random(seed), out = xs.slice();
    for (let i = out.length - 1; i > 0; i--) { const j = Math.floor(next() * (i + 1)); [out[i], out[j]] = [out[j], out[i]]; }
    return out;
  }

  // Ports on one side (`want`: where each line goes next, in order): level with it where order and spacing allow, so
  // the line runs straight. The others share out the room left between those evenly, rather than crowd a corner.
  function spread(want, lo, hi) {
    const n = want.length, gap = n > 1 ? Math.min(PORT_GAP, (hi - lo) / (n - 1)) : 0;
    const y = want.map(v => Math.min(hi, Math.max(lo, v)));
    for (let i = 1; i < n; i++) y[i] = Math.max(y[i], y[i - 1] + gap);
    if (y[n - 1] > hi) {
      y[n - 1] = hi;
      for (let i = n - 2; i >= 0; i--) y[i] = Math.min(y[i], y[i + 1] - gap);
    }
    const level = y.map((v, i) => v === want[i]);
    for (let i = 0; i < n;) {
      if (level[i]) { i++; continue; }
      let j = i;
      while (j < n && !level[j]) j++;
      const a = i ? y[i - 1] : lo, b = j < n ? y[j] : hi, m = j - i, step = (b - a) / (m + 1);
      if (step >= gap) for (let k = 0; k < m; k++) y[i + k] = a + step * (k + 1);
      i = j;
    }
    return y;
  }

  // The vertical runs in one gap between columns, in left-to-right order: each takes the first track right of every
  // earlier run it would come near, so runs far apart share a track and the gap stays narrow.
  function assignTracks(order) {
    const track = new Map();
    order.forEach((s, k) => {
      let m = -1;
      for (let j = 0; j < k; j++) {
        const o = order[j];
        if (Math.min(s.yl, s.yr) - TRACK_PAD < Math.max(o.yl, o.yr) && Math.min(o.yl, o.yr) - TRACK_PAD < Math.max(s.yl, s.yr)) m = Math.max(m, track.get(o));
      }
      track.set(s, m + 1);
    });
    return track;
  }
  // How many lines cross in the gap, and how many run along each other (counted far heavier), for one order. In local
  // units: track t at x = t + 1, the gap from 0 to tracks + 1.
  function gapCost(order, flat) {
    const track = assignTracks(order), R = Math.max(0, ...track.values()) + 2;
    const hs = [], vs = [];
    order.forEach(s => { const x = track.get(s) + 1;
      hs.push({e: s.i, y: s.yl, a: 0, b: x}, {e: s.i, y: s.yr, a: x, b: R});
      vs.push({e: s.i, x, a: Math.min(s.yl, s.yr), b: Math.max(s.yl, s.yr)}); });
    flat.forEach(s => hs.push({e: s.i, y: s.yl, a: 0, b: R}));
    let cost = 0;
    for (const h of hs) for (const v of vs) if (h.e !== v.e && h.y > v.a + 0.5 && h.y < v.b - 0.5 && v.x > h.a && v.x < h.b) cost += 1;
    for (let i = 0; i < hs.length; i++) for (let j = i + 1; j < hs.length; j++) {
      const p = hs[i], q = hs[j];
      if (p.e !== q.e && Math.abs(p.y - q.y) < 6 && Math.min(p.b, q.b) > Math.max(p.a, q.a)) cost += 50;
    }
    return cost;
  }
  function routeGap(segs) {
    const vert = segs.filter(s => s.yl !== s.yr), flat = segs.filter(s => s.yl === s.yr);
    // Lines going down: the one starting lowest takes the leftmost track; lines going up the other way round. Then a
    // run moves to another place in the order while that removes crossings or lines running along each other.
    let order = vert.slice().sort((a, b) => {
      const da = a.yr > a.yl, db = b.yr > b.yl;
      if (da !== db) return da ? -1 : 1;
      return da ? b.yl - a.yl || a.yr - b.yr : a.yl - b.yl || b.yr - a.yr;
    });
    let cost = gapCost(order, flat);
    for (let pass = 0, better = true; better && cost > 0 && pass < order.length + 2; pass++) {
      better = false;
      for (let k = 0; k < order.length; k++) for (let to = 0; to < order.length; to++) {
        if (to === k) continue;
        const tried = order.slice(), [s] = tried.splice(k, 1);
        tried.splice(to, 0, s);
        const c = gapCost(tried, flat);
        if (c < cost) { order = tried; cost = c; better = true; }
      }
    }
    const track = assignTracks(order);
    return {track, tracks: order.length ? Math.max(...track.values()) + 1 : 0};
  }

  // dagre stops sweeping after four rounds without a better order. On top of its result: dot's median sweeps with
  // neighbour swaps ("transpose"), 24 rounds, keeping the order with the fewest crossings between neighbouring columns.
  function fewerCrossings(graph, dagreOrder) {
    dagreOrder(graph);
    const layers = [];
    graph.nodes().forEach(v => { const n = graph.node(v); (layers[n.rank] = layers[n.rank] || []).push(v); });
    for (let r = 0; r < layers.length; r++) layers[r] = (layers[r] || []).sort((a, b) => graph.node(a).order - graph.node(b).order);
    const pos = new Map();
    const index = () => layers.forEach(l => l.forEach((v, i) => pos.set(v, i)));
    const outs = new Map(graph.nodes().map(v => [v, []])), ins = new Map(graph.nodes().map(v => [v, []]));
    graph.edges().forEach(e => { outs.get(e.v).push(e.w); ins.get(e.w).push(e.v); });
    const down = v => outs.get(v), up = v => ins.get(v);
    const pairCrossings = (r) => {  // between layer r and r + 1
      const es = [];
      layers[r].forEach(v => down(v).forEach(w => es.push([pos.get(v), pos.get(w)])));
      let c = 0;
      for (let i = 0; i < es.length; i++) for (let j = i + 1; j < es.length; j++) if ((es[i][0] - es[j][0]) * (es[i][1] - es[j][1]) < 0) c++;
      return c;
    };
    const total = () => { let c = 0; for (let r = 0; r + 1 < layers.length; r++) c += pairCrossings(r); return c; };
    const median = xs => { if (!xs.length) return -1; const s = xs.slice().sort((a, b) => a - b), m = s.length >> 1;
      return s.length % 2 ? s[m] : s.length === 2 ? (s[0] + s[1]) / 2 : (s[m - 1] + s[m]) / 2; };
    const local = (r, v, w) => {  // crossings among the edges of v and w alone, v left of w
      let c = 0;
      for (const [ns, nr] of [[up, r - 1], [down, r + 1]]) {
        if (nr < 0 || nr >= layers.length) continue;
        const a = ns(v).map(x => pos.get(x)), b = ns(w).map(x => pos.get(x));
        a.forEach(x => b.forEach(y => { if (x > y) c++; }));
      }
      return c;
    };
    index();
    let best = layers.map(l => l.slice()), bestC = total();
    for (let it = 0; it < 24 && bestC > 0; it++) {
      const goingDown = it % 2 === 0;
      for (let k = 1; k < layers.length; k++) {
        const r = goingDown ? k : layers.length - 1 - k, from = goingDown ? up : down;
        const key = new Map(layers[r].map((v, i) => { const m = median(from(v).map(x => pos.get(x))); return [v, m < 0 ? i : m]; }));
        layers[r].sort((a, b) => key.get(a) - key.get(b) || pos.get(a) - pos.get(b));
        layers[r].forEach((v, i) => pos.set(v, i));
      }
      for (let improved = true, rounds = 0; improved && rounds < 8; rounds++) {
        improved = false;
        layers.forEach((l, r) => {
          for (let i = 0; i + 1 < l.length; i++) {
            if (local(r, l[i + 1], l[i]) < local(r, l[i], l[i + 1])) {
              [l[i], l[i + 1]] = [l[i + 1], l[i]]; pos.set(l[i], i); pos.set(l[i + 1], i + 1); improved = true;
            }
          }
        });
      }
      const c = total();
      if (c < bestC) { bestC = c; best = layers.map(l => l.slice()); }
    }
    best.forEach(l => l.forEach((v, i) => { graph.node(v).order = i; }));
  }

  // dagre balances its positions, which rarely leaves a line's slot in a column level with both boxes it joins. The
  // boxes stay where dagre put them; each line's slots move, in order and as far as the spacing allows, to a height
  // where the line can run straight: level with the slot next to it, or within reach of a port on the box next to it.
  function straighten(N, E) {
    const ranks = [];
    const add = (r, item) => (ranks[r] = ranks[r] || []).push(item);
    Object.values(N).forEach(n => add(n.rank, {box: true, y: n.y, half: n.h / 2}));
    E.forEach((x, i) => Object.keys(x.dum).forEach(r => add(+r, {i, r: +r, y: x.dum[r], half: x.labelRank === +r ? x.lh / 2 : 0})));
    const reach = (x, r) => {  // where the line's neighbour in column r lets it run straight: [lo, hi]
      if (r in x.dum) return [x.dum[r], x.dum[r]];
      const n = N[r === x.r0 ? x.lo : x.hi];
      return [n.y - n.h / 2 + PORT_MARGIN, n.y + n.h / 2 - PORT_MARGIN];
    };
    const gap = (a, b) => a.half + b.half + (a.box && b.box ? NODE_SEP : a.box || b.box ? (NODE_SEP + EDGE_SEP) / 2 : EDGE_SEP);
    for (let sweep = 0; sweep < 4; sweep++) {
      const order = ranks.map((_, r) => r).filter(r => ranks[r]);
      if (sweep % 2) order.reverse();
      for (const r of order) {
        const items = ranks[r].sort((a, b) => a.y - b.y);
        for (let s = 0; s < items.length;) {
          if (items[s].box) { s++; continue; }
          let t = s;
          while (t < items.length && !items[t].box) t++;
          const run = items.slice(s, t), above = items[s - 1], below = items[t];
          run.forEach(d => {
            const x = E[d.i], a = reach(x, r - 1), b = reach(x, r + 1);
            const lo = Math.max(a[0], b[0]), hi = Math.min(a[1], b[1]);
            if (lo <= hi) d.want = Math.min(hi, Math.max(lo, d.y));
            else d.want = [a, b].map(([l, h]) => Math.min(h, Math.max(l, d.y))).sort((p, q) => Math.abs(p - d.y) - Math.abs(q - d.y))[0];
          });
          const y = run.map(d => d.want);
          for (let k = 0; k < run.length; k++) {
            const prev = k ? run[k - 1] : above;
            if (prev) y[k] = Math.max(y[k], (k ? y[k - 1] : prev.y) + gap(prev, run[k]));
          }
          for (let k = run.length - 1; k >= 0; k--) {
            const next = k + 1 < run.length ? run[k + 1] : below;
            if (next) y[k] = Math.min(y[k], (k + 1 < run.length ? y[k + 1] : next.y) - gap(run[k], next));
          }
          run.forEach((d, k) => { d.y = y[k]; E[d.i].dum[r] = y[k]; });
          s = t;
        }
      }
    }
  }

  function attempt(nodes, edges, tb, seed) {
    const T = tb ? (a, b) => [b, a] : (a, b) => [a, b];
    const g = new dagre.graphlib.Graph({multigraph: true});
    g.setGraph({rankdir: 'LR', nodesep: NODE_SEP, edgesep: EDGE_SEP, ranksep: MIN_GAP});
    reorder(nodes, seed).forEach(n => { const [w, h] = T(n.w, n.h); g.setNode(n.id, {width: w, height: h}); });
    reorder(edges, seed).forEach(e => { const [w, h] = T(e.lw || 0, e.lh || 0); g.setEdge(e.from, e.to, {width: w, height: h, labelpos: 'c'}, e.id); });
    dagre.layout(g, {customOrder: fewerCrossings});

    const N = {};
    nodes.forEach(n => { const d = g.node(n.id), [w, h] = T(n.w, n.h); N[n.id] = {rank: d.rank, y: d.y, w, h}; });
    const E = edges.map(e => {
      const d = g.edge({v: e.from, w: e.to, name: e.id}), fwd = N[e.from].rank < N[e.to].rank;
      const lo = fwd ? e.from : e.to, hi = fwd ? e.to : e.from, r0 = N[lo].rank, r1 = N[hi].rank;
      const pts = d.points.slice(1, -1);
      if (!fwd) pts.reverse();
      if (pts.length !== r1 - r0 - 1) throw new Error(`dagre gave ${pts.length} bends for a connection across ${r1 - r0} columns`);
      const dum = {};
      pts.forEach((p, k) => { dum[r0 + 1 + k] = p.y; });
      const [lw, lh] = T(e.lw || 0, e.lh || 0);
      const k = e.lw ? pts.findIndex(p => p.x === d.x && p.y === d.y) : -1;
      return {e, lo, hi, r0, r1, fwd, dum, lw, lh, labelRank: k < 0 ? null : r0 + 1 + k};
    });
    straighten(N, E);
    const last = Math.max(0, ...Object.values(N).map(n => n.rank));
    const width = new Array(last + 1).fill(0);
    Object.values(N).forEach(n => { width[n.rank] = Math.max(width[n.rank], n.w); });
    E.forEach(x => { if (x.labelRank !== null) width[x.labelRank] = Math.max(width[x.labelRank], x.lw); });

    const port = new Map(), sides = {};
    E.forEach((x, i) => {
      (sides[x.lo] = sides[x.lo] || {out: [], in: []}).out.push(i);
      (sides[x.hi] = sides[x.hi] || {out: [], in: []}).in.push(i);
    });
    Object.entries(sides).forEach(([id, both]) => {
      const n = N[id];
      Object.entries(both).forEach(([side, list]) => {
        if (!list.length) return;
        const next = i => { const x = E[i], r = side === 'out' ? x.r0 + 1 : x.r1 - 1; return r in x.dum ? x.dum[r] : N[side === 'out' ? x.hi : x.lo].y; };
        const far = i => N[side === 'out' ? E[i].hi : E[i].lo].y;
        list.sort((a, b) => next(a) - next(b) || far(a) - far(b) || a - b);
        const ys = spread(list.map(next), n.y - n.h / 2 + PORT_MARGIN, n.y + n.h / 2 - PORT_MARGIN);
        list.forEach((i, k) => port.set(i + side, ys[k]));
      });
    });

    const gaps = [];
    for (let r = 0; r < last; r++) {
      const segs = [];
      E.forEach((x, i) => {
        if (x.r0 > r || x.r1 <= r) return;
        segs.push({i, yl: r === x.r0 ? port.get(i + 'out') : x.dum[r], yr: r + 1 === x.r1 ? port.get(i + 'in') : x.dum[r + 1]});
      });
      const routed = routeGap(segs);
      gaps.push({...routed, w: Math.max(MIN_GAP, (routed.tracks + 1) * TRACK), by: new Map(segs.map(s => [s.i, s]))});
    }
    const rx = [];
    for (let r = 0; r <= last; r++) rx[r] = r ? rx[r - 1] + width[r - 1] / 2 + gaps[r - 1].w + width[r] / 2 : width[0] / 2;

    const flip = tb ? p => [p[1], p[0]] : p => p;
    const rect = (x, y, w, h) => tb ? {x: y, y: x, w: h, h: w} : {x, y, w, h};
    const boxes = {};
    Object.entries(N).forEach(([id, n]) => { boxes[id] = rect(rx[n.rank] - n.w / 2, n.y - n.h / 2, n.w, n.h); });
    const out = E.map((x, i) => {
      let pts = [[rx[x.r0] + N[x.lo].w / 2, port.get(i + 'out')]];
      for (let r = x.r0; r < x.r1; r++) {
        const gap = gaps[r], s = gap.by.get(i);
        if (!gap.track.has(s)) continue;
        const tx = rx[r] + width[r] / 2 + gap.w * (gap.track.get(s) + 1) / (gap.tracks + 1);
        pts.push([tx, s.yl], [tx, s.yr]);
      }
      pts.push([rx[x.r1] - N[x.hi].w / 2, port.get(i + 'in')]);
      pts = simplify(pts);
      if (!x.fwd) pts.reverse();
      const label = x.labelRank === null ? null : rect(rx[x.labelRank] - x.lw / 2, x.dum[x.labelRank] - x.lh / 2, x.lw, x.lh);
      return {id: x.e.id, from: x.e.from, to: x.e.to, points: pts.map(flip), label};
    });
    return normalise({boxes, edges: out, dir: tb ? 'TB' : 'LR'});
  }

  function simplify(pts) {
    const out = [];
    pts.forEach(p => {
      if (out.length && Math.abs(out.at(-1)[0] - p[0]) < 1e-6 && Math.abs(out.at(-1)[1] - p[1]) < 1e-6) return;
      if (out.length > 1) {
        const [a, b] = out.slice(-2);
        if ((Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(b[0] - p[0]) < 1e-6) || (Math.abs(a[1] - b[1]) < 1e-6 && Math.abs(b[1] - p[1]) < 1e-6)) out.pop();
      }
      out.push(p);
    });
    return out;
  }

  function normalise(r) {
    const xs = [], ys = [];
    Object.values(r.boxes).forEach(b => { xs.push(b.x, b.x + b.w); ys.push(b.y, b.y + b.h); });
    r.edges.forEach(e => { e.points.forEach(p => { xs.push(p[0]); ys.push(p[1]); }); if (e.label) { xs.push(e.label.x, e.label.x + e.label.w); ys.push(e.label.y, e.label.y + e.label.h); } });
    const x0 = Math.min(...xs), y0 = Math.min(...ys), round = v => Math.round(v * 100) / 100;
    Object.values(r.boxes).forEach(b => { b.x = round(b.x - x0); b.y = round(b.y - y0); });
    r.edges.forEach(e => { e.points = e.points.map(p => [round(p[0] - x0), round(p[1] - y0)]);
      if (e.label) { e.label.x = round(e.label.x - x0); e.label.y = round(e.label.y - y0); } });
    r.bounds = {x: 0, y: 0, w: round(Math.max(...xs) - x0), h: round(Math.max(...ys) - y0)};
    return r;
  }

  // For choosing between restarts only; the tests measure the result independently.
  function quality(r) {
    const segs = [];
    let bends = 0, worst = 0, length = 0;
    r.edges.forEach((e, k) => {
      bends += e.points.length - 2; worst = Math.max(worst, e.points.length - 2);
      e.points.slice(1).forEach((p, i) => { const q = e.points[i]; length += Math.abs(p[0] - q[0]) + Math.abs(p[1] - q[1]); segs.push([k, q, p]); });
    });
    let crossings = 0;
    for (let i = 0; i < segs.length; i++) for (let j = i + 1; j < segs.length; j++) {
      const [ea, a1, a2] = segs[i], [eb, b1, b2] = segs[j];
      if (ea === eb) continue;
      const av = a1[0] === a2[0], bv = b1[0] === b2[0];
      if (av === bv) continue;
      const [v1, v2, h1, h2] = av ? [a1, a2, b1, b2] : [b1, b2, a1, a2];
      const x = v1[0], y = h1[1];
      if (x > Math.min(h1[0], h2[0]) + 0.5 && x < Math.max(h1[0], h2[0]) - 0.5 && y > Math.min(v1[1], v2[1]) + 0.5 && y < Math.max(v1[1], v2[1]) - 0.5) crossings++;
    }
    return {crossings, bends, worst, length};
  }

  function layout(input, opts) {
    opts = opts || {};
    const nodes = input.nodes, edges = input.edges;
    if (!nodes.length) return {boxes: {}, edges: [], bounds: {x: 0, y: 0, w: 0, h: 0}, dir: 'LR'};
    const view = opts.view || [1000, 620], fit = r => Math.min(view[0] / Math.max(1, r.bounds.w), view[1] / Math.max(1, r.bounds.h));
    let best = null;
    // Left to right reads first; top to bottom is tried only when no left-to-right picture fits the canvas at 60 %.
    for (const dir of opts.dirs || ['LR', 'TB']) {
      if (dir === 'TB' && !opts.dirs && fit(best) >= 0.6) break;
      for (const seed of opts.seeds || [0, -1, 7, 13]) {
        const r = attempt(nodes, edges, dir === 'TB', seed), q = quality(r), zoom = fit(r);
        // Crossings matter most; then a picture that fits the canvas at a readable zoom, few bends and short lines.
        r.score = q.crossings * 1000 + Math.max(0, q.worst - 4) * 4000 + q.bends * 20 + q.length / 40
          + Math.max(0, 0.6 - zoom) * 40000 + (1 - Math.min(1, zoom)) * 1000 + (dir === 'TB' ? 600 : 0);
        if (!best || r.score < best.score) best = r;
      }
    }
    delete best.score;
    return best;
  }

  return {layout};
});
