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
   - `lead`: the part the level opens on, the graph's part with the most connections here;
   - `lanes`: on the whole system of a map sorted into layers, the graph's parts by lane, one row each.
   Pure: the page loads it (window.MapScope); the tests run it under node: require('./mapscope.js'). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MapScope = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  // A connection's label on the canvas reads from one part to the other: its words in full when they're short and
  // have one preposition at most ("saves orders in"); for several with the same words, the words and how many
  // ("checks · 3"). Words that wouldn't read along the line ("builds record shapes on rules from") give way to "uses",
  // and several different ones to how many links ("35 links"). The details say every connection in full.
  const PREPOSITION = /^(from|in|on|to|into|onto|through|with|for|by|at|of|about|via|between|across|over|under|after|before|around|inside|within|against|among)$/i;
  const reads = w => { const ws = w.split(/\s+/); return ws.length <= 5 && ws.filter(x => PREPOSITION.test(x)).length <= 1; };
  function label(under) {
    const words = [...new Set(under.map(u => u.label || 'uses'))], n = under.length;
    // "\u00a0" keeps a count on the line of the word before it.
    if (words.length > 1) return `${n}\u00a0links`;
    if (!reads(words[0])) return n === 1 ? 'uses' : `${n}\u00a0links`;
    return n === 1 ? words[0] : `${words[0]}\u00a0·\u00a0${n}`;
  }
  // The whole system's lanes (map.md, Shape), top to bottom, by the parts' `layer`.
  const LANES = ['entry', 'logic', 'data', 'service'];
  const LANE_TITLES = {entry: 'Ways in', logic: 'What it does', data: 'Storage and connections', service: 'Outside services'};
  // What each lane means, for its icon's card on the canvas (the list view and the Key say the titles in full).
  const LANE_HINTS = {
    entry: 'Where people and other systems start something: pages, commands, jobs that run on a timer.',
    logic: 'The project’s own work: the steps and rules that do what people asked for.',
    data: 'Where things are kept, such as a database or files, and the code that reads and writes them.',
    service: 'Services other companies run that the project uses, such as sending email or taking payments.',
    support: 'Setup, tests and tools: they keep the project working, but nobody uses them directly.',
    shared: 'Parts that many others use.'};
  const LANE_ICONS = {entry: 'door', logic: 'act', data: 'db', service: 'service', support: 'tool', shared: 'map'};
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

    // The groups of a way in (command groups, sets of pages) don't connect: the biggest come first.
    if (comps[scope] && comps[scope].layer === 'entry') order.sort((a, b) => ((comps[b].canDoLines || []).length - (comps[a].canDoLines || []).length) || order.indexOf(a) - order.indexOf(b));
    const ins = m => inner.filter(e => e.to === m).map(e => e.from), outs = m => inner.filter(e => e.from === m).map(e => e.to);
    // The whole system of a map sorted into layers (map.md, Shape) is drawn in lanes, from the ways in down to the
    // outside services; startup, settings and support sit behind the scenes, in the row under them.
    const layered = scope === 'root' && members.some(m => ['entry', 'logic', 'data'].includes(comps[m].layer));
    const behind = m => comps[m].support || (layered && ['setup', 'support'].includes(comps[m].layer));
    const support = new Set(lineage(scope).some(x => comps[x].support) ? [] : members.filter(behind));
    const eligible = members.filter(m => comps[m].role !== 'service' && !support.has(m));
    // Shared means underneath: used by many siblings while using few of them. A busy area that both uses and is used
    // by its neighbours stays in the graph. The lanes already say what sits underneath.
    const shared = new Set(layered ? [] : members.filter(m => {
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
    // Drawn: connections within the graph, and within one row. The rest show when one of their ends is selected. In
    // lanes, only those to the next lane down are drawn: the picture reads as layers handing work down, and a line
    // within a lane (Features and the Rules they share) or past one (the commands straight to the database) shows when
    // either end is chosen.
    const laneOf = m => Math.max(0, LANES.indexOf(comps[m].role === 'service' ? 'service' : comps[m].layer || 'logic'));
    // The next lane down is the next one the project has: with no storage lane, the features' lines to the outside
    // services are next-lane lines.
    const present = [...new Set(members.filter(m => !behind(m)).map(laneOf))].sort((a, b) => a - b);
    const step = e => !layered || present.indexOf(laneOf(e.to)) - present.indexOf(laneOf(e.from)) === 1;
    edges.forEach(e => { e.drawn = !e.out && band(e.from) === band(e.to) && step(e); });
    // An outside service that only features reach straight (past the storage lane) still gets its busiest line, so no
    // service looks unused.
    if (layered) members.filter(m => comps[m].role === 'service' && !edges.some(e => e.drawn && e.to === m)).forEach(m => {
      const best = edges.filter(e => !e.out && e.to === m && band(e.from) === band(m)).sort((a, b) => b.weight - a.weight)[0];
      if (best) best.drawn = true; });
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
    // A part here reaches an outside service through another part here when one of its parts uses a part there that
    // uses the service (an order part uses Card payment link, in Shared services, which uses the card payment service): `by`
    // reaches it through `part`, which lies in `via`. Counted among the parts that use the service.
    const through = m => {
      if (!comps[m] || comps[m].role !== 'service') return [];
      const out = new Map(), uses = (x, y) => (comps[x].deps || []).some(([b]) => b === y);
      Object.keys(comps).filter(u => uses(u, m)).forEach(u => {
        const ru = rep(u); if (!ru || ru.out || ru.id === m) return;
        Object.keys(comps).filter(a => uses(a, u)).forEach(a => {
          const ra = rep(a); if (!ra || ra.out || ra.id === ru.id || ra.id === m || ins(m).includes(ra.id)) return;
          if (!out.has(ra.id + '>' + u)) out.set(ra.id + '>' + u, {by: ra.id, via: ru.id, part: u}); }); });
      return [...out.values()];
    };
    // Each lane's parts in one row, top to bottom. `rank`: its row, counted in twos as the layout's ranks are.
    let lanes = null, rank = () => undefined;
    if (layered) {
      lanes = LANES.map((key, i) => ({key, title: LANE_TITLES[key], ids: core.filter(m => laneOf(m) === i)})).filter(l => l.ids.length);
      const at = new Map(lanes.flatMap((l, i) => l.ids.map(m => [m, 2 * i])));
      rank = m => at.get(m);
    }
    return {scope, members: order, core, shared: order.filter(m => shared.has(m)), support: order.filter(m => support.has(m)), lanes, rank,
      band, edges, lines, lead, through, usedBy: m => new Set([...ins(m), ...through(m).map(t => t.by)]).size, usedDirect: m => ins(m).length, outside: {uses: chips('uses'), usedBy: chips('usedBy')}};
  }

  return {level, label, tree, LANE_TITLES, LANE_HINTS, LANE_ICONS};
});
