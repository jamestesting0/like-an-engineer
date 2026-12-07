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
  const MIN_GAP = 28;      // the narrowest gap between columns: room for an arrowhead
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
    // Nodes may come with their rank (lanes, where dagre's down-left alignment packs a row's boxes closest) (`rank`: even numbers, a line's label taking the odd one between), as a map's
    // lanes put them; dagre then only orders them within it. A line up the ranks is given to dagre the other way.
    const fixed = nodes.some(n => n.rank !== undefined), rankOf = new Map(nodes.map(n => [n.id, n.rank]));
    const up = e => fixed && rankOf.get(e.from) > rankOf.get(e.to);
    g.setGraph({rankdir: 'LR', nodesep: fixed ? LANE_SEP : NODE_SEP, edgesep: EDGE_SEP, ranksep: MIN_GAP, ...(fixed ? {ranker: 'none', align: 'DL'} : {})});
    reorder(nodes, seed).forEach(n => { const [w, h] = T(n.w, n.h); g.setNode(n.id, {width: w, height: h, ...(fixed ? {rank: n.rank} : {})}); });
    reorder(edges, seed).forEach(e => { const [w, h] = T(e.lw || 0, e.lh || 0); g.setEdge(up(e) ? e.to : e.from, up(e) ? e.from : e.to, {width: w, height: h, labelpos: 'c'}, e.id); });
    dagre.layout(g, {customOrder: fewerCrossings});

    const N = {};
    nodes.forEach(n => { const d = g.node(n.id), [w, h] = T(n.w, n.h); N[n.id] = {rank: d.rank, y: d.y, w, h}; });
    const E = edges.map(e => {
      const d = up(e) ? g.edge({v: e.to, w: e.from, name: e.id}) : g.edge({v: e.from, w: e.to, name: e.id}), fwd = N[e.from].rank < N[e.to].rank;
      const lo = fwd ? e.from : e.to, hi = fwd ? e.to : e.from, r0 = N[lo].rank, r1 = N[hi].rank;
      const pts = d.points.slice(1, -1);
      if (up(e)) pts.reverse();  // as dagre gives a line it was given its own way: from `from` to `to`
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
    // With ranks given (lanes), a rank's boxes line up by their tops; otherwise by their middles.
    const near = (r, n) => fixed ? rx[r] - width[r] / 2 : rx[r] - n.w / 2;
    Object.entries(N).forEach(([id, n]) => { boxes[id] = rect(near(n.rank, n), n.y - n.h / 2, n.w, n.h); });
    const out = E.map((x, i) => {
      let pts = [[near(x.r0, N[x.lo]) + N[x.lo].w, port.get(i + 'out')]];
      for (let r = x.r0; r < x.r1; r++) {
        const gap = gaps[r], s = gap.by.get(i);
        if (!gap.track.has(s)) continue;
        const tx = rx[r] + width[r] / 2 + gap.w * (gap.track.get(s) + 1) / (gap.tracks + 1);
        pts.push([tx, s.yl], [tx, s.yr]);
      }
      pts.push([near(x.r1, N[x.hi]), port.get(i + 'in')]);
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
    for (const dir of opts.dirs || ['LR', 'TB']) for (const seed of opts.seeds || [0, -1, 7, 13]) {
      const r = attempt(nodes, edges, dir === 'TB', seed), q = quality(r), zoom = fit(r);
      // Crossings matter most. Then text the canvas shows near full size: every 10 % of zoom lost to fitting it all
      // weighs half a crossing, and below 60 % a picture can't be read whole at all. Then few bends and short lines;
      // left to right reads first when the two are otherwise close.
      r.score = q.crossings * 1000 + Math.max(0, q.worst - 4) * 4000 + (1 - Math.min(1, zoom)) * 5000 + (zoom < 0.6 ? 20000 : 0)
        + q.bends * 20 + q.length / 40 + (dir === 'TB' ? 400 : 0);
      if (!best || r.score < best.score) best = r;
    }
    delete best.score;
    return best;
  }

  // One level as the page draws it: the graph on top, then each row of parts set apart from it (mapscope.js: the
  // parts most of the others use, then support), each under its title; two short rows share a line. A row's parts
  // that connect are laid out left to right together; the pieces sit side by side, wrapping at `opts.wrap` (by default
  // the width the canvas shows at 85 %). spec: {core: {nodes, edges}, rows: [{key, title, nodes, edges}]}, a row
  // optionally with its own gaps, `across` between pieces and `downs` under each of its lines (the last: room under
  // the row); the result is layout()'s, plus `titles`. `opts.coreView`: the room the graph is laid out for, by default
  // what the rows leave of the view. `opts.grid` (focus mode): every line starts at the left, rows on one line are set
  // `across` apart like the parts in them, and `opts.grid.rowGap` apart from the lines above them.
  const ROW_GAP = 36, PIECE_GAP = 20, LINE_GAP = 18, TITLE = 26;  // TITLE: room for a row's title
  const LANE_LINE_GAP = 32;  // between a wrapped lane's rows: lines run there to the row below (app/map.js laneSteps)
  function compose(spec, opts) {
    opts = opts || {};
    const view = opts.view || [1000, 620], wrap = opts.wrap || Math.max(480, opts.lanes ? view[0] / LANES_READABLE - LANE_GUTTER : view[0] / 0.85);
    const rows = spec.rows.filter(r => r.nodes.length).map(r => {
      const ids = new Set(r.nodes.map(n => n.id)), group = new Map(r.nodes.map(n => [n.id, n.id]));
      const find = x => group.get(x) === x ? x : find(group.get(x));
      r.edges.forEach(e => { if (ids.has(e.from) && ids.has(e.to)) group.set(find(e.from), find(e.to)); });
      const pieces = [...new Set(r.nodes.map(n => find(n.id)))].map(g => {
        const nodes = r.nodes.filter(n => find(n.id) === g), edges = r.edges.filter(e => find(e.from) === g && find(e.to) === g);
        return nodes.length === 1 ? {boxes: {[nodes[0].id]: {x: 0, y: 0, w: nodes[0].w, h: nodes[0].h}}, edges: [], bounds: {w: nodes[0].w, h: nodes[0].h}}
          : layout({nodes, edges}, {dirs: ['LR'], view});
      });
      const across = r.across || PIECE_GAP, down = i => r.downs ? r.downs[i] || 0 : opts.lanes ? LANE_LINE_GAP : LINE_GAP;
      let x = 0, y = 0, lineH = 0, w = 0, line = 0;
      const placed = pieces.map(p => {
        if (x > 0 && x + p.bounds.w > wrap) { x = 0; y += lineH + down(line++); lineH = 0; }
        const at = {p, x, y};
        x += p.bounds.w + across; lineH = Math.max(lineH, p.bounds.h); w = Math.max(w, x - across);
        return at;
      });
      return {r, placed, w, h: y + lineH + (r.downs ? down(line) : 0) + (r.title && !opts.lanes ? TITLE : 0)};
    });
    // Rows set on lines: a row joins the line before it when both fit the wrap width.
    const lines = [], beside = opts.grid ? opts.grid.across : ROW_GAP, gap = opts.grid ? opts.grid.rowGap : ROW_GAP;
    rows.forEach(row => {
      const last = lines.at(-1);
      if (last && !opts.lanes && last.w + beside + row.w <= wrap) { last.rows.push(row); last.w += beside + row.w; last.h = Math.max(last.h, row.h); }
      else lines.push({rows: [row], w: row.w, h: row.h});
    });
    const below = lines.reduce((h, l) => h + gap + l.h, 0);
    const core = spec.core.nodes.length ? layout(spec.core, {...opts, view: opts.coreView || [view[0], Math.max(160, view[1] - below)]})
      : {boxes: {}, edges: [], bounds: {w: 0, h: 0}, dir: 'LR'};
    // Lanes (`opts.lanes`, the whole system of a map sorted into layers): every part starts right of a gutter that
    // holds each lane's title, level with its first row, and each row under the graph is a lane of its own there.
    const lanes = opts.lanes, G = lanes ? LANE_GUTTER : 0;
    const W = G + Math.max(core.bounds.w, ...lines.map(l => l.w)), out = {boxes: {}, edges: [], titles: [], dir: core.dir};
    const put = (src, dx, dy) => {
      Object.entries(src.boxes).forEach(([id, b]) => { out.boxes[id] = {...b, x: b.x + dx, y: b.y + dy}; });
      src.edges.forEach(e => out.edges.push({...e, points: e.points.map(([px, py]) => [px + dx, py + dy]),
        label: e.label && {...e.label, x: e.label.x + dx, y: e.label.y + dy}}));
    };
    put(core, G + (W - G - core.bounds.w) / 2, 0);
    if (lanes) out.lanes = !spec.core.nodes.length ? [] : lanes.map(l => {
      const bs = l.ids.map(id => out.boxes[id]).filter(Boolean);
      return {key: l.key, title: l.title, top: Math.min(...bs.map(b => b.y)), bottom: Math.max(...bs.map(b => b.y + b.h))};
    });
    let y = core.bounds.h;
    lines.forEach(l => {
      y += core.bounds.h || y ? gap : 0;
      let x = opts.grid ? 0 : lanes ? G : (W - l.w) / 2;
      l.rows.forEach(({r, placed, w}) => {
        if (r.title && lanes) out.lanes.push({key: r.key, title: r.title, top: y, bottom: y + Math.max(...placed.map(({p, y: py}) => py + p.bounds.h))});
        else if (r.title) out.titles.push({key: r.key, title: r.title, x, y, w});
        placed.forEach(({p, x: px, y: py}) => put(p, x + px, y + (r.title && !lanes ? TITLE : 0) + py));
        x += w + beside;
      });
      y += l.h;
    });
    out.bounds = {x: 0, y: 0, w: W, h: y};
    out.head = core.bounds.h;  // the graph's height: it's at the top
    return out;
  }
  const LANE_GUTTER = 48;  // room for a lane's icon (its title and meaning open from it), left of its parts
  const LANE_SEP = 20;     // between boxes side by side in a lane

  // A level as the page shows it. Its graph is drawn whenever the graph's own parts and lines show at 85 % or more in
  // the canvas (`view`, with `pad` around the drawing): with the rows under it, laid out for what they leave when
  // everything fits, else for the whole canvas, the rows then reached by moving the map. Only a graph that can't be
  // shown at 85 % is focus mode: its parts and the rows' parts on one grid of columns, left-aligned, as many to a line
  // as shows them largest, with gaps between the graph's lines of parts as tall as any one part's lines need (fan()
  // draws the selected part's). The boxes lose their summaries (`small`) only when the grid can't be shown at 85 % with
  // them. `services`: graph parts put after the others there.
  const READABLE = 0.85, LANES_READABLE = 0.85;  // lanes: see readable(); 13 px text stays 11 px or more
  const CLEAR = 16;       // focus mode: the least room between a line and a box it passes
  const LANE = 10;        // focus mode: between two lines running side by side in a gap
  const GUTTER = 56;      // focus mode: the least height of a gap that lines run along
  const NEIGHBOUR = 40;   // focus mode: the gap between columns when parts side by side connect (a short arrow)
  const FOCUS_PAD = 10;   // focus mode: the margin round the drawing (its lines stay inside the grid's gaps)
  const ROWS_APART = 20;  // focus mode: between the graph's grid and each row under it
  function readable(spec, opts) {
    opts = opts || {};
    const view = opts.view || [1000, 620], pad = opts.pad || 0;
    const zoom = L => Math.min(1, view[0] / (L.bounds.w + 2 * pad), view[1] / (L.bounds.h + 2 * pad));
    const drawn = compose(spec, opts);
    if (zoom(drawn) >= READABLE) return {...drawn, focus: false, zoom: zoom(drawn), pad};
    // Lanes say what the system is made of, which a grid would lose: they're kept a little smaller first, and on a
    // canvas too narrow even for that each lane becomes a titled row of its own that wraps, its lines shown when a
    // part is chosen (`rowsOnly`).
    if (opts.lanes && zoom(drawn) >= LANES_READABLE) return {...drawn, focus: false, zoom: zoom(drawn), pad};
    // The lanes fit but the quiet row under them doesn't: the lanes show whole, the row is reached by moving the map.
    const headZoom = L => Math.min(1, view[0] / (L.bounds.w + 2 * pad), view[1] / (L.head + 2 * pad));
    if (opts.lanes && headZoom(drawn) >= LANES_READABLE) return {...drawn, focus: false, tall: true, zoom: headZoom(drawn), pad};
    if (opts.lanes) {
      const byId = new Map(spec.core.nodes.map(n => [n.id, n]));
      const laneRows = opts.lanes.map(l => ({key: l.key, title: l.title, nodes: l.ids.map(id => byId.get(id)).filter(Boolean), edges: []}));
      const rows = compose({core: {nodes: [], edges: []}, rows: [...laneRows, ...spec.rows]}, {...opts, wrap: Math.max(320, view[0] / READABLE - LANE_GUTTER - 2 * pad)});
      return {...rows, focus: false, rowsOnly: true, zoom: zoom(rows), pad};
    }
    if (spec.core.nodes.length && zoom(layout(spec.core, {...opts, view})) >= READABLE) {
      // `tall`: Fit shows the graph whole, at the top; `zoom` is what it shows it at.
      const tall = compose(spec, {...opts, coreView: view});
      return {...tall, focus: false, tall: true, pad, zoom: Math.min(1, view[0] / (tall.bounds.w + 2 * pad), view[1] / (tall.head + 2 * pad))};
    }
    const later = new Set(opts.services || []), nodes = [...spec.core.nodes.filter(n => !later.has(n.id)), ...spec.core.nodes.filter(n => later.has(n.id))];
    // The gaps a grid of `columns` needs: between columns, NEIGHBOUR when two parts side by side connect (their line is
    // a short straight arrow across), else MIN_GAP; under each line of parts, room for as many lines as any one part
    // runs along it (none: a plain gap).
    const fpad = Math.min(pad, FOCUS_PAD), fit = L => Math.min(1, view[0] / (L.bounds.w + 2 * fpad), view[1] / (L.bounds.h + 2 * fpad));
    const gaps = columns => {
      const cell = {}, lines = Math.ceil(nodes.length / columns), downs = new Array(lines).fill(0);
      nodes.forEach((n, i) => { cell[n.id] = [Math.floor(i / columns), i % columns]; });
      const beside = e => cell[e.from] && cell[e.to] && cell[e.from][0] === cell[e.to][0] && Math.abs(cell[e.from][1] - cell[e.to][1]) === 1;
      const across = spec.core.edges.some(beside) ? NEIGHBOUR : MIN_GAP;
      nodes.forEach(n => {
        const runs = new Map(), bump = k => runs.set(k, (runs.get(k) || 0) + 1);
        plan(cell, columns, lines, across, n.id, spec.core.edges.filter(e => e.from === n.id || e.to === n.id)).filter(p => !p.across).forEach(p => {
          bump(p.first);
          if (p.k !== undefined) bump(p.last);
        });
        runs.forEach((v, r) => { downs[r] = Math.max(downs[r], v); });
      });
      return {across, downs: downs.map((v, i) => v ? Math.max(GUTTER, 2 * CLEAR + (v - 1) * LANE) : i < lines - 1 ? LINE_GAP : 0)};
    };
    // A canvas too narrow for two columns at 85 % (a phone): one column of whole boxes, with their summaries, that the
    // owner moves down, rather than columns cut at the canvas's edge.
    const widestAll = Math.max(...[nodes, ...spec.rows.map(r => r.nodes)].flat().map(n => n.w));
    const narrow = (2 * widestAll + MIN_GAP) * READABLE + 2 * Math.min(pad, FOCUS_PAD) > view[0];
    // `small`: every box at its size without its summary (narrower too, when its title allows), the rows' as well.
    const grid = small => {
      const shrink = ns => small ? ns.map(n => ({...n, ...n.small})) : ns, core = shrink(nodes), rowsOf = spec.rows.map(r => ({...r, nodes: shrink(r.nodes)}));
      const widest = Math.max(...[core, ...rowsOf.map(r => r.nodes)].flat().map(n => n.w));
      let best = null;
      for (let columns = 1; columns <= (narrow ? 1 : Math.min(6, Math.max(1, core.length))); columns++) {
        const {across, downs} = gaps(columns);
        const all = {core: {nodes: [], edges: []}, rows: [{key: 'core', title: '', nodes: core, edges: [], across, downs},
          ...rowsOf.map(r => ({...r, edges: [], across}))]};
        const L = compose(all, {...opts, lanes: null, wrap: columns * widest + (columns - 1) * across, grid: {across, rowGap: ROWS_APART}});
        // Its boxes all fit across at 85 % (the view less Fit's 16 px margins; they keep 4 px from the canvas's sides), so
        // Fit never cuts a box at the canvas's sides. One column always counts.
        if (columns > 1 && L.bounds.w * READABLE > view[0] + 24) continue;
        if (!best || fit(L) > fit(best) + 1e-9) best = {...L, downs, across};
      }
      // Where each of the graph's parts sits in the grid, for fan().
      const at = core.map(n => best.boxes[n.id]), xs = [...new Set(at.map(b => b.x))].sort((a, b) => a - b);
      const ys = [...new Set(at.map(b => b.y))].sort((a, b) => a - b), cell = {};
      core.forEach((n, i) => { cell[n.id] = [ys.indexOf(at[i].y), xs.indexOf(at[i].x)]; });
      const grid = {cell, colX: xs, colW: Math.max(...at.map(b => b.w)), across: best.across, rowTop: ys,
        rowBottom: ys.map(y => Math.max(...at.filter(b => b.y === y).map(b => b.y + b.h))), under: best.downs.at(-1)};
      const {downs, across, ...shown} = best;
      return {...shown, focus: true, compact: small, zoom: fit(best), pad: fpad, grid};
    };
    // Still too big: the parts' boxes lose their summaries (`small`: each node's size without it), as in the rows.
    const full = grid(false);
    return full.zoom >= READABLE || narrow || !nodes.every(n => n.small) ? full : grid(true);
  }

  // How each of the selected part's lines runs in focus mode's grid (`cell`: id -> [line, column], `rows`: how many
  // lines of parts, `across`: the gap between columns): straight across to a part beside it in its line when that gap
  // is wide enough to read; else out of its bottom into the gap under its line (`first`; the gap under line r is gap
  // r), or out of its top into the gap above, for a part in a line above; when it must pass a line, down the gap beside
  // a column (`k`: the gap left of column k; past a part in its own column, the gap outside the grid when the column
  // is at its edge) to the gap next to the other part's line (`last`), which it enters from above or below. A part
  // further along its own line is reached through the gap above or under that line, whichever its other lines use
  // less (above when even; under the first line, above the last).
  function plan(cell, columns, rows, across, sel, lines) {
    const [rs, cs] = cell[sel];
    const plans = lines.filter(e => (e.from === sel ? e.to : e.from) in cell).map(e => {
      const other = e.from === sel ? e.to : e.from, [rt, ct] = cell[other];
      if (rt === rs && Math.abs(ct - cs) === 1 && across >= NEIGHBOUR) return {e, other, across: true};
      if (rt === rs) return {e, other, along: true};
      const up = rt < rs, first = up ? rs - 1 : rs;
      const p = {e, other, up, first, last: up ? rt : rt - 1};
      if (Math.abs(rt - rs) > 1) p.k = ct > cs ? ct : ct < cs ? ct + 1 : cs === columns - 1 ? columns : cs;
      return p;
    });
    const load = r => plans.filter(p => p.first === r || p.last === r).length;
    plans.filter(p => p.along).forEach(p => {
      const up = rs > 0 && (rs === rows - 1 || load(rs - 1) <= load(rs));
      Object.assign(p, {up, first: up ? rs - 1 : rs, last: up ? rs - 1 : rs});
      delete p.along;
    });
    return plans;
  }

  // Focus mode draws the selected part's lines only, to the graph's other parts in readable()'s grid, along plan()'s
  // routes, nested so the fan doesn't cross itself, each line CLEAR of the boxes it passes and LANE from the next. A
  // line that runs on away from the part (Z-shaped) takes, the further it goes, a port further out and a track nearer
  // the side it comes from; a line that turns back into the part's own line of the grid (U-shaped) takes a track
  // nearer still, the further it goes the further in, and a port outside the others on its side, the further it goes
  // the further out. `lines`: [{id, from, to}], each with `sel` at one end; the result: [{id, from, to, points}], the
  // points running from `from` to `to`.
  function fan(L, sel, lines) {
    const g = L.grid, B = L.boxes;
    if (!g || !(sel in g.cell)) return [];
    const S = B[sel], C = g.colX.length, rows = g.rowTop.length, rs = g.cell[sel][0];
    const mid = b => b.x + b.w / 2;
    const gapTop = r => g.rowBottom[r], gapBottom = r => r + 1 < rows ? g.rowTop[r + 1] : g.rowBottom[r] + g.under;
    // The gap left of column k (k = C: right of the grid): its edge on the selected part's side, and its tracks, the
    // first down its middle (outside the grid, CLEAR out).
    const side = k => k === 0 ? g.colX[0] : g.colX[k - 1] + g.colW;
    const track = (k, t) => k === 0 ? side(0) - CLEAR - t * LANE : k === C ? side(C) + CLEAR + t * LANE
      : side(k) + g.across / 2 + (t % 2 ? 1 : -1) * Math.ceil(t / 2) * (LANE / 2);
    const plans = plan(g.cell, C, rows, g.across, sel, lines);
    plans.forEach(p => { const rt = g.cell[p.other][0]; p.top = !p.across && rt > p.last; p.tx = mid(B[p.other]); p.u = !p.across && rt === rs; });
    const turn = p => p.k !== undefined ? track(p.k, 0) : p.tx, right = p => turn(p) > mid(S);
    [false, true].forEach(up => {
      const list = plans.filter(p => !p.across && p.up === up), byX = (a, b) => turn(a) - turn(b) || a.tx - b.tx;
      // Ports, left to right: the U-shaped lines going left, the nearest first; the others; those going right, the
      // furthest first. So each U nests inside the ones going further, and the others start between them.
      const ordered = [...list.filter(p => p.u && !right(p)).sort((a, b) => byX(b, a)), ...list.filter(p => !p.u).sort(byX),
        ...list.filter(p => p.u && right(p)).sort((a, b) => byX(b, a))];
      const xs = spread(ordered.map(p => p.u ? (right(p) ? Infinity : -Infinity) : turn(p)), S.x + PORT_MARGIN, S.x + S.w - PORT_MARGIN);
      ordered.forEach((p, i) => { p.px = xs[i]; });
    });
    const runs = new Map();
    const add = (r, p, key, a, b, fromTop) => { if (!runs.has(r)) runs.set(r, []); runs.get(r).push({p, key, a, b, fromTop}); };
    plans.filter(p => !p.across).forEach(p => {
      add(p.first, p, 'y1', p.px, turn(p), !p.up);
      if (p.k !== undefined) add(p.last, p, 'y2', turn(p), p.tx, !p.up);
    });
    // In a gap, the U-shaped runs nearest the side they come from, the shortest first; then the others, those going
    // furthest out first, on each side. The runs sit in the middle of the gap, LANE apart.
    runs.forEach((list, r) => {
      const u = x => x.p.u && x.key === 'y1', left = x => x.b < x.a;
      const out = (a, b) => left(a) ? a.b - b.b : b.b - a.b, back = (a, b) => left(a) ? b.b - a.b : a.b - b.b;
      const edge = (gapBottom(r) - gapTop(r) - (list.length - 1) * LANE) / 2;
      [...list.filter(x => u(x) && left(x)).sort(back), ...list.filter(x => u(x) && !left(x)).sort(back),
        ...list.filter(x => !u(x) && left(x)).sort(out), ...list.filter(x => !u(x) && !left(x)).sort(out)].forEach((x, i) => {
        x.p[x.key] = x.fromTop ? gapTop(r) + edge + LANE * i : gapBottom(r) - edge - LANE * i;
      });
    });
    const byGap = new Map();
    plans.filter(p => p.k !== undefined).sort((a, b) => Math.abs(b.y2 - b.y1) - Math.abs(a.y2 - a.y1)).forEach(p => {
      const taken = byGap.get(p.k) || [], lo = Math.min(p.y1, p.y2), hi = Math.max(p.y1, p.y2);
      let t = 0;
      while (taken.some(o => o.t === t && o.lo < hi + LANE && lo < o.hi + LANE)) t++;
      taken.push({t, lo, hi}); byGap.set(p.k, taken);
      p.vx = track(p.k, t);
    });
    return plans.map(p => {
      const T = B[p.other];
      let pts;
      if (p.across) {
        const y = (Math.max(S.y, T.y) + Math.min(S.y + S.h, T.y + T.h)) / 2;
        pts = T.x > S.x ? [[S.x + S.w, y], [T.x, y]] : [[S.x, y], [T.x + T.w, y]];
      } else {
        const sy = p.up ? S.y : S.y + S.h, ty = p.top ? T.y : T.y + T.h;
        pts = p.k !== undefined ? [[p.px, sy], [p.px, p.y1], [p.vx, p.y1], [p.vx, p.y2], [p.tx, p.y2], [p.tx, ty]]
          : [[p.px, sy], [p.px, p.y1], [p.tx, p.y1], [p.tx, ty]];
      }
      pts = simplify(pts);
      if (p.e.from !== sel) pts.reverse();
      return {id: p.e.id, from: p.e.from, to: p.e.to, points: pts};
    });
  }

  // Focus mode: the selected part's lines to the parts on the other side of the graph/rows divide (a graph part's to
  // the rows under it, a row part's to the graph), drawn quietly. Every box sits on one grid of columns, so a line
  // leaves its box into the gap beside its line of boxes (just outside the box), runs along it to a gap between columns
  // (outside the grid at its edge), down or up that gap to just outside the other part's line, and into the other
  // box; lines sharing a stretch run on one track. `others`: [{id, other}]; the result: [{id, points}], from `sel`.
  function reach(L, sel, others) {
    const B = L.boxes, S = B[sel];
    if (!S || !others.length) return [];
    const all = Object.values(B), xs = [...new Set(all.map(b => b.x))].sort((a, b) => a - b), colW = Math.max(...all.map(b => b.w));
    const across = xs.length > 1 ? xs[1] - xs[0] - colW : MIN_GAP;
    const col = b => xs.indexOf(b.x), right = x => x + colW;
    // The gap beside a column: right of column c (c = last: outside the grid), or left of the first.
    const gapX = (c, side) => side > 0 ? (c === xs.length - 1 ? right(xs[c]) + CLEAR : right(xs[c]) + across / 2) : (c === 0 ? xs[0] - CLEAR : xs[c] - across / 2);
    const ports = spread(others.map(o => B[o.other].x + B[o.other].w / 2), S.x + PORT_MARGIN, S.x + S.w - PORT_MARGIN);
    return others.map((o, i) => {
      // Lines that share a gap run on one track there, as one quiet trunk that branches to each part.
      const T = B[o.other], same = T.y === S.y, down = same || T.y > S.y, g = 8;
      const px = ports[i], tx = T.x + T.w / 2;
      // Just outside a line of boxes: under its tallest box, or just above its tops (under a row's title, which sits a
      // little higher).
      const under = b => Math.max(...all.filter(x => x.y === b.y).map(x => x.y + x.h)) + g, over = b => b.y - 5;
      const sy = down ? S.y + S.h : S.y, ty = down && !same ? T.y : T.y + T.h;
      const y1 = down ? under(S) : over(S), y2 = same ? y1 : down ? over(T) : under(T);
      const cs = col(S), ct = col(T), side = ct > cs || (ct === cs && cs < xs.length - 1) ? 1 : -1, vx = gapX(cs, side);
      const pts = same ? [[px, sy], [px, y1], [tx, y1], [tx, ty]] : [[px, sy], [px, y1], [vx, y1], [vx, y2], [tx, y2], [tx, ty]];
      return {id: o.id, points: simplify(pts)};
    });
  }

  return {layout, compose, readable, fan, reach, LANES_READABLE};
});
