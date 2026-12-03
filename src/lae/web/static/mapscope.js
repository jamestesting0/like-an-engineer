/* What one level of the map shows (web-app.md, How it works), so it stays readable however many connections the
   records hold:
   - the scope's parts, with every connection between parts inside them rolled up to the boxes they sit in;
   - shared parts: a part (or outside service) that most of its siblings use, at least half of those that aren't
     services or support and at least three, sits in a "Used across" row, its incoming lines not drawn;
   - support parts: tests, checks and guides (`support` from the server: `role: support`, or a part holding only test
     and doc files) sit in a quiet row, unless the scope is support itself;
   - a part used only by parts in those rows, and using nothing else, joins their row (a database the shared records
     use, a code host the tests use);
   - parts outside the scope aren't boxes: their connections are counted per outside part, for chips above the canvas;
   - `lead`: the part the level opens on, the graph's part with the most connections here.
   Pure: the page loads it (window.MapScope); the tests run it under node: require('./mapscope.js'). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MapScope = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const PARTICLES = new Set(['up', 'out', 'in', 'on', 'off', 'over', 'through', 'back', 'down', 'into', 'for']);
  const AUXILIARIES = new Set(['will', 'would', 'can', 'could', 'may', 'might', 'must', 'shall', 'should', 'does', 'do',
    'did', 'is', 'are', 'was', 'were', 'has', 'have', 'had']);

  // The verb of a connection's words: "reads" from "reads rules from", "looks up" from "looks up titles in", "will
  // charge" from "will charge cards through".
  function verb(text) {
    const w = (text || 'uses').replace(/[,;:.]/g, '').split(/\s+/), i = w.length > 1 && AUXILIARIES.has(w[0].toLowerCase()) ? 1 : 0;
    return w.slice(0, w.length > i + 2 && PARTICLES.has(w[i + 1]) ? i + 2 : i + 1).join(' ');
  }
  // A connection's label on the canvas: its words when they're short, else its verb; for several, the two most common
  // verbs and how many connections the line stands for ("reads and saves · 35"). Never just a count. The details
  // say every connection in full.
  const SHORT = 24;
  function label(under) {
    const words = [...new Set(under.map(u => u.label || 'uses'))], fit = w => w.length <= SHORT ? w : verb(w);
    if (under.length === 1) return fit(words[0]);
    // "\u00a0" keeps the count on the line of the word before it.
    if (words.length === 1) return `${fit(words[0])}\u00a0·\u00a0${under.length}`;
    const count = new Map();
    under.forEach(u => { const v = verb(u.label); count.set(v, (count.get(v) || 0) + 1); });
    const top = [...count.entries()].sort((a, b) => b[1] - a[1]).slice(0, 2).map(e => e[0]);
    return `${top.join(' and ')}\u00a0·\u00a0${under.length}`;
  }
  // A tag's words, on a part the selected one connects to: the connection's words when short, else its verb; for
  // several, the most common verb and how many ("reads · 7"); the details say every connection in full.
  function brief(under) {
    if (under.length === 1) { const w = under[0].label || 'uses'; return w.length <= SHORT ? w : verb(w); }
    const count = new Map();
    under.forEach(u => { const v = verb(u.label); count.set(v, (count.get(v) || 0) + 1); });
    return `${[...count.entries()].sort((a, b) => b[1] - a[1])[0][0]}\u00a0·\u00a0${under.length}`;
  }

  function tree(comps) {
    const parentOf = id => { const p = comps[id] && comps[id].parent; return p && comps[p] ? p : 'root'; };
    const kids = new Map();
    Object.keys(comps).forEach(id => { const p = parentOf(id); if (!kids.has(p)) kids.set(p, []); kids.get(p).push(id); });
    const children = id => kids.get(id) || [];
    // The part and the parts around it, outermost first; a parent loop (`lae check` reports it) still ends.
    const lineage = id => { const out = []; for (let x = id; x && x !== 'root' && !out.includes(x); x = parentOf(x)) out.unshift(x); return out; };
    return {parentOf, children, lineage};
  }

  function level(comps, scope) {
    const {parentOf, children, lineage} = tree(comps);
    const members = children(scope), inside = new Set(members), around = new Set(scope === 'root' ? [] : lineage(scope));
    // The box a part is drawn as: the member it lies in, or, outside the scope, the part around it nearest the top
    // that isn't around the scope too.
    const rep = id => {
      if (!comps[id] || around.has(id)) return null;
      const line = lineage(id), m = line.find(x => inside.has(x));
      if (m) return {id: m, out: false};
      const o = line.find(x => !around.has(x) && (parentOf(x) === 'root' || around.has(parentOf(x))));
      return o ? {id: o, out: true} : null;
    };
    const byPair = new Map();
    Object.entries(comps).forEach(([a, c]) => (c.deps || []).forEach(([b, text]) => {
      const ra = rep(a), rb = rep(b);
      if (!ra || !rb || ra.id === rb.id || (ra.out && rb.out)) return;
      const key = ra.id + '>' + rb.id;
      if (!byPair.has(key)) byPair.set(key, {id: key, from: ra.id, to: rb.id, out: ra.out || rb.out, under: []});
      byPair.get(key).under.push({a, b, label: text || null});
    }));
    const edges = [...byPair.values()].map(e => ({...e, label: label(e.under), weight: e.under.length,
      planned: !!(comps[e.from].planned || comps[e.to].planned)}));
    const inner = edges.filter(e => !e.out);

    // In the order connections run, what uses before what it's used by (a loop keeps the records' order).
    const waiting = new Map(members.map(m => [m, inner.filter(e => e.to === m).length])), order = [];
    while (order.length < members.length) {
      const next = members.find(m => !order.includes(m) && !waiting.get(m)) || members.find(m => !order.includes(m));
      order.push(next);
      inner.forEach(e => { if (e.from === next) waiting.set(e.to, waiting.get(e.to) - 1); });
    }

    const ins = m => inner.filter(e => e.to === m).map(e => e.from), outs = m => inner.filter(e => e.from === m).map(e => e.to);
    const support = new Set(lineage(scope).some(x => comps[x].support) ? [] : members.filter(m => comps[m].support));
    const eligible = members.filter(m => comps[m].role !== 'service' && !support.has(m));
    // Shared means underneath: used by many siblings while using few of them. A busy area that both uses and is used
    // by its neighbours stays in the graph.
    const shared = new Set(members.filter(m => {
      if (support.has(m)) return false;
      const users = ins(m).filter(u => eligible.includes(u)), pool = eligible.filter(x => x !== m).length;
      return users.length >= 3 && users.length >= pool / 2 && outs(m).filter(u => eligible.includes(u)).length <= users.length / 3;
    }));
    const quiet = m => shared.has(m) || support.has(m);
    for (let changed = true; changed;) {
      changed = false;
      for (const m of order) {
        if (quiet(m) || !ins(m).length || !ins(m).every(quiet) || !outs(m).every(quiet)) continue;
        (ins(m).every(x => support.has(x)) ? support : shared).add(m);
        changed = true;
      }
    }
    // A level made only of those rows is simply drawn as a graph.
    if (order.every(quiet)) { shared.clear(); support.clear(); }
    const core = order.filter(m => !quiet(m)), band = m => shared.has(m) ? 'shared' : support.has(m) ? 'support' : 'core';
    // Drawn: connections within the graph, and within one row. The rest show when one of their ends is selected.
    edges.forEach(e => { e.drawn = !e.out && band(e.from) === band(e.to); });
    // Two parts that use each other are one line with an arrowhead at each end, running the way most of it goes.
    const lines = [];
    edges.filter(e => e.drawn).forEach(e => {
      const back = lines.find(l => l.from === e.to && l.to === e.from);
      if (!back) { lines.push({...e, both: false}); return; }
      const under = [...back.under, ...e.under], [from, to] = e.weight > back.weight ? [e.from, e.to] : [back.from, back.to];
      Object.assign(back, {id: from + '<>' + to, from, to, both: true, under, weight: under.length, label: label(under), planned: back.planned || e.planned});
    });

    const chips = dir => {
      const by = new Map();
      edges.filter(e => e.out && (dir === 'uses' ? !inside.has(e.to) : !inside.has(e.from))).forEach(e => {
        const id = dir === 'uses' ? e.to : e.from;
        by.set(id, (by.get(id) || 0) + e.under.length);
      });
      return [...by.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([id, n]) => ({id, n}));
    };
    // The part the level opens on: of the graph's parts (services last), the one with the most connections to parts
    // here, then with lines to the most of the others.
    const count = m => inner.filter(e => e.from === m || e.to === m).reduce((n, e) => n + e.under.length, 0);
    const near = m => new Set(inner.filter(e => e.from === m || e.to === m).map(e => e.from === m ? e.to : e.from).filter(x => !quiet(x))).size;
    const own = core.filter(m => comps[m].role !== 'service'), pool = own.length ? own : core.length ? core : order;
    const lead = pool.slice().sort((a, b) => count(b) - count(a) || near(b) - near(a) || order.indexOf(a) - order.indexOf(b))[0];
    return {scope, members: order, core, shared: order.filter(m => shared.has(m)), support: order.filter(m => support.has(m)),
      band, edges, lines, lead, usedBy: m => ins(m).length, outside: {uses: chips('uses'), usedBy: chips('usedBy')}};
  }

  return {level, label, brief, tree};
});
