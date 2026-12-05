/* VisuForge benchmark explorer. Vanilla JS, no network, reads window.VF_DATA from data.js. */
(function () {
  'use strict';
  var D = window.VF_DATA;
  var main = document.getElementById('main');
  if (!D) {
    main.textContent = 'data.js was not found or failed to load. Rebuild the report with `visuforge report build`.';
    return;
  }

  // ------------------------------------------------------------------ helpers
  var SVGNS = 'http://www.w3.org/2000/svg';
  /* Okabe-Ito: distinguishable under the common colour-vision deficiencies. */
  var PALETTE = ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#56B4E9', '#D55E00', '#000000', '#999999'];
  var C_CTL = '#0072B2', C_TRAP = '#D55E00';  // control / trap encodings also differ in shape (circle vs diamond)
  var MOCK_TEXT = 'MOCK — infrastructure test, not model performance';
  var PENDING = 'pending real evaluation';
  var TASKS = D.tasks;
  var TASK = {};
  TASKS.forEach(function (t) { TASK[t.id] = t; });
  var SERIES = D.series || [];
  SERIES.forEach(function (s, i) { s.color = PALETTE[i % PALETTE.length]; });
  var REAL = SERIES.filter(function (x) { return !x.mock; });
  var MG = D.matched || [];
  var MGI = {};
  MG.forEach(function (g) { MGI[g.group_id] = g; });
  var OPS = ['crossing_as_junction', 'ignore_direction', 'ignore_state'];
  var OP_SHORT = { crossing_as_junction: 'Crossing read as junction', ignore_direction: 'Arrow direction ignored', ignore_state: 'Valve / pump state ignored' };
  var POOLED = '_pooled';  // key of the confirmatory all-operator H3 entry in matched stats
  var OUTCOME_LABEL = {
    both_correct: 'both correct',
    sensitivity_failure: 'sensitivity failure (same answer although the correct answer changed)',
    invariance_failure: 'invariance failure (answer changed although the correct answer did not)',
    other_error: 'other error (at least one answer wrong)',
    missing: 'missing answer(s)'
  };

  function append(el, kids) {
    kids.forEach(function (c) {
      if (c === null || c === undefined || c === false) return;
      if (Array.isArray(c)) { append(el, c); return; }
      el.appendChild(typeof c === 'object' ? c : document.createTextNode(String(c)));
    });
    return el;
  }
  function h(tag, attrs) {
    var el = document.createElement(tag);
    setAttrs(el, attrs);
    return append(el, Array.prototype.slice.call(arguments, 2));
  }
  function s(tag, attrs) {
    var el = document.createElementNS(SVGNS, tag);
    setAttrs(el, attrs);
    return append(el, Array.prototype.slice.call(arguments, 2));
  }
  function setAttrs(el, attrs) {
    if (!attrs) return;
    Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k.slice(0, 2) === 'on' && typeof v === 'function') el.addEventListener(k.slice(2), v);
      else if (k === 'text') el.textContent = v;
      else el.setAttribute(k, v === true ? '' : String(v));
    });
  }
  function pct(x) { return x === null || x === undefined ? '—' : (100 * x).toFixed(1) + '%'; }
  function num(x, d) { return x === null || x === undefined ? '—' : (d === undefined ? String(x) : Number(x).toFixed(d)); }
  function pval(p) { return p === null || p === undefined ? '—' : p < 0.001 ? '< 0.001' : p < 0.1 ? Number(p).toFixed(4) : Number(p).toFixed(3); }
  function signedPts(x) { return x === null || x === undefined ? '—' : (x > 0 ? '+' : x < 0 ? '−' : '±') + Math.abs(100 * x).toFixed(1) + ' pts'; }
  function uniq(a) { return a.filter(function (x, i) { return a.indexOf(x) === i; }); }
  function sortNum(a) { return a.slice().sort(function (x, y) { return (+x) - (+y); }); }
  function pretty(k) { return String(k).replace(/_/g, ' '); }
  function short(hx) { return hx ? String(hx).slice(0, 12) : '—'; }
  function mockBadge() { return h('span', { class: 'badge-mock', title: 'Produced by the mock provider for pipeline testing. These are not results of any real model.' }, MOCK_TEXT); }
  function mockTag() { return h('span', { class: 'badge-mock', title: MOCK_TEXT }, 'MOCK'); }  // short form inside tables and legends; banner + headings carry the full text
  function seriesName(sr) { return h('span', null, sr.label, sr.mock ? mockTag() : null); }
  function seriesShort(sr) { return h('span', { title: sr.label }, sr.label.length > 24 ? sr.label.slice(0, 23) + '…' : sr.label, sr.mock ? mockTag() : null); }
  function fmtAns(atype, v) {
    if (v === null || v === undefined) return '—';
    if (typeof v === 'boolean') return v ? 'yes' : 'no';
    if (Array.isArray(v)) return v.length ? v.join(', ') : 'none';
    if (typeof v === 'object') return JSON.stringify(v);
    return String(v);
  }
  function verdict(r) {
    if (!r) return h('span', { class: 'na' }, 'no answer');
    if (r.c === true) return h('span', { class: 'ok' }, '✓ correct');
    if (r.c === false) return h('span', { class: 'bad' }, '✗ wrong');
    return h('span', { class: 'na' }, 'unscored');
  }
  function markOf(r) {
    if (!r) return h('span', { class: 'mark na', 'aria-label': 'no answer', title: 'no answer' }, '·');
    if (r.c === true) return h('span', { class: 'mark ok', 'aria-label': 'correct', title: 'correct' }, '✓');
    if (r.c === false) return h('span', { class: 'mark bad', 'aria-label': 'wrong', title: 'wrong' }, '✗');
    return h('span', { class: 'mark na', 'aria-label': 'unscored', title: 'unscored' }, '?');
  }
  function trapTag(t) { return h('span', { class: 'tag trap', title: D.trap_info[t] || '' }, pretty(t)); }
  function matchTag(m) {
    if (!m) return null;
    return h('span', { class: 'tag ' + (m.role === 'trap' ? 'trap' : 'ctl'), title: 'Matched group ' + m.group_id + ' (' + pretty(m.operator) + ')' },
      'matched ' + m.role + ' · ' + pretty(m.operator));
  }
  function kv(pairs) {
    var dl = h('dl', { class: 'kv' });
    pairs.forEach(function (p) { if (p) append(dl, [h('dt', null, p[0]), h('dd', null, p[1])]); });
    return dl;
  }
  function tableOf(head, rows, numCols, opts) {
    numCols = numCols || [];
    opts = opts || {};
    return h('table', null,
      h('thead', null, h('tr', null, head.map(function (x, i) { return h('th', { class: numCols.indexOf(i) >= 0 ? 'num' : null, scope: 'col' }, x); }))),
      h('tbody', null, rows.map(function (r, ri) {
        return h('tr', { class: opts.totalLast && ri === rows.length - 1 ? 'total' : null }, r.map(function (c, i) { return h('td', { class: numCols.indexOf(i) >= 0 ? 'num' : null }, c); }));
      })));
  }
  function select(label, options, value, onchange) {
    var sel = h('select', { onchange: function () { onchange(sel.value); } },
      options.map(function (o) { return h('option', { value: o[0], selected: String(o[0]) === String(value) }, o[1]); }));
    return h('label', null, label, sel);
  }
  function anyMock(list) { return list.some(function (x) { return x.mock; }); }
  function legend(list) {
    return h('div', { class: 'legend' }, list.map(function (sr) {
      return h('span', null, h('span', { class: 'sw', style: 'background:' + sr.color }), sr.label, sr.mock ? mockTag() : null);
    }));
  }
  function pageHead(title, lede, extra) {
    return h('div', { class: 'page-head' }, h('h2', null, title, extra || null), lede ? h('p', { class: 'lede' }, lede) : null);
  }
  function panel(title, kids, attrs) {
    return h('section', attrs || { class: 'panel' }, title ? h('h3', null, title) : null, kids);
  }

  // ------------------------------------------------------------------ hover tooltip (charts: any element with data-tip)
  var tipEl = document.getElementById('tip');
  function showTip(e, text) {
    if (!tipEl) return;
    tipEl.textContent = text; tipEl.hidden = false;
    var x = e.clientX + 14, y = e.clientY + 14, r = tipEl.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 8) x = e.clientX - r.width - 14;
    if (y + r.height > window.innerHeight - 8) y = e.clientY - r.height - 14;
    tipEl.style.left = Math.max(4, x) + 'px'; tipEl.style.top = Math.max(4, y) + 'px';
  }
  document.addEventListener('mousemove', function (e) {
    var t = e.target && e.target.closest ? e.target.closest('[data-tip]') : null;
    if (t) showTip(e, t.getAttribute('data-tip')); else if (tipEl && !tipEl.hidden) tipEl.hidden = true;
  });
  document.addEventListener('scroll', function () { if (tipEl) tipEl.hidden = true; }, true);

  // ------------------------------------------------------------------ diagram inspector (zoom / pan / overlays)
  /* Overlays are drawn from the private scene geometry (D.scenes, PNG pixel coordinates). They are a reading aid
     for judges: question entities, crossings without a dot (not connected, rule R5), blocking gates (R2) and the
     element a counterfactual mutation changed. Overlay state and zoom survive re-renders. */
  var OV = { focus: true, cross: false, block: false };
  var VIEWS = {};       // view key -> {k, x, y}; x/y are fractions of viewport width/height
  var LIVE = [];        // inspectors in the current render: {key, apply, draw}
  var C_FOCUS = '#1b4f8f', C_CROSS = '#c2410c', C_BLOCK = '#b42318';
  function nodeBy(geo, pred) { return geo ? geo.n.filter(pred) : []; }
  function overlayMarks(svg, geo, marks) {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    if (!geo) return;
    var NS = { 'vector-effect': 'non-scaling-stroke', fill: 'none' };
    function attrs(o) { var r = {}; Object.keys(NS).forEach(function (k) { r[k] = NS[k]; }); Object.keys(o).forEach(function (k) { r[k] = o[k]; }); return r; }
    function route(p) { var c = p[3], pts = []; for (var i = 0; i + 1 < c.length; i += 2) pts.push(c[i] + ',' + c[i + 1]); return pts.join(' '); }
    if (OV.block) nodeBy(geo, function (n) { return n[3] === 'closed' || n[3] === 'stopped'; }).forEach(function (n) {
      append(svg, [s('rect', attrs({ x: n[4] - 26, y: n[5] - 26, width: 52, height: 52, rx: 4, stroke: C_BLOCK, 'stroke-width': 2.5, 'stroke-dasharray': '6 3' }))]);
    });
    if (OV.cross) geo.x.forEach(function (c) {
      append(svg, [s('circle', attrs({ cx: c[0], cy: c[1], r: 17, stroke: C_CROSS, 'stroke-width': 2.5 })),
        s('line', attrs({ x1: c[0] - 12, y1: c[1] + 12, x2: c[0] + 12, y2: c[1] - 12, stroke: C_CROSS, 'stroke-width': 2 }))]);
    });
    if (!OV.focus || !marks) return;
    (marks.pipes || []).forEach(function (pid) {
      var p = geo.p.filter(function (q) { return q[0] === pid; })[0];
      if (p) append(svg, [s('polyline', attrs({ points: route(p), stroke: C_FOCUS, 'stroke-width': 7, opacity: 0.45, 'stroke-linejoin': 'round' }))]);
    });
    (marks.ghost || []).forEach(function (p) {
      append(svg, [s('polyline', attrs({ points: route(p), stroke: C_CROSS, 'stroke-width': 3, 'stroke-dasharray': '8 6', 'stroke-linejoin': 'round' }))]);
    });
    var ent = marks.entities || [];
    ent.forEach(function (e) {
      var n = geo.n.filter(function (q) { return (e.id && q[0] === e.id) || (e.label && q[2] === e.label); })[0];
      if (!n) return;
      var cx = n[4], cy = n[5];
      // box around the symbol and the label drawn under it
      var bx = { x: cx - 46, y: cy - 30, width: 92, height: 78, rx: 8 };
      append(svg, [s('rect', attrs(Object.assign({ stroke: '#fff', 'stroke-width': 6 }, bx))), s('rect', attrs(Object.assign({ stroke: C_FOCUS, 'stroke-width': 3 }, bx)))]);
      if (e.role) {
        var tw = 9 * e.role.length + 14, ty = cy - 38;
        append(svg, [s('rect', { x: cx - tw / 2, y: ty - 15, width: tw, height: 22, rx: 3, fill: C_FOCUS }),
          s('text', { x: cx, y: ty + 1, 'text-anchor': 'middle', 'font-size': 14, 'font-weight': 600, fill: '#fff', 'font-family': 'inherit' }, e.role)]);
      }
    });
  }
  function overlayChips(hasCross, hasBlock, focusLabel) {
    function chip(key, label, cls, color) {
      var cb = h('input', { type: 'checkbox', checked: OV[key], onchange: function () { OV[key] = cb.checked; LIVE.forEach(function (v) { v.draw(); }); } });
      return h('label', { class: 'chip' }, cb, h('span', { class: 'key ' + cls, style: 'border-color:' + color }), label);
    }
    return [focusLabel ? chip('focus', focusLabel, 'ring', C_FOCUS) : null,
      hasCross ? chip('cross', 'Crossings (no dot: not connected)', 'ring', C_CROSS) : null,
      hasBlock ? chip('block', 'Blocking gates (closed / stopped)', 'sq', C_BLOCK) : null];
  }
  /* o: {key, src, alt, scene, marks, focusLabel, layers: [{src, cls, style}], extra (element inside stage), bar (extra toolbar nodes)} */
  function inspector(o) {
    var geo = o.geo !== undefined ? o.geo : (D.scenes ? D.scenes[o.scene] : null);
    var W = geo ? geo.c[0] : 1280, H = geo ? geo.c[1] : 960;
    var v = VIEWS[o.key] || (VIEWS[o.key] = { k: 1, x: 0, y: 0 });
    var ov = s('svg', { class: 'ov', viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' });
    var stage = h('div', { class: 'stage' }, h('img', { class: 'base', src: o.src, alt: o.alt, draggable: 'false' }),
      (o.layers || []).map(function (l) { return h('img', { src: l.src, alt: '', class: l.cls || null, style: l.style || null, draggable: 'false' }); }),
      ov, o.extra || null);
    var vp = h('div', { class: 'viewport', tabindex: 0, role: 'group', 'aria-label': o.alt + '. Zoom: plus and minus keys; pan: arrow keys; fit: 0.' }, stage);
    function clamp() {
      v.k = Math.min(8, Math.max(1, v.k));
      v.x = Math.min(0, Math.max(1 - v.k, v.x));
      v.y = Math.min(0, Math.max(1 - v.k, v.y));
    }
    function apply() {
      clamp();
      var w = vp.clientWidth || 1, hh = vp.clientHeight || 1;
      stage.style.transform = 'translate(' + (v.x * w).toFixed(1) + 'px,' + (v.y * hh).toFixed(1) + 'px) scale(' + v.k.toFixed(4) + ')';
      Array.prototype.forEach.call(document.querySelectorAll('[data-lvl="' + o.key + '"]'), function (el) { el.textContent = Math.round(v.k * 100) + '%'; });
      vp.classList.toggle('zoomed', v.k > 1.001);
    }
    function applyAll() { LIVE.forEach(function (x) { if (x.key === o.key) x.apply(); }); }
    function zoomAt(f, fx, fy) {  // fx, fy: focus point as fraction of the viewport
      var k2 = Math.min(8, Math.max(1, v.k * f));
      v.x = fx - (fx - v.x) * (k2 / v.k); v.y = fy - (fy - v.y) * (k2 / v.k); v.k = k2; applyAll();
    }
    function rel(e) { var r = vp.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; }
    vp.addEventListener('wheel', function (e) {
      if (!(e.ctrlKey || e.metaKey) && v.k <= 1.001) return;  // plain scroll keeps scrolling the page until zoomed in
      e.preventDefault();
      if (e.ctrlKey || e.metaKey) { var p = rel(e); zoomAt(Math.exp(-e.deltaY * 0.0025), p[0], p[1]); }
      else { var r = vp.getBoundingClientRect(); v.x -= e.deltaX / r.width; v.y -= e.deltaY / r.height; applyAll(); }
    }, { passive: false });
    var ptrs = {}, last = null, pinch = null;
    vp.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 && e.pointerType === 'mouse') return;
      ptrs[e.pointerId] = [e.clientX, e.clientY];
      var ids = Object.keys(ptrs);
      if (ids.length === 2) { var a = ptrs[ids[0]], b = ptrs[ids[1]]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); }
      if (v.k > 1.001 || ids.length === 2) { vp.setPointerCapture(e.pointerId); vp.classList.add('dragging'); }
      last = [e.clientX, e.clientY];
    });
    vp.addEventListener('pointermove', function (e) {
      if (!ptrs[e.pointerId]) return;
      ptrs[e.pointerId] = [e.clientX, e.clientY];
      var ids = Object.keys(ptrs), r = vp.getBoundingClientRect();
      if (ids.length === 2 && pinch) {
        var a = ptrs[ids[0]], b = ptrs[ids[1]], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        zoomAt(d / pinch, ((a[0] + b[0]) / 2 - r.left) / r.width, ((a[1] + b[1]) / 2 - r.top) / r.height); pinch = d; return;
      }
      if (v.k <= 1.001 || !last) return;
      v.x += (e.clientX - last[0]) / r.width; v.y += (e.clientY - last[1]) / r.height; last = [e.clientX, e.clientY]; applyAll();
    });
    function up(e) { delete ptrs[e.pointerId]; if (Object.keys(ptrs).length < 2) pinch = null; if (!Object.keys(ptrs).length) { last = null; vp.classList.remove('dragging'); } }
    vp.addEventListener('pointerup', up); vp.addEventListener('pointercancel', up);
    vp.addEventListener('dblclick', function (e) { var p = rel(e); if (v.k >= 7.9) { v.k = 1; v.x = 0; v.y = 0; applyAll(); } else zoomAt(2, p[0], p[1]); });
    vp.addEventListener('keydown', function (e) {
      var step = 0.1 / v.k, k = e.key;
      if (k === '+' || k === '=') zoomAt(1.4, 0.5, 0.5);
      else if (k === '-' || k === '_') zoomAt(1 / 1.4, 0.5, 0.5);
      else if (k === '0') { v.k = 1; v.x = 0; v.y = 0; applyAll(); }
      else if (k === 'ArrowLeft') { v.x += step; applyAll(); } else if (k === 'ArrowRight') { v.x -= step; applyAll(); }
      else if (k === 'ArrowUp') { v.y += step; applyAll(); } else if (k === 'ArrowDown') { v.y -= step; applyAll(); }
      else return;
      e.preventDefault();
    });
    var entry = { key: o.key, apply: apply, draw: function () { overlayMarks(ov, geo, o.marks); }, zoomAt: zoomAt,
      reset: function () { v.k = 1; v.x = 0; v.y = 0; applyAll(); }, src: o.src, geo: geo };
    var bar = o.noBar ? null : inspBar(o.key, [geo], o.focusLabel, function () { return entry; });
    LIVE.push(entry);
    entry.draw();
    requestAnimationFrame(apply);
    return h('div', { class: 'insp' }, bar, vp,
      o.noHint ? null : h('p', { class: 'insp-hint' }, 'Pinch or ⌘/Ctrl + scroll to zoom, drag to pan, double-click to zoom in. Keyboard: + − 0 and arrows.'));
  }
  /* Zoom buttons + overlay chips. getEntry() returns the inspector the buttons drive (any member of a linked set). */
  function inspBar(key, geos, focusLabel, getEntry) {
    var hasCross = geos.some(function (g) { return g && g.x.length; });
    var hasBlock = geos.some(function (g) { return g && g.n.some(function (n) { return n[3] === 'closed' || n[3] === 'stopped'; }); });
    function e() { return getEntry() || { zoomAt: function () {}, reset: function () {}, src: '' }; }
    return h('div', { class: 'insp-bar' },
      h('span', { class: 'zoom' },
        h('button', { type: 'button', title: 'Zoom out', 'aria-label': 'Zoom out', onclick: function () { e().zoomAt(1 / 1.5, 0.5, 0.5); } }, '−'),
        h('span', { class: 'lvl', 'data-lvl': key, 'aria-live': 'polite', style: 'display:inline-flex;align-items:center;justify-content:center;border-left:1px solid var(--rule)' }, '100%'),
        h('button', { type: 'button', title: 'Zoom in', 'aria-label': 'Zoom in', onclick: function () { e().zoomAt(1.5, 0.5, 0.5); } }, '+'),
        h('button', { type: 'button', title: 'Fit the whole diagram', onclick: function () { e().reset(); } }, 'Fit'),
        geos.length === 1 ? h('button', { type: 'button', title: 'Open the PNG in a new tab', onclick: function () { window.open(e().src, '_blank', 'noopener'); } }, 'PNG') : null),
      overlayChips(hasCross, hasBlock, focusLabel));
  }
  function linkedBar(key, geos, focusLabel) {
    return inspBar(key, geos, focusLabel, function () { return LIVE.filter(function (x) { return x.key === key; })[0]; });
  }
  window.addEventListener('resize', function () { LIVE.forEach(function (x) { x.apply(); }); });
  function taskMarks(t) {
    var sp = t.spec || {}, roles = { src: 'from', dst: 'to', gate: 'gate', target: 'target' };
    return { entities: Object.keys(roles).filter(function (k) { return sp[k]; }).map(function (k) { return { label: sp[k], role: roles[k] }; }) };
  }

  // ------------------------------------------------------------------ charts (inline SVG)
  /* Grouped vertical bars with Wilson 95% CI error bars and direct value labels.
     cats: [{key, label}], ser: [{label, color, cells: {key: {acc, lo, hi, n}}}] */
  function barChart(cats, ser, opt) {
    opt = opt || {};
    var W = Math.max(420, 70 + cats.length * Math.max(84, ser.length * 30 + 24)), H = 270;
    var m = { l: 52, r: 14, t: 16, b: 58 };
    var pw = W - m.l - m.r, ph = H - m.t - m.b;
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'chart', style: 'max-width:' + Math.round(W * 1.25) + 'px', role: 'img', 'aria-label': opt.title || 'bar chart' });
    function y(v) { return m.t + ph * (1 - v); }
    [0, 0.25, 0.5, 0.75, 1].forEach(function (g) {
      append(svg, [s('line', { x1: m.l, x2: W - m.r, y1: y(g), y2: y(g), class: 'grid' }),
        s('text', { x: m.l - 6, y: y(g) + 4, 'text-anchor': 'end', 'font-size': 11 }, (g * 100) + '%')]);
    });
    append(svg, [s('line', { x1: m.l, x2: m.l, y1: m.t, y2: m.t + ph, class: 'axis' }),
      s('line', { x1: m.l, x2: W - m.r, y1: m.t + ph, y2: m.t + ph, class: 'axis' }),
      s('text', { x: 14, y: m.t + ph / 2, transform: 'rotate(-90 14 ' + (m.t + ph / 2) + ')', 'text-anchor': 'middle', 'font-size': 12 }, opt.yLabel || 'accuracy'),
      s('text', { x: m.l + pw / 2, y: H - 8, 'text-anchor': 'middle', 'font-size': 12 }, opt.xLabel || '')]);
    var gw = pw / cats.length, bw = Math.min(34, (gw - 16) / Math.max(1, ser.length));
    cats.forEach(function (c, ci) {
      var gx = m.l + ci * gw + (gw - bw * ser.length) / 2;
      append(svg, [s('text', { x: m.l + ci * gw + gw / 2, y: m.t + ph + 16, 'text-anchor': 'middle', 'font-size': 11.5 }, c.label)]);
      ser.forEach(function (sr, si) {
        var cell = sr.cells[c.key];
        var x = gx + si * bw;
        if (!cell || !cell.n) {
          append(svg, [s('text', { x: x + bw / 2, y: m.t + ph - 4, 'text-anchor': 'middle', 'font-size': 10, fill: '#6b7280' }, 'n/a')]);
          return;
        }
        var title = sr.label + (sr.mock ? ' [MOCK]' : '') + ' — ' + c.label + ': ' + pct(cell.acc) + ' (' + cell.k + '/' + cell.n + '), 95% CI ' + pct(cell.lo) + '–' + pct(cell.hi);
        append(svg, [
          s('rect', { x: x + 1, y: y(cell.acc), width: bw - 2, height: Math.max(0, y(0) - y(cell.acc)), fill: sr.color, rx: 1.5, 'data-tip': title }),
          s('line', { x1: x + bw / 2, x2: x + bw / 2, y1: y(cell.lo), y2: y(cell.hi), class: 'err' }),
          s('line', { x1: x + bw / 2 - 4, x2: x + bw / 2 + 4, y1: y(cell.lo), y2: y(cell.lo), class: 'err' }),
          s('line', { x1: x + bw / 2 - 4, x2: x + bw / 2 + 4, y1: y(cell.hi), y2: y(cell.hi), class: 'err' }),
          s('text', { x: x + bw / 2, y: Math.min(y(cell.hi), y(cell.acc)) - 4, 'text-anchor': 'middle', 'font-size': 10.5 }, Math.round(100 * cell.acc) + '%'),
          s('text', { x: x + bw / 2, y: m.t + ph + 30, 'text-anchor': 'middle', 'font-size': 9.5, fill: '#575e6a' }, 'n=' + cell.n)
        ]);
      });
    });
    return svg;
  }

  /* Line chart over ordered categories (difficulty level) with CI whiskers. */
  function lineChart(cats, ser, opt) {
    opt = opt || {};
    var W = 620, H = 300, m = { l: 52, r: 20, t: 16, b: 46 };
    var pw = W - m.l - m.r, ph = H - m.t - m.b;
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'chart', style: 'max-width:' + Math.round(W * 1.25) + 'px', role: 'img', 'aria-label': opt.title || 'line chart' });
    function y(v) { return m.t + ph * (1 - v); }
    function x(i) { return m.l + (cats.length === 1 ? pw / 2 : 20 + i * (pw - 40) / (cats.length - 1)); }
    [0, 0.25, 0.5, 0.75, 1].forEach(function (g) {
      append(svg, [s('line', { x1: m.l, x2: W - m.r, y1: y(g), y2: y(g), class: 'grid' }),
        s('text', { x: m.l - 6, y: y(g) + 4, 'text-anchor': 'end', 'font-size': 11 }, (g * 100) + '%')]);
    });
    append(svg, [s('line', { x1: m.l, x2: m.l, y1: m.t, y2: m.t + ph, class: 'axis' }),
      s('line', { x1: m.l, x2: W - m.r, y1: m.t + ph, y2: m.t + ph, class: 'axis' }),
      s('text', { x: 14, y: m.t + ph / 2, transform: 'rotate(-90 14 ' + (m.t + ph / 2) + ')', 'text-anchor': 'middle', 'font-size': 12 }, opt.yLabel || 'accuracy'),
      s('text', { x: m.l + pw / 2, y: H - 6, 'text-anchor': 'middle', 'font-size': 12 }, opt.xLabel || '')]);
    cats.forEach(function (c, i) {
      append(svg, [s('text', { x: x(i), y: m.t + ph + 16, 'text-anchor': 'middle', 'font-size': 11.5 }, c.label)]);
    });
    ser.forEach(function (sr, si) {
      var off = (si - (ser.length - 1) / 2) * 5;
      var pts = [];
      cats.forEach(function (c, i) {
        var cell = sr.cells[c.key];
        if (!cell || !cell.n) return;
        var px = x(i) + off;
        pts.push(px + ',' + y(cell.acc));
        append(svg, [
          s('line', { x1: px, x2: px, y1: y(cell.lo), y2: y(cell.hi), stroke: sr.color, 'stroke-width': 1.5, opacity: 0.8 }),
          s('circle', { cx: px, cy: y(cell.acc), r: 4.5, fill: sr.color, stroke: '#fff', 'stroke-width': 2,
            'data-tip': sr.label + (sr.mock ? ' [MOCK]' : '') + ' — ' + c.label + ': ' + pct(cell.acc) + ' (' + cell.k + '/' + cell.n + '), 95% CI ' + pct(cell.lo) + '–' + pct(cell.hi) }),
          ser.length === 1 ? s('text', { x: px + 6, y: y(cell.acc) - 6, 'font-size': 10.5 }, Math.round(100 * cell.acc) + '%') : null
        ]);
      });
      if (pts.length > 1) svg.insertBefore(s('polyline', { points: pts.join(' '), fill: 'none', stroke: sr.color, 'stroke-width': 2 }), svg.firstChild.nextSibling);
    });
    return svg;
  }

  /* Paired dumbbell: one row per series, control (circle) and trap (diamond) accuracy on a shared 0-100% axis.
     rows: [{label, mock, st}] where st is a normalised matched stat (see matchedStat). */
  function dumbbell(groups, opt) {
    opt = opt || {};
    var rows = [];
    groups.forEach(function (g) { rows.push({ head: g.title }); g.rows.forEach(function (r) { rows.push(r); }); });
    var rowH = 26, W = 760, m = { l: 250, r: 24, t: 26, b: 30 };
    var H = m.t + m.b + rows.length * rowH, pw = W - m.l - m.r;
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'chart', style: 'max-width:' + Math.round(W * 1.3) + 'px', role: 'img', 'aria-label': opt.title || 'paired accuracy' });
    function x(v) { return m.l + pw * v; }
    [0, 0.25, 0.5, 0.75, 1].forEach(function (g) {
      append(svg, [s('line', { x1: x(g), x2: x(g), y1: m.t - 6, y2: H - m.b, class: 'grid' }),
        s('text', { x: x(g), y: H - m.b + 16, 'text-anchor': 'middle', 'font-size': 11 }, (g * 100) + '%')]);
    });
    rows.forEach(function (r, i) {
      var cy = m.t + i * rowH + rowH / 2, st = r.st;
      if (r.head) { append(svg, [s('text', { x: 0, y: cy + 5, 'font-size': 12.5, 'font-weight': 650, fill: '#15181d' }, r.head)]); return; }
      var lab = r.label.length > 26 ? r.label.slice(0, 25) + '…' : r.label;
      append(svg, [s('text', { x: m.l - 10, y: cy + 4, 'text-anchor': 'end', 'font-size': 12 }, lab + (r.mock ? ' [MOCK]' : ''))]);
      if (!st || !st.n) {
        append(svg, [s('text', { x: m.l + 4, y: cy + 4, 'font-size': 11, fill: '#6b7280' }, 'no complete pairs')]);
        return;
      }
      var xc = x(st.ctl.acc), xt = x(st.trap.acc);
      var tip = r.label + (r.mock ? ' [MOCK]' : '') + ': control ' + pct(st.ctl.acc) + ' vs trap ' + pct(st.trap.acc) + ' over ' + st.n + ' pairs; McNemar p ' + pval(st.p);
      append(svg, [
        s('line', { x1: xc, x2: xt, y1: cy, y2: cy, stroke: '#8a909b', 'stroke-width': 2 }),
        s('rect', { x: m.l, y: cy - rowH / 2, width: pw, height: rowH, class: 'hit', 'data-tip': tip }),
        s('circle', { cx: xc, cy: cy, r: 5.5, fill: C_CTL, 'pointer-events': 'none' }),
        s('rect', { x: xt - 5.5, y: cy - 5.5, width: 11, height: 11, fill: '#fff', stroke: C_TRAP, 'stroke-width': 2.2, 'pointer-events': 'none', transform: 'rotate(45 ' + xt + ' ' + cy + ')' })
      ]);
    });
    append(svg, [
      s('circle', { cx: m.l + 4, cy: 9, r: 5, fill: C_CTL }), s('text', { x: m.l + 14, y: 13, 'font-size': 11 }, 'control'),
      s('rect', { x: m.l + 74, y: 4, width: 9, height: 9, fill: 'none', stroke: C_TRAP, 'stroke-width': 2, transform: 'rotate(45 ' + (m.l + 78.5) + ' 8.5)' }), s('text', { x: m.l + 90, y: 13, 'font-size': 11 }, 'trap')
    ]);
    return svg;
  }

  /* Dot-and-whisker rows on a shared 0-100% axis: one estimate per row with its 95% Wilson interval.
     rows: [{label, color, mock, cell: {acc, lo, hi, k, n}}] */
  function forest(rows, opt) {
    opt = opt || {};
    var rowH = 30, W = 720 + (opt.labelW ? opt.labelW - 230 : 0), m = { l: opt.labelW || 230, r: 64, t: opt.refs ? 24 : 8, b: 30 };
    var H = m.t + m.b + rows.length * rowH, pw = W - m.l - m.r;
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'chart', style: 'max-width:' + W * 1.2 + 'px', role: 'img', 'aria-label': opt.title || 'accuracy with 95% intervals' });
    function x(v) { return m.l + pw * v; }
    [0, 0.25, 0.5, 0.75, 1].forEach(function (g) {
      append(svg, [s('line', { x1: x(g), x2: x(g), y1: m.t, y2: H - m.b, class: 'grid' }),
        s('text', { x: x(g), y: H - m.b + 18, 'text-anchor': 'middle', 'font-size': 11 }, (g * 100) + '%')]);
    });
    (opt.refs || []).forEach(function (rf) {  // reference lines, e.g. chance and a gate threshold
      append(svg, [s('line', { x1: x(rf.v), x2: x(rf.v), y1: m.t - 2, y2: H - m.b, stroke: rf.color || '#8a909b', 'stroke-width': 1.5, 'stroke-dasharray': '5 4' }),
        s('text', { x: x(rf.v) + (rf.anchor === 'end' ? -4 : 4), y: m.t - 8, 'text-anchor': rf.anchor || 'start', 'font-size': 10.5, fill: rf.color || '#5a6573' }, rf.label)]);
    });
    rows.forEach(function (r, i) {
      var cy = m.t + i * rowH + rowH / 2, c = r.cell;
      var maxc = opt.labelW ? Math.floor(opt.labelW / 6.6) : 28;
      var lab = r.label.length > maxc ? r.label.slice(0, maxc - 1) + '…' : r.label;
      append(svg, [s('text', { x: m.l - 12, y: cy + 4, 'text-anchor': 'end', 'font-size': 12.5, 'font-weight': r.bold ? 650 : null }, lab + (r.mock ? ' [MOCK]' : ''))]);
      if (!c || !c.n) { append(svg, [s('text', { x: m.l + 4, y: cy + 4, 'font-size': 11, fill: '#5a6573' }, r.empty || 'no answers')]); return; }
      var tip = r.label + (r.mock ? ' [MOCK]' : '') + ': ' + pct(c.acc) + ' (' + c.k + '/' + c.n + '), 95% CI ' + pct(c.lo) + '–' + pct(c.hi);
      append(svg, [
        s('rect', { x: m.l, y: cy - rowH / 2, width: pw, height: rowH, class: 'hit', 'data-tip': tip }),
        s('line', { x1: x(c.lo), x2: x(c.hi), y1: cy, y2: cy, stroke: r.color, 'stroke-width': 2, 'pointer-events': 'none' }),
        s('line', { x1: x(c.lo), x2: x(c.lo), y1: cy - 5, y2: cy + 5, stroke: r.color, 'stroke-width': 2, 'pointer-events': 'none' }),
        s('line', { x1: x(c.hi), x2: x(c.hi), y1: cy - 5, y2: cy + 5, stroke: r.color, 'stroke-width': 2, 'pointer-events': 'none' }),
        s('circle', { cx: x(c.acc), cy: cy, r: 6, fill: r.color, stroke: '#fff', 'stroke-width': 2, 'pointer-events': 'none' }),
        s('text', { x: W - m.r + 10, y: cy + 4, 'font-size': 12, 'font-weight': 600, fill: '#121a23' }, pct(c.acc))
      ]);
    });
    return svg;
  }

  function valueTable(cats, ser) {
    return tableOf(['series'].concat(cats.map(function (c) { return c.label; })), ser.map(function (sr) {
      return [h('span', null, h('span', { class: 'sw', style: 'display:inline-block;width:10px;height:10px;margin-right:5px;background:' + sr.color }), sr.label)]
        .concat(cats.map(function (c) { var x = sr.cells[c.key]; return x && x.n ? pct(x.acc) + ' (n=' + x.n + ')' : '—'; }));
    }), cats.map(function (_, i) { return i + 1; }));
  }
  function chartPanel(title, list, svg, note) {
    return h('section', { class: 'panel' },
      h('h3', null, title, anyMock(list) ? mockBadge() : null),
      legend(list), h('div', { class: 'scrollx' }, svg),
      h('p', { class: 'note' }, note || 'Bars/points: accuracy. Whiskers: 95% Wilson score interval. Hover a mark for k/n.'));
  }

  // ------------------------------------------------------------------ matched statistics
  /* Normalised per-operator matched stat for a series. Prefers the harness's metrics.json `matched_traps`
     (not recomputed here); falls back to counts computed from the scored rows at build time. */
  function matchedStat(sr, op) {
    var mm = sr.matched_metrics && sr.matched_metrics[op];
    if (mm && typeof mm === 'object' && typeof mm.n === 'number') {
      var tci = mm.trap_ci95 || [null, null], cci = mm.control_ci95 || [null, null];
      return { src: 'metrics.json', n: mm.n, b: mm.b, c: mm.c, inc: mm.incomplete || 0, p: mm.mcnemar_exact_p,
        trap: { k: mm.trap_ok, n: mm.n, acc: mm.trap_accuracy, lo: tci[0], hi: tci[1] },
        ctl: { k: mm.ctrl_ok, n: mm.n, acc: mm.control_accuracy, lo: cci[0], hi: cci[1] },
        diff: mm.paired_difference_control_minus_trap };
    }
    var cs = sr.summary && sr.summary.matched && sr.summary.matched[op];
    if (!cs) return null;
    return { src: 'computed from scored rows', n: cs.n, b: cs.b, c: cs.c, inc: cs.incomplete, p: cs.p,
      trap: cs.trap, ctl: cs.control, diff: cs.diff };
  }

  // ------------------------------------------------------------------ routing / tabs
  /* Evidence tiers (methodology section 11b.3): confirmatory (pre-registered H1-H4), supplementary (audit-driven
     Directional Shortcut Challenge, section 14) and exploratory (shortcut baselines, per-operator and attribution
     breakdowns). The tier of every view is shown above it; tiers are never pooled. */
  var F = D.findings || null;
  var CH = D.challenge || null, BL = D.baselines || null, ME = D.methodology || null;
  var CSER = CH ? (CH.series || []) : [];
  CSER.forEach(function (x, i) { x.color = PALETTE[i % PALETTE.length]; });
  var CTASK = {};
  if (CH) CH.tasks.forEach(function (t) { CTASK[t.id] = t; });
  var TIERS = {
    confirmatory: { label: 'Confirmatory · pre-registered', short: 'Confirmatory',
      desc: 'H1–H4, their tests and verdict rules were fixed before any test-split answer was examined. Only this tier carries verdicts.',
      refs: [['3', '§3 hypotheses'], ['12', '§12 freeze record']] },
    supplementary: { label: 'Supplementary · audit-driven', short: 'Supplementary',
      desc: 'Added after an adversarial audit: the Directional Shortcut Challenge, a separate dataset whose protocol was committed before any model request on it. Never pooled with H1–H4.',
      refs: [['11b.3', '§11b.3 item 5'], ['14', '§14 protocol']] },
    exploratory: { label: 'Exploratory', short: 'Exploratory',
      desc: 'Descriptive only, no verdicts: deterministic shortcut baselines (dataset properties, not model results), per-operator breakdowns and misreading attribution.',
      refs: [['11b.3', '§11b.3 items 1–3'], ['4', '§4'], ['8', '§8']] }
  };
  var TAB_TIER = { tasks: 'confirmatory', matched: 'confirmatory', pairs: 'confirmatory', results: 'confirmatory',
    challenge: 'supplementary', baselines: 'exploratory', failures: 'exploratory', failcases: 'exploratory' };
  var TABS = [['overview', 'Overview'], ['tasks', 'Tasks', TASKS.length, TIERS.confirmatory.label], ['matched', 'Matched traps', MG.length], ['pairs', 'Counterfactuals', (D.pairs || []).length],
    ['results', 'Results', SERIES.length]];
  if (F) TABS.push(['findings', 'Findings']);
  if (CH) TABS.push(['challenge', 'Directional challenge', CH.tasks.length, TIERS.supplementary.label]);
  if (BL) TABS.push(['baselines', 'Shortcut baselines', undefined, TIERS.exploratory.label]);
  TABS.push(['failures', 'Failures', undefined, BL ? undefined : TIERS.exploratory.label], ['failcases', 'Failure cases'], ['repro', 'Reproducibility', undefined, 'Provenance'], ['evidence', 'Evidence']);
  if (ME) TABS.push(['method', 'Methodology']);
  function emptyF() { return { family: '', level: '', trap: '', pair: '', mrole: '', mop: '', status: '', q: '', series: '', outcome: '' }; }
  var state = { tab: 'overview', task: null, pair: null, group: null, cmp: 'side', swipe: 50, diffOpacity: 100,
    f: emptyF(),
    m: { op: '', series: '', outcome: '' },
    pf: { kind: '', mutation: '', series: SERIES.length ? SERIES[0].id : '', outcome: '' },
    fail: { series: SERIES.length ? SERIES[0].id : '', group: 'family', nonok: true, family: '', level: '', trap: '', status: '' },
    ch: { sub: 'images', img: null, task: null, pair: null },
    cpf: { kind: '', mutation: '', series: CSER.length ? CSER[0].id : '', outcome: '' },
    fc: { cat: '', ds: '' },
    msec: null, ev: null, rsec: null };

  function parseHash() {
    var hsh = decodeURIComponent(location.hash.replace(/^#/, ''));
    var parts = hsh.split('/');
    var tab = TABS.some(function (t) { return t[0] === parts[0]; }) ? parts[0] : 'overview';
    state.tab = tab;
    var prev = [state.task, state.pair, state.group, state.ch.img, state.ch.pair];
    if (tab === 'tasks' && parts[1]) state.task = parts[1];
    if (tab === 'pairs' && parts[1]) state.pair = parts.slice(1).join('/');
    if (tab === 'matched' && parts[1]) state.group = parts[1];
    if (tab === 'challenge') {
      state.ch.sub = ['images', 'pairs', 'gate'].indexOf(parts[1]) >= 0 ? parts[1] : 'images';
      if (state.ch.sub === 'images' && parts[2]) state.ch.img = parts[2];
      if (state.ch.sub === 'pairs' && parts[2]) state.ch.pair = parts.slice(2).join('/');
    }
    state.msec = tab === 'method' && parts[1] ? parts.slice(1).join('/') : null;
    state.ev = tab === 'evidence' && parts[1] ? parts.slice(1).join('/') : null;
    state.rsec = tab === 'repro' && parts[1] ? parts[1] : null;
    if (prev[0] !== state.task) delete VIEWS.task;
    if (prev[1] !== state.pair) delete VIEWS.pair;
    if (prev[2] !== state.group) delete VIEWS.matched;
    if (prev[3] !== state.ch.img) { delete VIEWS.cimg; state.ch.task = null; }
    if (prev[4] !== state.ch.pair) delete VIEWS.cpair;
  }
  function go(hash) { if (location.hash === '#' + hash) render(); else location.hash = hash; }

  var nav = document.getElementById('tabs');
  TABS.forEach(function (t, i) {
    if (t[3]) nav.appendChild(h('div', { class: 'navgroup' + Object.keys(TIERS).filter(function (k) { return TIERS[k].label === t[3]; }).map(function (k) { return ' ng-' + k; }).join(''), 'aria-hidden': 'true' }, t[3]));
    var b = h('button', { type: 'button', id: 'tab-' + t[0], onclick: function () { go(t[0]); } }, t[1],
      t[2] !== undefined && t[2] > 0 ? h('span', { class: 'count', 'aria-label': '(' + t[2] + ')' }, t[2]) : null);
    b.addEventListener('keydown', function (e) {
      var d = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
      if (!d) return;
      e.preventDefault();
      var j = (i + d + TABS.length) % TABS.length;
      document.getElementById('tab-' + TABS[j][0]).focus();
      go(TABS[j][0]);
    });
    nav.appendChild(b);
  });

  var ctx = document.getElementById('ctx');
  if (ctx) {
    var dsn = D.dataset || {};
    var cell = function (k, v, cls, title) { return h('div', { class: cls || null, title: title || null }, h('dt', null, k), h('dd', null, v)); };
    var allSer = SERIES.concat(CSER), nMock = allSer.filter(function (x) { return x.mock; }).length, nReal = allSer.length - nMock;
    append(ctx, [dsn.name ? cell('Dataset', dsn.name) : null, dsn.split ? cell('Split', dsn.split) : null,
      dsn.generator_version ? cell('Generator', dsn.generator_version) : null,
      dsn.git_sha ? cell('Data commit', h('span', { class: 'mono' }, short(dsn.git_sha).slice(0, 8)), null, 'git commit ' + dsn.git_sha) : null,
      cell('Model runs', nReal + ' real' + (nMock ? ' · ' + nMock + ' mock' : ''), nMock ? 'mockcell' : null, 'model series in this build, benchmark and directional challenge together'),
      cell('View', 'Judge · contains references', 'judge', 'This private view contains verified reference answers. Never share it with a model under test.')]);
  }

  if (D.any_mock) {
    var mb = document.getElementById('mockbanner');
    mb.hidden = false;
    append(mb, [h('div', null, 'This report includes MOCK runs (' + SERIES.filter(function (x) { return x.mock; }).map(function (x) { return x.label; }).concat(CSER.filter(function (x) { return x.mock; }).map(function (x) { return x.label + ' on the directional challenge'; })).join(', ') +
      '). Their numbers come from a scripted mock provider used to test the pipeline — infrastructure test, not model performance.')]);
  }

  function render() {
    parseHash();
    TABS.forEach(function (t) {
      var b = document.getElementById('tab-' + t[0]);
      if (t[0] === state.tab) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
    var ae = document.activeElement;
    var refocusRow = ae && ae.getAttribute && ae.getAttribute('data-id');
    var scrolls = Array.prototype.map.call(main.querySelectorAll('.tablewrap, .keepscroll'), function (el) { return el.scrollTop; });
    var sameTab = main.getAttribute('data-tab') === state.tab;
    if (!sameTab && main.hasAttribute('data-tab')) window.scrollTo(0, 0);
    if (!sameTab) { var cb = document.getElementById('tab-' + state.tab); if (cb && cb.scrollIntoView && nav.scrollWidth > nav.clientWidth) cb.scrollIntoView({ block: 'nearest', inline: 'center' }); }
    LIVE = [];
    main.innerHTML = '';
    main.setAttribute('data-tab', state.tab);
    var view = { overview: viewOverview, matched: viewMatched, tasks: viewTasks, pairs: viewPairs, results: viewResults, failures: viewFailures, failcases: viewFailCases, findings: viewFindings, repro: viewRepro, evidence: viewEvidence,
      challenge: viewChallenge, baselines: viewBaselines, method: viewMethod }[state.tab];
    append(main, [TAB_TIER[state.tab] ? tierLine(TAB_TIER[state.tab]) : null, view()]);
    if (state.tab === 'method' && state.msec) { var se = document.getElementById('msec-' + state.msec); if (se && se.scrollIntoView) se.scrollIntoView({ block: 'start' }); }
    var anchorId = state.tab === 'evidence' && state.ev ? 'ev-' + state.ev : state.tab === 'repro' && state.rsec ? 'rp-' + state.rsec : null;
    if (anchorId) { var ae2 = document.getElementById(anchorId); if (ae2 && ae2.scrollIntoView) ae2.scrollIntoView({ block: 'start' }); }
    if (sameTab) {
      Array.prototype.forEach.call(main.querySelectorAll('.tablewrap, .keepscroll'), function (el, i) { if (scrolls[i] !== undefined) el.scrollTop = scrolls[i]; });
    }
    if (refocusRow) {
      var row = main.querySelector('[data-id="' + refocusRow.replace(/"/g, '') + '"]');
      if (row) row.focus({ preventScroll: true });
    }
  }
  window.addEventListener('hashchange', render);

  // ------------------------------------------------------------------ overview
  function findingsCallout() {
    if (!REAL.length) {
      var mocks = SERIES.filter(function (x) { return x.mock; });
      return h('section', { class: 'callout pending', 'aria-labelledby': 'findings-h' },
        h('h3', { id: 'findings-h' }, h('span', { class: 'status-dot', 'aria-hidden': 'true' }), 'Model findings: ' + PENDING),
        h('p', null, 'No real model runs are included in this build, so there are no model results to report yet. Every number on this page describes the benchmark itself: its tasks, verified references, matched trap–control design and validation.'),
        mocks.length ? h('p', null, mocks.length + ' MOCK series ', mockTag(), ' are loaded only to exercise the evaluation pipeline end to end. They are not model performance and are never summarised as findings.') : null,
        h('p', { class: 'small muted' }, 'Add real runs with ', h('span', { class: 'mono' }, 'visuforge report build --run RUN_DIR'), '.'));
    }
    var rows = REAL.map(function (sr) {
      var o = sr.summary.overall;
      var ops = [POOLED].concat(OPS).map(function (op) {
        var st = matchedStat(sr, op);
        var name = op === POOLED ? 'pooled (confirmatory)' : pretty(op) + ' (exploratory)';
        var line = st && st.n ? h('span', { class: 'small' }, name + ': ' + signedPts(st.diff) + ' (p ' + pval(st.p) + ', n=' + st.n + ')') : h('span', { class: 'small na' }, name + ': no complete pairs');
        return op === POOLED ? h('b', null, line) : line;
      });
      return [seriesName(sr), o.n, pct(o.acc) + ' [' + pct(o.lo) + ', ' + pct(o.hi) + ']', h('div', null, ops.map(function (x) { return h('div', null, x); }))];
    });
    return h('section', { class: 'callout', 'aria-labelledby': 'findings-h' },
      h('h3', { id: 'findings-h' }, h('span', { class: 'status-dot ok', 'aria-hidden': 'true' }), 'Model findings (' + REAL.length + ' real series)'),
      h('div', { class: 'scrollx' }, tableOf(['series', 'tasks', 'accuracy (95% CI)', 'matched trap effect: control − trap accuracy (McNemar p)'], rows, [1, 2])),
      h('p', { class: 'small muted' }, 'Positive values mean the model is less accurate on the trap member of within-scene matched pairs. See Matched traps for per-group detail.'));
  }

  // Pre-registered H1-H4 (docs/methodology.md section 3), shown exactly as `visuforge eval hypotheses` wrote them.
  function hypothesesPanel() {
    var HY = D.hypotheses || [];
    if (!HY.length) return null;
    return panel(null, HY.map(function (e) {
      var c = e.content || {}, hs = c.hypotheses || {};
      var rows = Object.keys(hs).sort().map(function (k) {
        var v = hs[k];
        var conf = v.role === 'confirmatory';
        var verdictCell = e.mock ? h('span', { class: 'na' }, 'no verdict (MOCK)') : !conf ? h('span', { class: 'na', title: v.min_sample || '' }, v.p === null || v.p === undefined ? 'not tested (minimum sample not met)' : 'exploratory only (minimum sample not met)')
          : h('span', { class: v.supported ? 'ok' : 'muted' }, v.supported ? 'supported' : 'not supported');
        return [h('b', null, k), h('span', { class: 'small' }, v.role || '—'), signedPts(v.estimate),
          v.ci95 ? '[' + signedPts(v.ci95[0]) + ', ' + signedPts(v.ci95[1]) + ']' : '—', pval(v.p), pval(v.p_holm), verdictCell];
      });
      return h('div', null,
        h('p', { class: 'small' }, h('span', { class: 'mono' }, e.name), e.mock ? mockBadge() : null),
        h('div', { class: 'scrollx' }, tableOf(['', 'role', 'estimate', '95% CI', 'p', 'p (Holm)', 'verdict'], rows, [2, 3, 4, 5])),
        h('p', { class: 'small muted' }, c.decision_rule || ''));
    }).concat([h('p', { class: 'note' }, 'A hypothesis that misses its pre-registered minimum sample is shown as exploratory or not tested: it gets no confirmatory verdict and is never extrapolated.')]));
  }

  function hbars(items, total) {
    var max = Math.max.apply(null, items.map(function (x) { return x[1]; }).concat([1]));
    return h('div', { class: 'hbar' }, items.map(function (x) {
      return [h('span', null, x[0]), h('div', { class: 'track', role: 'img', 'aria-label': x[1] + (total ? ' of ' + total : '') },
        h('div', { class: 'fill', style: 'width:' + (100 * x[1] / max).toFixed(1) + '%' })), h('span', { class: 'num' }, x[1])];
    }));
  }

  function specimen() {
    // One matched trap task, deterministic (first group): the most characteristic object in the benchmark.
    var g = MG[0], t = g ? TASK[g.trap] : TASKS.filter(function (x) { return x.traps.length && x.val.status === 'accepted'; })[0];
    if (!t) return null;
    var op = g ? g.operator : t.traps[0];
    if (!OV.seeded) {  // first visit only: switch on the overlay that shows this trap; the reader's toggles win afterwards
      OV.seeded = true;
      if (op === 'crossing_as_junction') OV.cross = true;
      if (op === 'ignore_state') OV.block = true;
    }
    var mis = t.mis ? t.mis[op] : undefined;
    return h('section', { class: 'panel specimen' },
      h('h3', null, 'A trap task, up close'),
      inspector({ key: 'specimen', src: t.img, alt: 'Diagram for task ' + t.id, scene: t.scene, marks: taskMarks(t), focusLabel: 'Question entities', noHint: true }),
      h('div', { class: 'question' }, t.q),
      kv([['Verified reference', h('b', { class: 'answer' }, fmtAns(t.atype, t.ref))],
        mis !== undefined ? ['If ' + (OP_SHORT[op] || pretty(op)).toLowerCase(), h('span', { class: 'answer bad' }, fmtAns(t.atype, mis))] : null,
        ['Task', h('span', null, h('a', { href: '#tasks/' + t.id, class: 'mono' }, t.id), g ? h('span', null, ' · ', h('a', { href: '#matched/' + g.group_id }, 'matched group')) : null)]]),
      h('p', { class: 'note' }, 'Both answers come from the same scene graph; only the misreading differs. Zoom in to check the drawing yourself.'));
  }



  // ------------------------------------------------------------------ verified findings (D.findings; read from evidence/analysis by the builder)
  /* Every number below comes from D.findings, which the builder copied from evidence/analysis/*.json, the raster-integrity
     JSONs, the mutation-testing note and the provenance logs. Nothing here is typed by hand except wording. */
  function fmtP(p) {
    if (p === null || p === undefined) return '—';
    if (p === 0) return '< 2e-4 (0 of 10,000 bootstrap resamples)';
    return p < 0.001 ? Number(p).toExponential(2) : Number(p).toFixed(4);
  }
  function ciPts(ci) { return ci && ci.length === 2 ? '[' + signedPts(ci[0]) + ', ' + signedPts(ci[1]) + ']' : 'not available'; }
  function ciFrac(ci, d) { return ci && ci.length === 2 ? '[' + Number(ci[0]).toFixed(d || 2) + ', ' + Number(ci[1]).toFixed(d || 2) + ']' : '—'; }
  function frac3(k, n) { return k === null || k === undefined ? '—' : k + '/' + n; }
  var H_EST = { H1: 'accuracy, image minus text-only', H2: 'accuracy, low minus high level band', H3: 'accuracy, control minus trap member', H4: 'identical-answer rate, invariance minus sensitivity pairs' };
  function hcard(x, mock) {
    var marginal = F.alpha && x.p_holm !== null && x.p_holm !== undefined && x.p_holm < F.alpha && x.p_holm >= F.alpha - 0.01;
    var verdictTxt = mock ? 'no verdict (MOCK)' : x.tested === false ? 'not tested' : x.supported ? 'supported' : 'not supported';
    return h('article', { class: 'hcard', 'aria-label': x.id + ': ' + x.title },
      h('header', null, h('b', { class: 'hid' }, x.id), tierChip('confirmatory'),
        h('span', { class: 'verdict ' + (x.supported && !mock ? 'ok' : 'muted') }, verdictTxt, marginal && x.supported ? h('span', { class: 'marg' }, 'marginal') : null)),
      h('h4', null, x.title),
      h('p', { class: 'read' }, x.reading || ''),
      kv([['Estimate', h('span', null, h('b', null, signedPts(x.estimate)), h('span', { class: 'small muted' }, ' ' + (H_EST[x.id] || '')))],
        ['95% CI', h('span', null, ciPts(x.ci95), x.ci_source && x.ci_source !== 'pre-registered test' ? h('span', { class: 'small muted' }, ' ' + x.ci_source) : null)],
        ['p (raw)', fmtP(x.p)], ['p (Holm, 4 tests)', h('b', null, fmtP(x.p_holm))],
        ['n', x.n_desc || (x.n !== null && x.n !== undefined ? String(x.n) : '—')]]),
      x.test ? h('p', { class: 'small muted' }, x.test) : null);
  }
  function hcards() {
    return h('div', { class: 'hcards' }, F.confirmatory.map(function (x) { return hcard(x, F.mock); }));
  }
  function scopeNote() {
    return h('p', { class: 'note' }, F.scope_note, ' ', F.fragility, ' Source: ', evLink(F.source.replace(/^analysis\//, 'analysis/'), F.source) || h('span', { class: 'mono' }, F.source), '.');
  }
  function findingsSummary() {
    if (!F || !F.confirmatory.length) return null;
    return h('section', { class: 'callout', 'aria-labelledby': 'fsum-h' },
      h('h3', { id: 'fsum-h' }, 'Findings summary: H1–H4 (', F.model, F.mock ? mockBadge() : null, ')'),
      F.mock ? h('p', null, 'These numbers come from a mock run and are not model performance.') : null,
      hcards(), scopeNote(),
      h('p', { class: 'small' }, h('a', { href: '#findings' }, 'Supplementary and exploratory analyses'), ' · ', h('a', { href: '#failcases' }, 'Failure cases')));
  }
  function modelStatusPanel() {
    if (!F || !F.models.length) return null;
    return panel('Model status', [h('div', { class: 'scrollx' }, tableOf(['model', 'status', 'rows'], F.models.map(function (m) {
      var st = m.status === 'complete' ? h('span', { class: 'ok' }, 'complete') : m.status === 'mock' ? h('span', null, 'mock ', mockTag()) : m.status === 'deferred' ? h('span', { class: 'pending' }, m.text) : h('span', { class: 'bad' }, m.status);
      var rows = m.status === 'deferred' ? '—' : m.primary + ' primary + ' + m.challenge + ' challenge, ' + (m.primary_ok + m.challenge_ok) + ' of ' + (m.primary + m.challenge) + ' ok';
      return [h('span', { class: 'mono' }, m.model), st, rows];
    }))), h('p', { class: 'note' }, 'Counted from the run manifests and scored rows in this build. A mock series is never reported as a model result.')]);
  }
  function provenancePanel() {
    var p = F && F.provenance;
    if (!p) return null;
    return panel('Analysis provenance', [kv([
      ['Analysis time', p.analysis_time ? h('span', { class: 'mono' }, p.analysis_time) : '—'],
      ['Git commit', p.git ? h('span', { class: 'hash' }, p.git) : '—'],
      ['Frozen tag', p.frozen_tag ? h('span', { class: 'mono' }, p.frozen_tag) : '—'],
      ['Pre-analysis attestation', p.attestation_ots_time ? 'Submitted to OpenTimestamps ' + p.attestation_ots_time + ' (local record); ' + (p.attestation_anchor_time ? 'anchored in Bitcoin later, at ' + p.attestation_anchor_time + ' (earliest block ' + p.attestation_anchor_block + ')' : 'Bitcoin anchoring time not recorded') + (p.attestation_ots_file ? ' (.ots file present)' : '') + '. The proof does not independently establish pre-analysis registration.' : '—'],
      ['R1–R4 reliability fixes', p.r1r4_identical !== null && p.r1r4_identical !== undefined ? h('span', null, h('b', { class: p.r1r4_different ? 'bad' : 'ok' }, p.r1r4_different ? p.r1r4_different + ' DIFFERENT' : 'IDENTICAL'), ' (' + p.r1r4_identical + ' of ' + (p.r1r4_identical + (p.r1r4_different || 0)) + ' scored outputs under frozen and fixed code) ', evLink(p.r1r4_source, 'COMPARE_LOG')) : '—']]),
      h('p', { class: 'note' }, 'Read from ', p.sources.map(function (s, i) { return [i ? ', ' : '', evLink(s, s) || h('span', { class: 'mono' }, s)]; }), ' at build time.')]);
  }

  function supplementaryPanel() {
    var S = F && F.supplementary;
    if (!S) return null;
    var out = [];
    var a = S.h3_without_ignore_direction;
    if (a) out.push(panel('H3 sensitivity: without ignore_direction', [
      kv([['Groups', a.n_groups], ['Control right, trap wrong (b) / trap right, control wrong (c)', a.b_control_right_trap_wrong + ' / ' + a.c_trap_right_control_wrong],
        ['Estimate', h('b', null, signedPts(a.delta3))], ['95% CI (Newcombe paired)', ciPts(a.delta3_ci95_newcombe_paired)], ['p (exact McNemar, raw, unadjusted)', fmtP(a.mcnemar_exact_p_raw)]]),
      S.h3_construct_note ? h('p', { class: 'note' }, S.h3_construct_note) : null]));
    var po = S.h3_per_operator;
    if (po) out.push(panel('H3 per operator', [h('div', { class: 'scrollx' }, tableOf(['operator', 'groups', 'b', 'c', 'estimate', '95% CI (Newcombe)', 'p (raw)'],
      Object.keys(po).sort().map(function (k) { var v = po[k]; return [pretty(k), v.n_groups, v.b_control_right_trap_wrong, v.c_trap_right_control_wrong, signedPts(v.delta3), ciPts(v.delta3_ci95_newcombe_paired), fmtP(v.mcnemar_exact_p_raw)]; }), [1, 2, 3, 4, 5, 6])),
      h('p', { class: 'note' }, 'Per-operator counts are small and unadjusted: descriptive. The pooled H3 effect comes from crossing and state traps; the ignore_direction groups contribute b = c.')]));
    var r = S.h4_reference;
    if (r) out.push(panel('H4: no pair-specific behaviour (simulated reference)', [
      h('p', { class: 'note', style: 'margin-top:0' }, 'Observed Δ4 = ' + signedPts(r.observed_delta4) + '. If the model answered each pair member independently at its own item accuracy, Δ4 would be: '),
      h('div', { class: 'scrollx' }, tableOf(['assumed pair-specific rate q', 'mean simulated Δ4', '95% range of simulated Δ4', 'share of simulations ≥ observed', 'P(Fisher p < 0.05 and positive)'],
        r.simulated.map(function (x) { return ['q = ' + x.q.replace(/^q=/, ''), signedPts(x.mean_delta4_null), ciPts(x['delta4_null_2.5_97.5']), pct(x.share_null_ge_observed), pct(x['P_fisher_p_lt_0.05_and_positive'])]; }), [1, 2, 3, 4])),
      h('p', { class: 'note' }, 'The observed Δ4 is not above what per-item accuracy alone predicts (at the estimated q = ' + num(r.q_hat, 2) + ' from ' + r.q_hat_n_pairs + ' pairs, the simulated mean is ' + signedPts(r.simulated[r.simulated.length - 1].mean_delta4_null) + '). H4 is formally supported but not informative beyond per-item accuracy.')]));
    var c = S.challenge;
    if (c) {
      var s1 = c.s1;
      out.push(panel('Directional Shortcut Challenge: S1 against gated readers and oracles' + (c.mock ? ' (MOCK)' : ''), [
        h('p', { style: 'margin-top:0' }, h('b', null, 'S1 ' + s1.correct + '/' + s1.n), ' direction-sensitive tasks (' + pct(s1.accuracy) + ', Wilson 95% ' + ciFrac(s1.wilson95) + ', one-sided p vs 0.5 = ' + fmtP(s1['p_one_sided_vs_0.5']) + ', ' + (s1.above_chance ? 'above chance' : 'not above chance') + ').'),
        h('div', { class: 'scrollx' }, tableOf(['reader', 'kind', 'correct', 'accuracy'], [[h('b', null, F.model + ' (S1)'), 'model', s1.correct + '/' + s1.n, pct(s1.accuracy)]].concat(c.readers.map(function (x) {
          return [h('span', { class: 'mono' }, x.reader), x.kind === 'oracle' ? 'oracle (not gated)' : x.kind, x.correct + '/' + x.n, pct(x.accuracy)];
        })), [2, 3])),
        h('p', { class: 'note' }, c.caption)]));
      var s2 = c.s2, m = s2.model || {}, ks = Object.keys(m).sort();
      var tot = ks.reduce(function (t, k) { return [t[0] + m[k].both_correct, t[1] + m[k].n_pairs]; }, [0, 0]);
      var rd = s2.readers_both_correct_all_pairs || {};
      out.push(panel('Directional challenge: S2 pairs (both members correct)', [
        h('div', { class: 'scrollx' }, tableOf(['pair type', 'both correct'], ks.map(function (k) { return [PTYPE_LABEL[k] || pretty(k), m[k].both_correct + '/' + m[k].n_pairs]; }).concat([['all pairs', tot[0] + '/' + tot[1]]]), [1], { totalLast: true })),
        Object.keys(rd).length ? h('details', null, h('summary', null, 'Readers on the same pairs'), tableOf(['reader', 'both correct'], Object.keys(rd).sort().map(function (k) { return [h('span', { class: 'mono' }, k), rd[k].both_correct + '/' + rd[k].n_pairs]; }), [1])) : null,
        h('p', { class: 'note' }, 'Supplementary: a separate dataset, never pooled with H1–H4. Full images and gate under ', h('a', { href: '#challenge' }, 'Directional challenge'), '.')]));
    }
    return out;
  }
  function exploratoryPanel() {
    var X = F && F.exploratory;
    if (!X) return null;
    var out = [];
    var pb = X.plant_bootstrap;
    if (pb) {
      var rows = pb.rows.map(function (r) {
        return [h('span', { class: 'mono' }, r.stratum.replace('/', ' ')), r.n_tasks, r.n_plants, pct(r.accuracy), ciFrac(r.ci95_plant_bootstrap.map(function (v) { return 100 * v; }), 1).replace(/\]$/, '] %'), ciFrac(r.ci95_wilson_naive.map(function (v) { return 100 * v; }), 1).replace(/\]$/, '] %')];
      });
      out.push(panel('Plant-cluster bootstrap by family and level', [
        h('p', { class: 'note', style: 'margin-top:0' }, pb.prose + '. Resampling is by plant (' + pb.unit + '), so intervals are wider than the naive Wilson ones where plants contribute several tasks. Strata with few plants (for example bottleneck, 4 plants) are not interpretable.'),
        h('div', { class: 'scrollx' }, tableOf(['stratum', 'tasks', 'plants', 'accuracy', '95% CI (plant bootstrap)', '95% CI (naive Wilson)'], rows, [1, 2, 3])),
        h('p', { class: 'small muted' }, pb.method)]));
    }
    var h2 = X.h2_singles_only;
    if (h2) out.push(panel('H2 on single-scene tasks only', [
      kv([['Estimate', h('b', null, signedPts(h2.estimate))], ['95% CI', ciPts(h2.ci95)], ['p (raw)', fmtP(h2.p)],
        ['n by band', 'low ' + (h2.n_terminal_by_band || {}).low + ', high ' + (h2.n_terminal_by_band || {}).high]]),
      h('p', { class: 'note' }, 'Sensitivity analysis excluding paired-scene tasks. ' + (h2.role || ''))]));
    var cl = X.count_legend;
    if (cl) out.push(panel('Count questions and the legend', [
      cl.total ? h('p', { style: 'margin-top:0' }, cl.total.wrong_ok_parsed + ' wrong parsed count answers of ' + cl.total.n + ' count tasks: ' + cl.total.wrong_eq_ref_plus_1 + ' equal reference + 1, ' + cl.total.wrong_eq_ref_minus_1 + ' equal reference − 1.') : null,
      cl.interpretation ? h('p', { class: 'note' }, cl.interpretation) : null,
      cl.per_target ? h('div', { class: 'scrollx' }, tableOf(['counted class', 'tasks', 'wrong', 'reference + 1', 'reference − 1'], Object.keys(cl.per_target).sort().map(function (k) { var v = cl.per_target[k]; return [pretty(k), v.n, v.wrong, v.wrong_eq_ref_plus_1, v.wrong_eq_ref_minus_1]; }), [1, 2, 3, 4])) : null,
      h('p', { class: 'note' }, 'Scope: ' + (F.supplementary && F.supplementary.challenge && F.supplementary.challenge.by_family && F.supplementary.challenge.by_family.count ? 'the legend-scoped count tasks of the challenge set are reported separately (' + F.supplementary.challenge.by_family.count.correct + '/' + F.supplementary.challenge.by_family.count.n + ' correct). ' : '') + 'Exploratory: no verdict.')]));
    return out;
  }

  function viewFindings() {
    if (!F) return h('div', null, pageHead('Findings', 'No verified findings in this build.'), h('div', { class: 'panel empty' }, 'Pass --evidence evidence (with evidence/analysis/*.hypotheses.json) to include the verified analysis.'));
    var out = [pageHead('Findings', 'Verified results for ' + F.model + ' on the test split, shown by evidence tier. Each tier is analysed separately and never pooled with another.')];
    out.push(h('h3', { class: 'section-title' }, tierChip('confirmatory'), ' Pre-registered H1–H4'), hcards(), scopeNote());
    var sup = supplementaryPanel();
    if (sup && sup.length) out.push(h('h3', { class: 'section-title' }, tierChip('supplementary'), ' Audit-driven analyses'), h('p', { class: 'note' }, 'Added after the adversarial audit, with definitions fixed before results were examined. No Holm adjustment, no verdicts.'), sup);
    var xp = exploratoryPanel();
    if (xp && xp.length) out.push(h('h3', { class: 'section-title' }, tierChip('exploratory'), ' Descriptive breakdowns'), xp);
    if (F.figures && F.figures.length) out.push(h('h3', { class: 'section-title' }, 'Figures (from the analysis outputs)'), h('div', { class: 'figgrid' }, F.figures.map(function (f) {
      return h('figure', null, h('a', { href: f.image }, h('img', { src: f.image, alt: pretty(f.name.replace(/^fig_/, '')) + ' (figure from evidence/analysis/figures)', loading: 'lazy' })), h('figcaption', { class: 'small muted' }, pretty(f.name)));
    })));
    out.push(h('h3', { class: 'section-title' }, 'Model status and provenance'), h('div', { class: 'grid2' }, modelStatusPanel(), provenancePanel()));
    return h('div', null, out);
  }

  // Failure cases (evidence/analysis/failure_cases.json; shown only when the file exists)
  function viewFailCases() {
    var fc = F && F.failure_cases;
    var head = pageHead('Failure cases', 'Selected wrong answers of ' + (F ? F.model : 'the evaluated model') + ', with the reference, the parsed answer and why the model plausibly erred.');
    if (!fc || !fc.available) {
      return h('div', null, head, h('div', { class: 'panel empty', role: 'status' }, h('b', null, 'Not yet available. '), (fc && fc.reason) || 'evidence/analysis/failure_cases.json is not part of this build.',
        ' Rebuild with ', h('span', { class: 'mono' }, 'scripts/build_dashboard.sh'), ' once it has been produced.'));
    }
    var cc = fc.category_counts || {}, defs = fc.category_definitions || {};
    var dsKeys = Object.keys(cc).filter(function (k) { return cc[k] && typeof cc[k] === 'object'; }).sort();
    var flat = !dsKeys.length && Object.keys(cc).length;
    var cats = uniq(flat ? Object.keys(cc) : [].concat.apply([], dsKeys.map(function (k) { return Object.keys(cc[k]); })));
    cats.sort(function (a, b) { var ta = dsKeys.reduce(function (t, k) { return t + (cc[k][a] || 0); }, flat ? cc[a] || 0 : 0), tb = dsKeys.reduce(function (t, k) { return t + (cc[k][b] || 0); }, flat ? cc[b] || 0 : 0); return tb - ta || (a < b ? -1 : 1); });
    var fl = state.fc;
    var shown = fc.examples.filter(function (e) { return (!fl.cat || e.category === fl.cat) && (!fl.ds || e.dataset === fl.ds); });
    var dsOpts = uniq(fc.examples.map(function (e) { return e.dataset; }).filter(Boolean)).sort();
    var out = [head];
    if (fc.role) out.push(h('p', { class: 'note' }, fc.role));
    if (fc.selection_rule) out.push(h('details', { class: 'note' }, h('summary', null, 'Selection rule'), h('p', null, fc.selection_rule)));
    if (cats.length) out.push(panel('Error categories (all errors, not only the examples)', [h('div', { class: 'scrollx' }, tableOf(['category', 'tier', 'definition'].concat(flat ? ['errors'] : dsKeys.map(pretty)),
      cats.map(function (k) { var d = defs[k] || {}; return [pretty(k), d.tier || '—', h('span', { class: 'small' }, d.definition || '—')].concat(flat ? [cc[k]] : dsKeys.map(function (dk) { return cc[dk][k] || 0; })); }), flat ? [3] : dsKeys.map(function (_, i) { return 3 + i; }))),
      h('p', { class: 'note' }, 'Categories are behavioural (“consistent with”), assigned mechanically by priority; they are not a claim about the model\u2019s internal mechanism.')]));
    out.push(h('div', { class: 'filters' },
      select('Dataset', [['', 'all']].concat(dsOpts.map(function (k) { return [k, pretty(k)]; })), fl.ds, function (v) { fl.ds = v; render(); }),
      select('Category', [['', 'all (' + fc.examples.length + ' examples)']].concat(cats.map(function (k) { return [k, pretty(k)]; })), fl.cat, function (v) { fl.cat = v; render(); })));
    if (!shown.length) out.push(h('div', { class: 'panel empty' }, 'No examples in this category.'));
    out.push(h('div', { class: 'fgrid' }, shown.map(function (e) {
      var known = TASK[e.task_id] && (!e.dataset || e.dataset === 'benchmark');
      return h('article', { class: 'fcase', 'aria-label': 'Failure case ' + e.task_id },
        e.image ? h('a', { href: e.image, class: 'fimg' }, h('img', { src: e.image, alt: 'Diagram for task ' + e.task_id + (e.visual_note ? ': ' + e.visual_note : ''), loading: 'lazy' })) : h('div', { class: 'fimg noimg muted small' }, 'image not available'),
        h('div', { class: 'fbody' },
          h('p', { class: 'fmeta' }, h('span', { class: 'mono' }, e.task_id), e.dataset ? h('span', { class: 'tag' }, e.dataset) : null, e.family ? h('span', { class: 'tag' }, e.family + (e.level !== undefined && e.level !== null ? ' L' + e.level : '')) : null,
            e.category ? h('span', { class: 'tag trap' }, pretty(e.category)) : null, (e.trap_tags || []).map(trapTag)),
          e.question ? h('p', { class: 'question' }, e.question) : null,
          kv([['Reference', e.reference !== undefined ? h('b', { class: 'answer' }, fmtAns(null, e.reference)) : '—'],
            ['Model final line', e.raw_final_line ? h('span', { class: 'mono small' }, e.raw_final_line) : '—'],
            ['Parsed', e.parsed !== undefined && e.parsed !== null ? h('span', { class: 'answer bad' }, fmtAns(null, e.parsed)) : '—'],
            e.correct !== undefined && e.correct !== null ? ['Correct', e.correct ? 'yes' : 'no'] : null,
            e.category_tier ? ['Category tier', e.category_tier] : null,
            Array.isArray(e.categories_consistent) && e.categories_consistent.length ? ['Also consistent with', e.categories_consistent.map(pretty).join(', ')] : null,
            e.categories_consistent === false ? ['Category check', h('span', { class: 'bad' }, 'categories inconsistent')] : null,
            e.solver_b_answer !== undefined && e.solver_b_answer !== null ? ['Solver B check', h('span', { class: 'small' }, fmtAns(null, e.solver_b_answer) + (e.solver_a_b_agree === true ? ' (agrees with reference)' : e.solver_a_b_agree === false ? ' (DISAGREES with reference)' : ''))] : null,
            e.selection_reasons && e.selection_reasons.length ? ['Selected by', h('span', { class: 'small' }, e.selection_reasons.join('; '))] : null]),
          e.visual_note ? h('p', { class: 'small' }, h('b', null, 'Visual note. '), e.visual_note) : null,
          h('p', { class: 'small' }, known ? h('a', { href: '#tasks/' + e.task_id }, 'open in task explorer') : null,
            e.counterpart_task_id ? [known ? ' · ' : '', TASK[e.counterpart_task_id] ? h('a', { href: '#tasks/' + e.counterpart_task_id }, 'counterpart ' + e.counterpart_task_id) : 'counterpart ' + e.counterpart_task_id, e.counterpart_relation ? ' (' + e.counterpart_relation + ')' : ''] : null)));
    })));
    if (fc.all_errors.length) out.push(h('details', { class: 'panel' }, h('summary', null, 'All errors (' + fc.all_errors.length + ')'), h('div', { class: 'scrollx' }, tableOf(['task', 'family', 'level', 'category', 'reference', 'parsed'],
      fc.all_errors.map(function (e) { return [h('span', { class: 'mono' }, e.task_id), e.family || '—', e.level !== undefined && e.level !== null ? e.level : '—', e.category ? pretty(e.category) : '—', e.reference !== undefined ? fmtAns(null, e.reference) : '—', e.parsed !== undefined && e.parsed !== null ? fmtAns(null, e.parsed) : '—']; })))));
    return h('div', null, out);
  }

  // Validation: four different kinds of check, kept apart
  function validationKinds() {
    var Vd = F && F.validation;
    var sa = (D.dataset.validation || {}).solver_agreement || {};
    var fm = Vd && Vd.dataset_faults, rs = Vd && Vd.raster || [], mu = Vd && Vd.mutation, ru = Vd && Vd.rust || V.rust;
    var rTot = rs.reduce(function (t, r) { return [t[0] + r.injected, t[1] + r.detected, t[2] + (r.clean_images || 0), t[3] + (r.clean_flagged || 0)]; }, [0, 0, 0, 0]);
    var kinds = [
      ['(a) Dataset fault injection', 'Known defects (wrong references, broken scene files, inconsistent labels) are injected into copies of the dataset; the dataset validator must flag each.', fm ? fm.detected + ' / ' + fm.total + ' detected' : 'no fault_matrix.json in this build', fm && fm.source],
      ['(b) PNG fault injection', 'Defects are drawn into the rendered PNG only (flipped arrows, removed pipes, changed digits). The raster check re-renders from the scene and must flag each. Not a universal guarantee: one dev fault was missed.', rs.length ? rTot[1] + ' / ' + rTot[0] + ' detected; ' + rTot[3] + ' / ' + rTot[2] + ' clean images flagged' : 'no raster_integrity_*.json in this build', 'raster_integrity.md'],
      ['(c) Solver mutation testing', 'Software mutants of the answer engines (Solver A and Solver B code) must make the solver tests fail. This tests our code, not the benchmark data.', mu ? mu.score_pct.toFixed(1) + '% (' + (mu.killed + mu.timeout) + ' of ' + mu.mutants + ' mutants killed or timed out, ' + mu.survived + ' survivors, all equivalent; ' + mu.tool + ')' : 'no mutation_testing_solvers.md in this build', mu && mu.source],
      ['(d) Independent reference verification', 'Every reference answer is re-derived by a separate implementation: Solver B rebuilds the graph from the SVG, and the Rust verifier works from files. Agreement, not mutation.', (sa.checked ? 'Solver A vs B ' + sa.agree + ' / ' + sa.checked : 'Solver A vs B not recorded') + (ru ? '; Rust ' + ru.agree + ' / ' + ru.tasks : ''), ru && ru.source]];
    var rows = kinds.map(function (k) { return [h('b', null, k[0]), k[1], h('span', null, k[2], k[3] ? [' · ', evLink(k[3], k[3]) || h('span', { class: 'mono small' }, k[3])] : null)]; });
    var out = [panel('Four kinds of validation, kept apart', [h('div', { class: 'scrollx' }, tableOf(['kind', 'what it tests', 'result'], rows)),
      h('p', { class: 'note' }, 'These answer different questions and are never summed. None of them is a human audit of whether a question is well posed.')], { class: 'panel', id: 'rp-kinds' })];
    if (rs.length) {
      out.push(panel('Raster integrity: PNG-only injected faults', [h('div', { class: 'scrollx' }, tableOf(['dataset', 'injected', 'detected', 'missed', 'clean images flagged', 'labels checked'],
        rs.map(function (r) { return [h('span', { class: 'mono' }, r.dataset), r.injected, r.detected, r.missed.length ? h('span', { class: 'bad' }, r.missed.length + ': ' + r.missed.join('; ')) : '0', frac3(r.clean_flagged, r.clean_images), r.labels_checked !== null && r.labels_checked !== undefined ? num(r.labels_checked) : '—']; })
          .concat([['total', rTot[0], rTot[1], rs.reduce(function (t, r) { return t + r.missed.length; }, 0), rTot[3] + '/' + rTot[2], '']]), [1, 2, 3, 5], { totalLast: true })),
        h('p', { class: 'note' }, 'The one miss is a 40 px stub drawn on top of an existing collinear pipe: it thickens that pipe by about half a pixel and changes nothing a viewer could read, but it still counts as a miss. Detection of injected faults is not a guarantee that every possible rendering defect is caught. Per-fault counts are in each JSON under fault_matrix.by_fault.')]));
    }
    return out;
  }

  // ------------------------------------------------------------------ research story (guided path on the Overview)
  /* Nine numbered steps in the order the argument runs. Every number is read from the build inputs (dataset,
     evidence files, baselines JSON, challenge gate, runs); a missing input says so instead of showing a number. */
  var V = D.verification || {};
  var CUTOFF = D.analysis_cutoff || 'the pre-registered';
  function frac2(a, b) { return a + '/' + b; }
  function stepState(kind) {
    var L = { done: ['done', 'ok'], pending: ['pending', 'pend'], absent: ['not in this build', 'na'], mock: ['pending · mock loaded', 'pend'] }[kind];
    return h('span', { class: 'stepstate ' + L[1] }, L[0]);
  }
  function links(list) {
    return h('p', { class: 'steplinks small' }, list.filter(Boolean).map(function (l, i) { return [i ? ' · ' : '', l]; }));
  }
  function lnk(href, text) { return h('a', { href: href }, text); }
  function evLink(name, text) {
    return (D.evidence || []).some(function (e) { return e.name === name; }) ? lnk('#evidence/' + name, text) : null;
  }
  function bestGated(g) {
    var best = null;
    g.readers.forEach(function (r) { var c = g.direction_sensitive[r.id]; if (r.gated && c && c.n && (!best || c.acc > best.c.acc)) best = { id: r.id, c: c }; });
    return best;
  }
  function storyPanel() {
    var ds = D.dataset, c = ds.counts || {}, comp = ds.computed || {}, val = ds.validation || {}, sa = val.solver_agreement || {};
    var vs = val.summary && val.summary.content;
    var nChecks = vs && vs.checks_run ? Object.keys(vs.checks_run).reduce(function (a, k) { return a + vs.checks_run[k]; }, 0) : null;
    var q = (val.quarantined || []).length;
    var steps = [];

    // 1. generation + validation
    steps.push({ t: 'Generate the benchmark and validate it', st: vs ? (vs.ok ? 'done' : 'pending') : 'done',
      p: [(comp.accepted || 0) + ' accepted tasks on ' + num(c.scenes) + ' rendered scenes, ' + q + ' quarantined. ',
        vs ? h('span', null, 'Dataset validator re-checked everything from the files: ', h('b', { class: vs.ok ? 'ok' : 'bad' }, vs.ok ? 'passed' : 'FAILED'), ', ' + num(vs.n_issues) + ' issues' + (nChecks ? ' in ' + nChecks + ' checks' : '') + '.')
          : h('span', { class: 'muted' }, 'No validator summary in this build (pass --evidence).')],
      l: [lnk('#tasks', 'Tasks'), lnk('#repro', 'Reproducibility')] });

    // 2. independent cross-language verification
    var rb = V.rust, rc = V.rust_challenge, csa = CH && CH.solver_agreement;
    steps.push({ t: 'Verify every answer independently, in two languages', st: sa.checked && sa.agree === sa.checked && rb && rb.agree === rb.tasks ? 'done' : (sa.checked ? 'pending' : 'absent'),
      p: [h('span', null, 'Python Solver A (scene graph) vs Solver B (graph rebuilt from the drawn SVG only): ', h('b', null, sa.checked ? frac2(sa.agree, sa.checked) : '—'), '. '),
        h('span', null, 'Rust verifier (separate implementation): ', rb ? h('b', null, frac2(rb.agree, rb.tasks)) : h('span', { class: 'muted' }, 'no evidence file in this build'),
          rb ? ' (' + num(rb.disagree) + ' disagree, ' + num(rb.undefined) + ' undefined, ' + num(rb.errors) + ' errors)' : '', '. '),
        CH ? h('span', null, 'Directional challenge: A/B ', h('b', null, csa && csa.checked ? frac2(csa.agree, csa.checked) : '—'), ', Rust ', rc ? h('b', null, frac2(rc.agree, rc.tasks)) : h('span', { class: 'muted' }, '—'), '. ') : null,
        V.faults ? h('span', null, 'Injected dataset faults detected: ', h('b', null, frac2(V.faults.detected, V.faults.total)), '.') : null],
      l: [evLink('rust_verify_summary.json', 'Rust evidence'), evLink('challenge_direction/rust_verify.json', 'challenge Rust evidence'), evLink('fault_matrix.json', 'fault matrix'), lnk('#evidence', 'All evidence')] });

    // 3. counterfactual reasoning
    var pk = comp.pairs_by_kind || {}, nP = (D.pairs || []).length;
    var mgc = comp.matched_groups || {}, nMG = Object.keys(mgc).reduce(function (a, k) { return a + mgc[k]; }, 0);
    steps.push({ t: 'Test reasoning with counterfactual pairs and matched traps', st: nP || nMG ? 'done' : 'absent',
      p: [nP + ' image pairs that differ in one drawn element: ' + Object.keys(pk).sort().map(function (k) { return pk[k] + ' ' + k + (k === 'sensitivity' ? ' (answer must change)' : k === 'invariance' ? ' (answer must not change)' : ''); }).join(', ') + '. ',
        nMG + ' within-scene trap–control groups, where a named misreading gives a specific wrong answer.'],
      l: [lnk('#pairs', 'Counterfactuals'), lnk('#matched', 'Matched traps')] });

    // 4 + 5. shortcut discovery and baselines (exploratory, dataset properties)
    var M = BL && BL.matched, lpM = M && M.subsets.ignore_direction && M.subsets.ignore_direction.layout_prior;
    var gf = BL && BL.tables && BL.tables.overall && BL.tables.overall['graph families'];
    var rp = BL && BL.pairs && BL.pairs['sensitivity/reverse_pipe'] && BL.pairs['sensitivity/reverse_pipe'].layout_prior;
    var c1 = D.limitations ? [].concat.apply([], D.limitations.sections.map(function (x) { return x.items; })).filter(function (x) { return x.id === 'C1'; })[0] : null;
    steps.push({ t: 'Discover a directional layout shortcut in our own benchmark', st: BL ? 'done' : 'absent',
      p: BL ? ['An adversarial audit' + (c1 ? ' (finding C1, ' + c1.status + ')' : '') + ' found that almost every pipe runs left to right. ',
        lpM ? h('span', null, 'A reader that ignores every arrowhead answers ', h('b', null, frac2(lpM.members.k, lpM.members.n)), ' members of the ' + lpM.groups + ' ignore_direction matched groups. ') : null,
        'So those groups test one-way vs two-way reading, not arrow reading (', methodLink('11b.3', '§11b.3 item 1'), '); nothing frozen was changed.']
        : [h('span', { class: 'muted' }, 'No shortcut-baselines JSON in this build.')],
      l: [BL ? lnk('#baselines', 'Shortcut baselines') : null, methodLink('11b.3', '§11b.3')] });
    steps.push({ t: 'Measure it with deterministic shortcut baselines', st: BL ? 'done' : 'absent',
      p: BL ? [BL.baselines.length + ' fixed programs run on the scene files (dataset properties, not model results). ',
        gf && gf.layout_prior ? h('span', null, 'Graph-family tasks: arrow-blind layout prior ', h('b', null, frac(gf.layout_prior)), gf.majority ? ' vs per-family majority answer ' + frac(gf.majority) : '', '. ') : null,
        rp ? 'On the ' + rp.n_pairs + ' reverse_pipe pairs (one arrowhead flipped) it gets both members right in ' + frac2(rp.both_correct, rp.n_pairs) + '.' : null]
        : [h('span', { class: 'muted' }, 'Not included in this build.')],
      l: [BL ? lnk('#baselines', 'Baseline tables') : null] });

    // 6. corrective challenge
    var g = CH && CH.gate, bg = g && bestGated(g);
    steps.push({ t: 'Correct it: the Directional Shortcut Challenge', st: CH ? (g && g.pass ? 'done' : 'pending') : 'absent',
      p: CH ? [CH.tasks.length + ' new tasks on ' + CH.images.length + ' images with opposite-flowing subsystems; ' + CH.n_direction_sensitive + ' are direction-sensitive. ',
        g ? h('span', null, 'Shortcut gate: ', h('b', { class: g.pass ? 'ok' : 'bad' }, g.pass ? 'PASS' : 'FAIL'),
          bg ? ' (best gated reader ' + readerName(bg.id).toLowerCase() + ': ' + frac(bg.c) + ', ' + pct(bg.c.acc) + '; gate ≤ ' + pct(g.threshold) + ').' : '.') : h('span', { class: 'muted' }, 'No gate JSON in this build.')]
        : [h('span', { class: 'muted' }, 'Challenge dataset not included in this build.')],
      l: CH ? [lnk('#challenge', 'Challenge images'), lnk('#challenge/pairs', 'pairs'), lnk('#challenge/gate', 'shortcut gate'), methodLink('14', '§14 protocol')] : [] });

    // 7. tiers
    steps.push({ t: 'Keep three evidence tiers apart', st: 'done',
      p: [tierChip('confirmatory'), ' H1–H4 on the frozen benchmark. ', tierChip('supplementary'), ' the challenge (S1/S2), never pooled with H1–H4. ', tierChip('exploratory'), ' baselines and breakdowns, no verdicts.'],
      l: [methodLink('3', '§3 hypotheses'), methodLink('11b.3', '§11b.3'), methodLink('14', '§14')] });

    // 8. model performance
    var mockB = SERIES.filter(function (x) { return x.mock; }).length, mockC = CSER.filter(function (x) { return x.mock; }).length;
    var realC = CSER.filter(function (x) { return !x.mock; });
    var st8 = REAL.length || realC.length ? 'done' : (mockB || mockC ? 'mock' : 'pending');
    steps.push({ t: 'Report model performance', st: st8,
      p: [REAL.length ? h('span', null, h('b', null, REAL.length + ' real model series'), ' on the benchmark (one model, two conditions): ' + REAL.map(function (sr) { var o = sr.summary.overall; return sr.label + ' ' + pct(o.acc) + ' (n=' + o.n + ')'; }).join('; ') + '. ')
          : h('span', null, h('b', { class: 'pending' }, 'Pending until the ' + CUTOFF + ' cutoff.'), ' No real model run is in this build, so no model number is reported. '),
        CH ? (realC.length ? h('span', null, 'Challenge S1: ' + realC.map(function (sr) { var x = sr.s14.s1; return sr.label + ' ' + frac2(x.k, x.n) + (x.complete ? '' : ' (incomplete)'); }).join('; ') + ' (above every arrow-ignoring reader; not above a one-arrow-per-subsystem oracle, see Findings). ')
          : 'Directional challenge: ' + CH.pending_text + '. ') : null,
        mockB || mockC ? h('span', null, (mockB + mockC) + ' MOCK series ', mockTag(), ' are loaded only to show the pipeline works end to end; they are not model performance.') : null],
      l: [lnk('#results', 'Results'), CH ? lnk('#challenge', 'Challenge results') : null] });

    // 9. limitations + reproducibility
    var xp = V.cross_platform, LI = D.limitations;
    var allL = LI ? [].concat.apply([], LI.sections.map(function (x) { return x.items; })) : [];
    var openL = allL.filter(function (x) { return /open|deferred/.test(x.status); }).length;
    steps.push({ t: 'State the limits; make it reproducible', st: 'done',
      p: ['Every dataset file is content-hashed (public tasks ', h('span', { class: 'hash' }, short((ds.hashes || {}).public_tasks)), '…). ',
        xp ? h('span', null, 'Regenerated in Docker on other platforms: ', h('b', null, frac2(xp.match, xp.checks) + ' match'), ' all four hashes', xp.platforms.length ? ' (Linux ' + xp.platforms.map(function (x) { return x.split(' ').pop(); }).join(', ') + ')' : '', '. ') : null,
        LI ? h('span', null, allL.length + ' audit findings indexed from ', h('span', { class: 'mono' }, LI.source), ', ' + openL + ' still open or deferred.') : null],
      l: [LI ? lnk('#repro/limitations', 'Limitations index') : null, lnk('#repro', 'Hashes and provenance'), evLink(CROSS_EV, 'Docker evidence')] });

    return h('section', { class: 'story', 'aria-labelledby': 'story-h' },
      h('h3', { id: 'story-h' }, 'Research story in nine steps'),
      h('p', { class: 'small muted' }, 'Read top to bottom; each step links to the view that holds its evidence.'),
      h('ol', null, steps.map(function (x, i) {
        return h('li', null, h('span', { class: 'stepnum', 'aria-hidden': 'true' }, String(i + 1)),
          h('div', null, h('h4', null, x.t, ' ', stepState(x.st)), h('p', null, x.p), x.l && x.l.filter(Boolean).length ? links(x.l) : null));
      })));
  }
  var CROSS_EV = 'docker/cross_platform_hashes.txt';

  function viewOverview() {
    var ds = D.dataset, c = ds.counts || {}, comp = ds.computed || {}, val = ds.validation || {};
    var sa = val.solver_agreement || {};
    var acc = comp.accepted || 0;
    var mgc = comp.matched_groups || {};
    var nMG = Object.keys(mgc).reduce(function (a, k) { return a + mgc[k]; }, 0);
    var kpi = function (v, k, sub) { return h('div', null, h('div', { class: 'v' }, num(v), sub ? h('small', null, sub) : null), h('div', { class: 'k' }, k)); };
    var tiles = h('div', { class: 'spec', role: 'list', 'aria-label': 'Benchmark at a glance' },
      kpi(acc, 'accepted tasks'), kpi(c.scenes, 'rendered scenes'),
      kpi(nMG, 'matched trap–control groups'),
      kpi(c.pairs !== undefined ? c.pairs : (D.pairs || []).length, 'counterfactual pairs'),
      kpi(sa.checked ? sa.agree + '/' + sa.checked : '—', 'Solver A / Solver B agreement', D.verification && D.verification.rust ? 'Rust ' + D.verification.rust.agree + '/' + D.verification.rust.tasks : null),
      kpi(c.tasks_quarantined !== undefined ? c.tasks_quarantined : (comp.tasks - acc), 'quarantined tasks'));
    Array.prototype.forEach.call(tiles.children, function (el) { el.setAttribute('role', 'listitem'); });

    var head = pageHead('Benchmark overview', 'Synthetic process-flow schematics with questions whose reference answers are derived independently three times: Solver A reads the scene graph, Solver B rebuilds the graph from the rendered drawing, and a Rust verifier re-derives them from files. Models see only the PNG and the question. ' +
      (ds.name ? 'Dataset ' + ds.name + (ds.split ? ' (' + ds.split + ' split)' : '') + '.' : ''));
    var out = [head];
    if ((D.missing_images || []).length) out.push(h('p', { class: 'bad' }, D.missing_images.length + ' referenced images were missing at build time.'));
    out.push(storyPanel());
    out.push(findingsSummary() || null);
    out.push(findingsCallout());
    if (F) out.push(h('div', { class: 'grid2' }, modelStatusPanel(), provenancePanel()));
    var spec = specimen();
    out.push(tiles);

    // family x level
    var fbl = comp.family_by_level || {};
    var levels = sortNum(uniq([].concat.apply([], Object.keys(fbl).map(function (f) { return Object.keys(fbl[f]); }))));
    var rows = Object.keys(fbl).sort().map(function (f) {
      var tot = 0;
      var r = [h('a', { href: '#tasks', class: 'mono', onclick: function (e) { e.preventDefault(); state.f = emptyF(); state.f.family = f; go('tasks'); } }, f)].concat(levels.map(function (l) { var v = fbl[f][l] || 0; tot += v; return v || '·'; }));
      return r.concat([tot]);
    });
    var colTot = levels.map(function (l) { return Object.keys(fbl).reduce(function (a, f) { return a + (fbl[f][l] || 0); }, 0); });
    rows.push(['total'].concat(colTot).concat([acc]));
    var numCols = levels.map(function (_, i) { return i + 1; }).concat([levels.length + 1]);
    var famPanel = panel('Tasks by family and difficulty level', [h('div', { class: 'scrollx' },
      tableOf(['family'].concat(levels.map(function (l) { return 'L' + l; })).concat(['total']), rows, numCols, { totalLast: true })),
      h('p', { class: 'note' }, 'Click a family to open it in the task explorer.')]);

    var mgPanel = panel('Matched trap–control groups', [
      h('p', { class: 'note', style: 'margin-top:0;margin-bottom:12px' }, 'The confirmatory trap design: within one scene, a trap question (the misreading changes the answer) is matched with a control question (the same misreading leaves it unchanged).'),
      nMG ? hbars(OPS.filter(function (op) { return mgc[op]; }).map(function (op) { return [OP_SHORT[op] || pretty(op), mgc[op]]; }), nMG)
        : h('p', { class: 'muted' }, 'This dataset has no matched groups (generate with tasks.matched_slot = true).'),
      nMG ? h('p', { class: 'note' }, h('a', { href: '#matched' }, 'Open the matched trap explorer')) : null]);

    var trapKeys = Object.keys(comp.by_trap || {}).sort(function (a, b) { return comp.by_trap[b] - comp.by_trap[a] || (a < b ? -1 : 1); });
    var trapPanel = panel('Trap tags (descriptive)', [
      h('p', { class: 'note', style: 'margin-top:0' }, 'A task is a trap for a misreading if answering under it gives a different answer. Tags overlap, so shares do not sum to 100%.'),
      trapKeys.length ? h('ul', { class: 'trapl' }, trapKeys.map(function (t) {
        return h('li', null, h('span', null, h('a', { href: '#tasks', onclick: function (e) { e.preventDefault(); state.f = emptyF(); state.f.trap = t; go('tasks'); } }, trapTag(t))),
          h('span', { class: 'n' }, comp.by_trap[t], h('span', { class: 'muted small', style: 'font-weight:400' }, ' · ' + (acc ? pct(comp.by_trap[t] / acc) : '—'))),
          h('span', { class: 'd' }, D.trap_info[t] || ''));
      })) : h('p', { class: 'muted' }, 'No trap-tagged tasks.')]);

    var pk = comp.pairs_by_kind || {};
    var pairPanel = panel('Counterfactual pairs', [
      Object.keys(pk).length ? tableOf(['kind', 'pairs', 'what a correct model does'], Object.keys(pk).map(function (k) { return [k, pk[k], D.pair_kind_info[k] || '']; }), [1])
        : h('p', { class: 'muted' }, 'This dataset contains no counterfactual pairs.'),
      Object.keys(pk).length ? h('p', { class: 'note' }, h('a', { href: '#pairs' }, 'Compare pairs side by side, by swipe or by pixel difference')) : null]);

    var rej = val.scene_rejections || {};
    var rejKeys = Object.keys(rej).sort(function (a, b) { return rej[b] - rej[a] || (a < b ? -1 : 1); });
    var q = val.quarantined || [];
    var vs = val.summary && val.summary.content;
    var valPanel = panel('Validation', [
      kv([['Solver agreement', (sa.agree !== undefined ? sa.agree + ' of ' + sa.checked + ' tasks: primary solver (graph on the scene) and independent Solver B (reconstructed from the rendered SVG) agree' : '—')],
        ['Quarantined tasks', q.length ? q.length + ' (excluded from public/)' : '0'],
        vs ? ['Dataset validator', h('span', { class: vs.ok ? 'ok' : 'bad' }, vs.ok ? 'passed' : 'FAILED', ' · ' + num(vs.n_issues) + ' issues')] : null,
        ['Scene rejections', rejKeys.reduce(function (a, k) { return a + rej[k]; }, 0) + ' generator retries (' + rejKeys.length + ' reasons)']]),
      h('p', { class: 'note' }, 'Rejected scenes never enter the dataset. Full detail under ', h('a', { href: '#repro' }, 'Reproducibility'), ' and ', h('a', { href: '#evidence' }, 'Evidence'), '.')]);

    if (spec) out.push(h('div', { class: 'hero' }, spec, h('div', null, mgPanel, trapPanel)));
    else out.push(h('div', { class: 'grid2' }, mgPanel, trapPanel));
    out.push(h('h3', { class: 'section-title' }, 'Benchmark design'), h('div', { class: 'grid2' }, famPanel, pairPanel));
    out.push(h('h3', { class: 'section-title' }, 'How results are tiered'), tierBanner());
    var hyp = hypothesesPanel();
    if (hyp) out.push(h('h3', { class: 'section-title' }, 'Pre-registered hypotheses (H1–H4)', anyMock(D.hypotheses) ? mockBadge() : null), hyp);
    out.push(h('h3', { class: 'section-title' }, 'Quality and provenance'),
      h('div', { class: 'grid2' }, valPanel, panel('Provenance', [
        kv([['Git commit', h('span', { class: 'hash' }, ds.git_sha || 'unknown')], ['Generator', ds.generator_version || '—'],
          ['Config SHA-256', h('span', { class: 'hash' }, ds.config_sha256 || '—')], ['Public tasks SHA-256', h('span', { class: 'hash' }, (ds.hashes || {}).public_tasks || '—')]]),
        h('p', { class: 'note' }, 'All manifest hashes and run provenance: ', h('a', { href: '#repro' }, 'Reproducibility'), '.')])));

    if (SERIES.length) {
      out.push(h('h3', { class: 'section-title' }, 'Loaded runs'), panel(null, h('div', { class: 'scrollx' },
        tableOf(['series', 'provider', 'condition', 'answered', 'accuracy (95% CI)'], SERIES.map(function (sr) {
          var o = sr.summary.overall;
          return [seriesName(sr), sr.provider, sr.condition, o.n, pct(o.acc) + ' [' + pct(o.lo) + ', ' + pct(o.hi) + ']'];
        }), [3, 4]))));
    }
    return h('div', null, out);
  }

  // ------------------------------------------------------------------ matched trap-control explorer
  function groupOutcome(sr, g) {
    var rt = sr.results[g.trap], rc = sr.results[g.control];
    if (!rt || !rc) return 'incomplete';
    var t = rt.c === true, c = rc.c === true;
    return t && c ? 'both_ok' : !t && !c ? 'both_wrong' : c ? 'trap_only_wrong' : 'control_only_wrong';
  }
  var GOUT = { both_ok: 'both correct', both_wrong: 'both wrong', trap_only_wrong: 'trap wrong, control correct (b)', control_only_wrong: 'control wrong, trap correct (c)', incomplete: 'incomplete' };

  /* op === POOLED: all operators pooled = the single confirmatory H3 test (ADR-008, docs/methodology.md);
     per-operator cards are exploratory. Stats come from metrics.json matched_traps._pooled or the
     build-time summary's matched._pooled. */
  function opCard(op, groups) {
    var pooled = op === POOLED;
    var mine = pooled ? groups : groups.filter(function (g) { return g.operator === op; });
    var scenes = uniq(mine.map(function (g) { return g.scene; })).length;
    var stats = [h('div', null, h('b', null, mine.length), 'matched groups'), h('div', null, h('b', null, scenes), 'scenes')];
    if (pooled) stats.push(h('div', null, h('b', null, uniq(mine.map(function (g) { return g.operator; })).length), 'operators'));
    var body = [h('h3', null, pooled ? 'All operators, pooled' : (OP_SHORT[op] || pretty(op))),
      h('p', { class: 'desc' }, pooled
        ? 'Confirmatory H3: one exact two-sided McNemar test on the discordant pairs (b vs c) of every matched group, all misreading operators pooled. Pre-registered in docs/methodology.md.'
        : (D.trap_info[op] || '')),
      h('div', { class: 'opstat' }, stats)];
    if (!SERIES.length) {
      body.push(h('p', { class: 'pending' }, 'Model results: ' + PENDING + '.'));
    } else {
      var rows = SERIES.map(function (sr) {
        var st = matchedStat(sr, op);
        var name = h('span', { class: 'sname', title: sr.label }, h('span', { class: 'sw', style: 'background:' + sr.color }), sr.condition || sr.label, sr.mock ? mockTag() : null);
        if (!st || !st.n) return [name, '—', '—', '—', '—'];
        return [name, h('span', { title: st.trap.k + '/' + st.n }, pct(st.trap.acc)), h('span', { title: st.ctl.k + '/' + st.n }, pct(st.ctl.acc)),
          st.b + '–' + st.c, pval(st.p)];
      });
      body.push(h('div', { class: 'scrollx compact' }, tableOf(['series', 'trap', 'ctrl', 'b–c', 'p'], rows, [1, 2, 3, 4])));
      body.push(h('p', { class: 'note' }, 'Series: ' + SERIES.map(function (sr) { return sr.label + (sr.mock ? ' [MOCK]' : ''); }).join('; ') + '. p: exact McNemar.'));
      var srcs = uniq(SERIES.map(function (sr) { var st = matchedStat(sr, op); return st ? st.src : null; }).filter(Boolean));
      if (srcs.length) body.push(h('p', { class: 'src' }, 'Source: ' + srcs.join('; ') + '.'));
      if (!REAL.length) body.push(h('p', { class: 'pending small' }, 'Real-model results: ' + PENDING + '. Rows above are MOCK.'));
    }
    return h('section', { class: 'panel opcard' }, body);
  }

  function matchedSide(role, t, op) {
    var isTrap = role === 'trap';
    var mis = t.mis ? t.mis[op] : undefined;
    var misSame = JSON.stringify(mis) === JSON.stringify(t.ref);
    return h('div', { class: 'mcol ' + (isTrap ? 'trap' : 'ctl') },
      h('div', null, h('span', { class: 'role ' + (isTrap ? 'trap' : 'ctl') }, isTrap ? 'Trap' : 'Control'), ' ',
        h('a', { href: '#tasks/' + t.id, class: 'mono small' }, t.id), h('span', { class: 'small muted' }, ' · ' + t.family + ' · L' + t.level)),
      h('div', { class: 'question' }, t.q),
      kv([['Verified reference', h('b', { class: 'answer' }, fmtAns(t.atype, t.ref))],
        ['Under the misreading', h('span', null, h('span', { class: 'answer' }, mis === undefined ? '—' : fmtAns(t.atype, mis)), ' ',
          mis === undefined ? null : misSame ? h('span', { class: 'na small' }, '(same as reference)') : h('span', { class: 'bad small' }, '(differs from reference)'))]]),
      h('p', { class: 'note' }, isTrap ? 'A model that misreads the diagram this way gives the wrong answer here.' : 'The same misreading still yields the correct answer here, so this question controls for scene and question difficulty.'));
  }

  function viewMatched() {
    var head = pageHead('Matched trap–control pairs', 'Each group shares one scene and one misreading operator: the trap question flips its answer under that misreading, the control question does not. A model that reads the diagram correctly should do equally well on both. The confirmatory test (H3) is one exact McNemar test over all groups pooled; per-operator results are exploratory.');
    if (!MG.length) return h('div', null, head, h('div', { class: 'panel empty' }, 'This dataset contains no matched trap–control groups. Generate with tasks.matched_slot = true to use this view.'));
    var m = state.m;
    var presentOps = OPS.filter(function (op) { return MG.some(function (g) { return g.operator === op; }); });
    var cards = h('div', null,
      h('h3', { class: 'section-title' }, 'Confirmatory (pooled)'),
      h('div', { class: 'grid3' }, opCard(POOLED, MG)),
      h('h3', { class: 'section-title' }, 'Exploratory (per operator)'),
      h('p', { class: 'note' }, 'Per-operator tests have few groups each and are not confirmatory; read them as descriptive breakdowns of the pooled test.'),
      h('div', { class: 'grid3' }, presentOps.map(function (op) { return opCard(op, MG); })));
    var chart = null;
    if (SERIES.length) {
      chart = h('section', { class: 'panel' }, h('h3', null, 'Paired accuracy: pooled and by operator', anyMock(SERIES) ? mockBadge() : null),
        h('div', { class: 'scrollx' }, dumbbell([POOLED].concat(presentOps).map(function (op) {
          return { title: op === POOLED ? 'Pooled (confirmatory)' : (OP_SHORT[op] || pretty(op)) + ' (exploratory)', rows: SERIES.map(function (sr) { return { label: sr.label, mock: sr.mock, st: matchedStat(sr, op) }; }) };
        }), { title: 'Paired control vs trap accuracy, pooled and by operator' })),
        h('p', { class: 'note' }, 'Filled circle: control accuracy; hollow diamond: trap accuracy, over groups where both members were answered. b = control right & trap wrong, c = trap right & control wrong; McNemar p is the exact two-sided binomial test of b vs c.'));
    }
    var sr = SERIES.filter(function (x) { return x.id === m.series; })[0];
    var list = MG.filter(function (g) {
      if (m.op && g.operator !== m.op) return false;
      if (sr && m.outcome && groupOutcome(sr, g) !== m.outcome) return false;
      return true;
    });
    var filters = h('div', { class: 'filters' },
      select('Operator', [['', 'all operators']].concat(OPS.map(function (op) { return [op, pretty(op)]; })), m.op, function (v) { m.op = v; render(); }),
      SERIES.length ? select('Model series', [['', '(choose)']].concat(SERIES.map(function (x) { return [x.id, x.label + (x.mock ? ' [MOCK]' : '')]; })), m.series, function (v) { m.series = v; render(); }) : null,
      SERIES.length ? select('Pair outcome', [['', 'any']].concat(Object.keys(GOUT).map(function (k) { return [k, GOUT[k]]; })), m.outcome, function (v) { m.outcome = v; render(); }) : null,
      h('button', { class: 'btn', onclick: function () { state.m = { op: '', series: '', outcome: '' }; render(); } }, 'Reset'));
    if (m.outcome && !sr) filters.appendChild(h('span', { class: 'note' }, 'Choose a model series for the outcome filter to apply.'));
    var cur = MGI[state.group] && list.indexOf(MGI[state.group]) >= 0 ? MGI[state.group] : (MGI[state.group] || list[0]);
    var listEl = h('div', { class: 'listcol keepscroll', 'aria-label': 'Matched groups' }, list.map(function (g) {
      return h('button', { class: 'listbtn', 'data-id': g.group_id, 'aria-current': String(g === cur), onclick: function () { go('matched/' + g.group_id); } },
        h('div', null, h('span', { class: 'mono' }, g.group_id)),
        h('div', { class: 'row2' }, h('span', { class: 'tag trap' }, pretty(g.operator)), h('span', { class: 'small muted' }, TASK[g.trap] ? TASK[g.trap].family : '')),
        SERIES.length ? h('div', { class: 'row2 small' }, SERIES.map(function (x) {
          return h('span', { class: 'gmarks', title: x.label + (x.mock ? ' [MOCK]' : '') + ': trap / control' }, h('span', { class: 'sw', style: 'background:' + x.color }),
            'T', markOf(x.results[g.trap]), 'C', markOf(x.results[g.control]));
        }), anyMock(SERIES) ? mockTag() : null) : null);
    }));
    var detail = cur ? matchedDetail(cur) : h('div', { class: 'panel empty' }, 'No groups match the filters.');
    return h('div', null, head, cards, chart,
      h('h3', { class: 'section-title' }, 'Groups'), filters,
      h('p', { class: 'resultline' }, h('b', null, list.length), ' of ' + MG.length + ' groups match.'),
      h('div', { class: 'split list' }, listEl, h('div', null, detail)));
  }

  function matchedDetail(g) {
    var t = TASK[g.trap], c = TASK[g.control];
    if (!t || !c) return h('div', { class: 'panel empty' }, 'Group members missing from the task list.');
    var modelRows = SERIES.map(function (sr) {
      var rt = sr.results[t.id], rc = sr.results[c.id];
      var o = groupOutcome(sr, g);
      return [seriesName(sr), h('span', null, h('span', { class: 'answer' }, rt ? fmtAns(t.atype, rt.p) : '—'), ' ', verdict(rt)),
        h('span', null, h('span', { class: 'answer' }, rc ? fmtAns(c.atype, rc.p) : '—'), ' ', verdict(rc)),
        h('span', { class: o === 'trap_only_wrong' ? 'bad' : o === 'both_ok' ? 'ok' : null }, GOUT[o]),
        rt && rt.mis && rt.mis.indexOf(g.operator) >= 0 ? h('span', { class: 'bad small' }, 'trap answer equals the ' + pretty(g.operator) + ' misreading') : h('span', { class: 'na small' }, '—')];
    });
    return h('section', { class: 'panel' },
      h('h3', null, 'Group ', h('span', { class: 'mono' }, g.group_id), h('span', { class: 'tag trap' }, pretty(g.operator))),
      kv([['Misreading', D.trap_info[g.operator] || pretty(g.operator)], ['Scene', h('span', { class: 'mono' }, g.scene + (g.same_scene ? '' : ' (members differ in scene!)'))]]),
      h('div', { style: 'margin-top:12px' }, inspector({ key: 'matched', src: t.img, alt: 'Shared diagram for matched group ' + g.group_id, scene: t.scene,
        marks: { entities: taskMarks(t).entities.concat(taskMarks(c).entities.map(function (e) { return { label: e.label }; })) }, focusLabel: 'Entities in both questions' })),
      !g.same_scene ? h('p', { class: 'bad' }, 'Warning: trap and control are not in the same scene.') : null,
      h('div', { class: 'mgrid' }, matchedSide('trap', t, g.operator), matchedSide('control', c, g.operator)),
      h('h4', null, 'Model answers', anyMock(SERIES) ? mockBadge() : null),
      SERIES.length ? h('div', { class: 'scrollx' }, tableOf(['series', 'trap answer', 'control answer', 'pair outcome', 'attribution'], modelRows))
        : h('p', { class: 'pending' }, 'Model answers: ' + PENDING + '.'));
  }

  // ------------------------------------------------------------------ task explorer
  function filteredTasks() {
    var f = state.f;
    var sr = SERIES.filter(function (x) { return x.id === f.series; })[0];
    var q = f.q.trim().toLowerCase();
    return TASKS.filter(function (t) {
      if (f.family && t.family !== f.family) return false;
      if (f.level && String(t.level) !== f.level) return false;
      if (f.trap === '(none)' && t.traps.length) return false;
      if (f.trap && f.trap !== '(none)' && t.traps.indexOf(f.trap) < 0) return false;
      if (f.pair === '(none)' && t.pair) return false;
      if (f.pair && f.pair !== '(none)' && (!t.pair || t.pair.kind !== f.pair)) return false;
      if (f.mrole === '(none)' && t.match) return false;
      if (f.mrole === '(any)' && !t.match) return false;
      if ((f.mrole === 'trap' || f.mrole === 'control') && (!t.match || t.match.role !== f.mrole)) return false;
      if (f.mop && (!t.match || t.match.operator !== f.mop)) return false;
      if (f.status && t.val.status !== f.status) return false;
      if (q && t.id.toLowerCase().indexOf(q) < 0 && (t.q || '').toLowerCase().indexOf(q) < 0 && (t.scene || '').toLowerCase().indexOf(q) < 0 &&
        !(t.match && t.match.group_id.toLowerCase().indexOf(q) >= 0)) return false;
      if (sr && f.outcome) {
        var r = sr.results[t.id];
        if (f.outcome === 'correct' && !(r && r.c === true)) return false;
        if (f.outcome === 'wrong' && !(r && r.c === false)) return false;
        if (f.outcome === 'none' && r) return false;
      }
      return true;
    });
  }

  function viewTasks() {
    var f = state.f;
    function upd(k) { return function (v) { f[k] = v; render(); }; }
    var fams = uniq(TASKS.map(function (t) { return t.family; })).sort();
    var levels = sortNum(uniq(TASKS.map(function (t) { return String(t.level); })));
    var traps = uniq([].concat.apply([], TASKS.map(function (t) { return t.traps; }))).sort();
    var kinds = uniq(TASKS.filter(function (t) { return t.pair; }).map(function (t) { return t.pair.kind; })).sort();
    var mops = uniq(TASKS.filter(function (t) { return t.match; }).map(function (t) { return t.match.operator; })).sort();
    var statuses = uniq(TASKS.map(function (t) { return t.val.status; })).sort();
    var search = h('input', { type: 'search', value: f.q, placeholder: 'task id, scene, group or text', 'aria-label': 'Search tasks' });
    search.addEventListener('change', function () { f.q = search.value; render(); });
    var filters = h('div', { class: 'filters', role: 'search', 'aria-label': 'Task filters' },
      select('Family', [['', 'all']].concat(fams.map(function (x) { return [x, x]; })), f.family, upd('family')),
      select('Level', [['', 'all']].concat(levels.map(function (x) { return [x, 'L' + x]; })), f.level, upd('level')),
      select('Trap tag', [['', 'any'], ['(none)', 'no trap tag']].concat(traps.map(function (x) { return [x, pretty(x)]; })), f.trap, upd('trap')),
      select('Pair kind', [['', 'any'], ['(none)', 'not in a pair']].concat(kinds.map(function (x) { return [x, x]; })), f.pair, upd('pair')),
      mops.length ? select('Matched role', [['', 'any'], ['(any)', 'in a matched group'], ['trap', 'matched trap'], ['control', 'matched control'], ['(none)', 'not matched']], f.mrole, upd('mrole')) : null,
      mops.length ? select('Matched operator', [['', 'any']].concat(mops.map(function (x) { return [x, pretty(x)]; })), f.mop, upd('mop')) : null,
      select('Validation', [['', 'any']].concat(statuses.map(function (x) { return [x, x]; })), f.status, upd('status')),
      SERIES.length ? select('Model series', [['', '(choose)']].concat(SERIES.map(function (x) { return [x.id, x.label + (x.mock ? ' [MOCK]' : '')]; })), f.series, upd('series')) : null,
      SERIES.length ? select('Result', [['', 'any'], ['correct', 'correct'], ['wrong', 'wrong'], ['none', 'no answer']], f.outcome, upd('outcome')) : null,
      h('label', null, 'Search', search),
      h('button', { class: 'btn', onclick: function () { state.f = emptyF(); render(); } }, 'Reset'));
    if (f.outcome && !f.series) filters.appendChild(h('span', { class: 'note' }, 'Choose a model series for the result filter to apply.'));

    var list = filteredTasks();
    var LIMIT = 600;
    var head = ['task', 'L', 'family', 'question', 'tags'].concat(SERIES.map(function (sr) {
      return h('span', { class: 'sname', title: sr.label + (sr.mock ? ' [MOCK]' : '') }, h('span', { class: 'sw', style: 'background:' + sr.color }), sr.condition || sr.label, sr.mock ? h('span', { class: 'small' }, ' (mock)') : null);
    }));
    var tbody = h('tbody');
    list.slice(0, LIMIT).forEach(function (t) {
      var open = function () { go('tasks/' + t.id); };
      var tr = h('tr', { 'data-id': t.id, class: 'clickable' + (state.task === t.id ? ' sel' : ''), tabindex: 0, onclick: open, 'aria-selected': String(state.task === t.id),
        onkeydown: function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } } },
        h('td', { class: 'mono' }, t.id),
        h('td', { class: 'num' }, t.level),
        h('td', null, t.family),
        h('td', { class: 'qcell' }, (t.q || '').length > 90 ? t.q.slice(0, 88) + '…' : t.q),
        h('td', null, t.traps.map(trapTag), matchTag(t.match), t.pair ? h('span', { class: 'tag pair' }, t.pair.kind + ' ' + t.pair.role) : null,
          t.val.status !== 'accepted' ? h('span', { class: 'tag bad' }, t.val.status) : null),
        SERIES.map(function (sr) { return h('td', null, markOf(sr.results[t.id])); }));
      tbody.appendChild(tr);
    });
    var table = h('div', { class: 'tablewrap' }, h('table', null,
      h('thead', null, h('tr', null, head.map(function (x) { return h('th', { scope: 'col' }, x); }))), tbody));
    var detail = state.task && TASK[state.task] ? taskDetail(TASK[state.task]) : h('div', { class: 'panel empty' }, 'Select a task (click a row or press Enter on it) to see its diagram, verified answer and model responses.');
    return h('div', null, pageHead('Task explorer', 'Every generated task with its verified reference, trap tags, matched-group role and counterfactual pair membership.'), filters,
      h('p', { class: 'resultline' }, h('b', null, list.length), ' of ' + TASKS.length + ' tasks match' + (list.length > LIMIT ? '; showing the first ' + LIMIT + '.' : '.')),
      h('div', { class: 'split' }, table, h('div', { class: 'detail' }, detail)));
  }

  function taskDetail(t) {
    var misRows = OPS.filter(function (op) { return op in t.mis; }).map(function (op) {
      var isTrap = t.traps.indexOf(op) >= 0;
      return [pretty(op), h('span', { class: 'answer' }, fmtAns(t.atype, t.mis[op])),
        isTrap ? h('span', { class: 'bad' }, 'differs: trap') : h('span', { class: 'na' }, 'same as reference')];
    });
    var trapExpl = t.traps.length ? h('ul', null, t.traps.map(function (tg) { return h('li', null, h('b', null, pretty(tg) + ': '), D.trap_info[tg] || ''); })) : h('p', { class: 'muted' }, 'No trap tag.');
    var sbSame = JSON.stringify(t.sb) === JSON.stringify(t.ref);
    var mg = t.match ? MGI[t.match.group_id] : null;
    var partner = mg ? (t.match.role === 'trap' ? mg.control : mg.trap) : null;
    var models = SERIES.map(function (sr) {
      var r = sr.results[t.id];
      if (!r) return h('div', { class: 'panel' }, h('b', null, seriesName(sr)), ' — ', h('span', { class: 'na' }, 'no answer for this task'));
      return h('div', { class: 'panel' },
        h('div', null, h('b', null, seriesName(sr)), ' — ', verdict(r)),
        kv([['Status', r.s + (r.err ? ' (' + r.err + ')' : '')], ['Parsed answer', h('span', { class: 'answer' }, fmtAns(t.atype, r.p))],
          r.c === false ? ['Attribution', r.mis && r.mis.length ? 'equals the answer under misreading: ' + r.mis.map(pretty).join(', ') : 'not explained by a modelled misreading'] : null,
          r.hall && r.hall.length ? ['Hallucinated labels', r.hall.join(', ')] : null,
          r.jac !== undefined ? ['Jaccard vs reference', num(r.jac, 3)] : null,
          ['Latency / tokens / cost', num(r.lat, 2) + ' s · ' + num(r.it) + ' in / ' + num(r.ot) + ' out · $' + num(r.cost, 5)]]),
        h('details', null, h('summary', null, 'Raw response'), h('pre', null, r.raw === undefined ? '(none)' : String(r.raw))));
    });
    return h('section', { class: 'panel' },
      h('h3', null, h('span', { class: 'mono' }, t.id), h('span', { class: 'muted', style: 'font-weight:400' }, t.family + ' · level ' + t.level)),
      inspector({ key: 'task', src: t.img, alt: 'Diagram for task ' + t.id, scene: t.scene, marks: taskMarks(t), focusLabel: 'Question entities' }),
      h('div', { class: 'question' }, t.q),
      kv([['Verified reference', h('b', { class: 'answer' }, fmtAns(t.atype, t.ref))],
        t.acc && t.acc.length ? ['Also accepted', t.acc.map(function (a) { return fmtAns(t.atype, a); }).join(' | ')] : null,
        ['Solver B (independent)', h('span', null, h('span', { class: 'answer' }, fmtAns(t.atype, t.sb)), ' ', sbSame ? h('span', { class: 'ok' }, 'agrees') : h('span', { class: 'bad' }, 'differs'))],
        ['Answer type', t.atype], ['Scene', h('span', { class: 'mono' }, t.scene)],
        ['Validation', t.val.status + (t.val.agree ? ' · solvers agree' : ' · solvers disagree') + (t.val.labels_visible ? ' · labels visible' : ' · labels NOT visible') + (t.val.render_issues.length ? ' · render issues: ' + t.val.render_issues.join('; ') : '')],
        t.match ? ['Matched group', h('span', null, h('a', { href: '#matched/' + t.match.group_id, class: 'mono' }, t.match.group_id), ' · ' + t.match.role + ' for ' + pretty(t.match.operator),
          partner ? h('span', null, ' · partner ', h('a', { href: '#tasks/' + partner, class: 'mono' }, partner)) : null)] : null,
        t.pair ? ['Counterfactual pair', h('a', { href: '#pairs/' + t.pair.pair_id }, t.pair.pair_id + ' (' + t.pair.role + ', ' + t.pair.kind + ')')] : null]),
      h('h4', null, 'Trap tags'), trapExpl,
      misRows.length ? h('div', null, h('h4', null, 'Answers under each misreading'), tableOf(['misreading', 'answer', 'vs reference'], misRows)) : null,
      h('h4', null, 'Difficulty parameters'),
      kv(Object.keys(t.diff).sort().map(function (k) { return [pretty(k), String(t.diff[k])]; })),
      SERIES.length ? h('h4', null, 'Model responses') : null, models);
  }

  // ------------------------------------------------------------------ counterfactual viewer (shared: benchmark and challenge)
  /* A pair context pc: {P: pairs, T: task map, SC: scene geometry, SER: model series, st(): filter state, reset(st),
     route: hash prefix, key: inspector key, cur(): selected pair key, taskHref(id), mutTitle, mutLabel(m), pending()} */
  var PC_MAIN = { P: D.pairs || [], T: TASK, SC: D.scenes || {}, SER: SERIES,
    st: function () { return state.pf; }, reset: function (st) { state.pf = { kind: '', mutation: '', series: st.series, outcome: '' }; },
    route: 'pairs', key: 'pair', cur: function () { return state.pair; }, taskHref: function (id) { return '#tasks/' + id; },
    mutTitle: 'Mutation', mutLabel: pretty, pending: function () { return 'Model answers: ' + PENDING + '.'; } };
  function pairKey(p) { return p.pair_id + '/' + p.variant; }
  function pairMarks(p, which, pc) {
    // What the mutation touched: a gate (toggle_gate) or a pipe (reverse_pipe / remove_pipe).
    pc = pc || PC_MAIN;
    var t = pc.T[which === 'base' ? p.base : p.variant], geo = pc.SC[t.scene] || null;
    var m = taskMarks(t), tgt = p.mutation_target;
    if (!tgt || !geo) return m;
    if (geo.n.some(function (n) { return n[0] === tgt; })) m.entities = m.entities.concat([{ id: tgt, role: 'changed' }]);
    else if (geo.p.some(function (q) { return q[0] === tgt; })) m.pipes = [tgt];
    else if (which === 'variant' && p.mutation === 'remove_pipe') {
      var bg = pc.SC[pc.T[p.base].scene];
      m.ghost = bg ? bg.p.filter(function (q) { return q[0] === tgt; }) : [];
    }
    return m;
  }
  function filteredPairs(pc) {
    pc = pc || PC_MAIN;
    var pf = pc.st();
    var sr = pc.SER.filter(function (x) { return x.id === pf.series; })[0];
    return pc.P.filter(function (p) {
      if (pf.kind && p.kind !== pf.kind) return false;
      if (pf.mutation && p.mutation !== pf.mutation) return false;
      if (sr && pf.outcome) {
        var o = pairOutcome(sr, p, pc.T);
        if (pf.outcome === 'failure' ? (o === 'both_correct' || o === 'missing') : o !== pf.outcome) return false;
      }
      return true;
    });
  }
  function viewPairs() {
    return pairExplorer(PC_MAIN, pageHead('Counterfactual pairs', 'Minimal edits to one scene. In a sensitivity pair the edit changes the correct answer, so a model should change its answer too; in an invariance pair the edit leaves it unchanged, so a model should not.'),
      'This dataset contains no counterfactual pairs. Generate a dataset with counterfactual generation enabled to use this view.');
  }
  function pairExplorer(pc, head, emptyMsg) {
    var P = pc.P, SER = pc.SER, T = pc.T, SC = pc.SC;
    if (!P.length) return h('div', null, head, h('div', { class: 'panel empty' }, emptyMsg));
    var pf = pc.st();
    function upd(k) { return function (v) { pf[k] = v; render(); }; }
    var kinds = uniq(P.map(function (p) { return p.kind; })).sort(), muts = uniq(P.map(function (p) { return p.mutation; }));
    if (pc === PC_MAIN) muts.sort();
    var filters = h('div', { class: 'filters', role: 'search', 'aria-label': 'Pair filters' },
      select('Kind', [['', 'all']].concat(kinds.map(function (x) { return [x, x]; })), pf.kind, upd('kind')),
      select(pc.mutTitle, [['', 'all']].concat(muts.map(function (x) { return [x, pc.mutLabel(x)]; })), pf.mutation, upd('mutation')),
      SER.length ? select('Model series', SER.map(function (x) { return [x.id, x.label + (x.mock ? ' [MOCK]' : '')]; }), pf.series, upd('series')) : null,
      SER.length ? select('Pair outcome', [['', 'any'], ['failure', 'any failure']].concat(['both_correct', 'sensitivity_failure', 'invariance_failure', 'other_error', 'missing'].map(function (k) { return [k, pretty(k)]; })), pf.outcome, upd('outcome')) : null,
      h('button', { class: 'btn', type: 'button', onclick: function () { pc.reset(pf); render(); } }, 'Reset'));
    var list = filteredPairs(pc);
    var cur = list.filter(function (p) { return pairKey(p) === pc.cur() || p.pair_id === pc.cur(); })[0] || list[0];
    var sel = SER.filter(function (x) { return x.id === pf.series; })[0];
    var listEl = h('div', { class: 'listcol keepscroll', 'aria-label': 'Pairs' }, list.map(function (p) {
      var o = sel ? pairOutcome(sel, p, T) : null;
      return h('button', { class: 'listbtn', type: 'button', 'data-id': pairKey(p), 'aria-current': String(p === cur), onclick: function () { go(pc.route + '/' + pairKey(p)); } },
        h('div', null, h('span', { class: 'mono' }, p.pair_id)),
        h('div', { class: 'row2' }, h('span', { class: 'tag pair' }, p.kind), h('span', { class: 'small muted' }, pc.mutLabel(p.mutation || '')),
          o ? h('span', { class: 'small ' + (o === 'both_correct' ? 'ok' : o === 'missing' ? 'na' : 'bad') }, pretty(o).replace(' failure', ''), sel.mock ? ' (mock)' : '') : null));
    }));
    var resline = h('p', { class: 'resultline' }, h('b', null, list.length), ' of ' + P.length + ' pairs match.');
    if (!cur) return h('div', null, head, filters, resline, h('div', { class: 'panel empty' }, 'No pairs match the filters.'));
    var idx = list.indexOf(cur);
    var b = T[cur.base], v = T[cur.variant];
    var sameImage = b.img === v.img;
    var sameLayout = cur.mutation !== 'relayout' && cur.mutation !== 'reorient';
    var modes = [['side', 'Side by side'], ['swipe', 'Swipe'], ['diff', 'Pixel difference']];
    var mode = state.cmp === 'diff' && !cur.diff_img ? 'side' : state.cmp;
    if (sameImage) mode = 'side';
    var seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Comparison mode' }, modes.map(function (m) {
      return h('button', { type: 'button', 'aria-pressed': String(mode === m[0]), disabled: (m[0] === 'diff' && !cur.diff_img) || (sameImage && m[0] !== 'side'), onclick: function () { state.cmp = m[0]; render(); } }, m[1]);
    }));
    var nav2 = h('span', { class: 'seg' },
      h('button', { type: 'button', disabled: idx <= 0, onclick: function () { go(pc.route + '/' + pairKey(list[idx - 1])); } }, 'Previous'),
      h('button', { type: 'button', disabled: idx >= list.length - 1, onclick: function () { go(pc.route + '/' + pairKey(list[idx + 1])); } }, 'Next'));
    var K = pc.key, compare;
    if (mode === 'side') {
      compare = h('div', { class: 'pairgrid' },
        h('figure', null, h('figcaption', null, 'Base', h('a', { href: pc.taskHref(b.id), class: 'mono small' }, b.id)),
          inspector({ key: K, src: b.img, alt: 'Base diagram', scene: b.scene, geo: SC[b.scene] || null, marks: pairMarks(cur, 'base', pc), noBar: true, noHint: true })),
        h('figure', null, h('figcaption', null, 'Variant', h('a', { href: pc.taskHref(v.id), class: 'mono small' }, v.id)),
          inspector({ key: K, src: v.img, alt: 'Variant diagram', scene: v.scene, geo: SC[v.scene] || null, marks: pairMarks(cur, 'variant', pc), noBar: true, noHint: true })));
      compare = [linkedBar(K, [SC[b.scene], SC[v.scene]], 'Changed element and question entities'), compare,
        h('p', { class: 'insp-hint' }, sameImage ? 'Both members use the same image; only the question differs. Swipe and pixel difference do not apply.' : 'Zoom and pan are linked: both drawings move together. Pinch or ⌘/Ctrl + scroll to zoom, drag to pan.')];
    } else if (mode === 'swipe') {
      var pos = state.swipe;
      var line = h('div', { class: 'swipe-line', style: 'left:' + pos + '%' });
      var top = { src: v.img, cls: 'swipe-top', style: 'clip-path: inset(0 0 0 ' + pos + '%)' };
      var rng = h('input', { type: 'range', min: 0, max: 100, value: pos, 'aria-label': 'Swipe position: left shows base, right shows variant' });
      var ins = inspector({ key: K, src: b.img, alt: 'Base and variant diagrams, swipe comparison', scene: b.scene, geo: SC[b.scene] || null, marks: pairMarks(cur, 'base', pc), layers: [top], extra: line, focusLabel: 'Changed element (base geometry)' });
      rng.addEventListener('input', function () {
        state.swipe = +rng.value;
        var im = ins.querySelector('img.swipe-top'); if (im) im.style.clipPath = 'inset(0 0 0 ' + rng.value + '%)';
        line.style.left = rng.value + '%';
      });
      compare = [h('div', { class: 'figcap' }, 'Base', h('span', { class: 'muted small', style: 'font-weight:400' }, 'left of the line'), h('span', { style: 'margin-left:auto' }, 'Variant'), h('span', { class: 'muted small', style: 'font-weight:400' }, 'right of the line')), ins,
        h('div', { class: 'slider' }, h('span', null, 'Base'), rng, h('span', null, 'Variant')),
        sameLayout ? null : h('p', { class: 'note bad' }, 'The two drawings have different layouts, so the swipe compares two different pictures of the same graph.')];
    } else {
      var op = state.diffOpacity;
      var dl = { src: cur.diff_img, cls: 'diff-top', style: 'opacity:' + op / 100 };
      var ins2 = inspector({ key: K, src: v.img, alt: 'Variant diagram with pixel-difference overlay', scene: v.scene, geo: SC[v.scene] || null, marks: pairMarks(cur, 'variant', pc), layers: [dl], focusLabel: 'Changed element and question entities' });
      var rng2 = h('input', { type: 'range', min: 0, max: 100, value: op, 'aria-label': 'Difference overlay opacity' });
      rng2.addEventListener('input', function () { state.diffOpacity = +rng2.value; var im = ins2.querySelector('img.diff-top'); if (im) im.style.opacity = rng2.value / 100; });
      compare = [h('div', { class: 'figcap' }, 'Variant with changed pixels', h('span', { class: 'muted small', style: 'font-weight:400' }, num(cur.changed_px) + ' pixels differ from the base, shown in vermillion over a faded variant')), ins2,
        h('div', { class: 'slider' }, h('span', null, 'Variant only'), rng2, h('span', null, 'Difference'))];
    }
    function qa(t, title) {
      return h('div', { class: 'mcol' }, h('div', { class: 'figcap' }, title),
        h('div', { class: 'question', style: 'margin-top:0' }, t.q), kv([['Reference', h('b', { class: 'answer' }, fmtAns(t.atype, t.ref))]]));
    }
    var refChanged = JSON.stringify(b.ref) !== JSON.stringify(v.ref);
    var modelRows = SER.map(function (sr) {
      var rb = sr.results[b.id], rv = sr.results[v.id], o = pairOutcome(sr, cur, T);
      return [seriesName(sr), h('span', null, h('span', { class: 'answer' }, rb ? fmtAns(b.atype, rb.p) : '—'), ' ', verdict(rb)),
        h('span', null, h('span', { class: 'answer' }, rv ? fmtAns(v.atype, rv.p) : '—'), ' ', verdict(rv)),
        h('span', { class: 'outcome-' + o }, OUTCOME_LABEL[o] || o)];
    });
    var viewer = h('div', null,
      h('section', { class: 'panel' },
        h('div', { class: 'toolbar' }, h('h3', { style: 'margin:0' }, 'Pair ', h('span', { class: 'mono' }, cur.pair_id), h('span', { class: 'tag pair' }, cur.kind)), nav2),
        kv([['What changed', cur.description || pretty(cur.mutation || '-')], [pc.mutTitle, h('span', { class: 'mono' }, (cur.mutation || '-') + (cur.mutation_target ? ' @ ' + cur.mutation_target : ''))],
          ['Expectation', D.pair_kind_info[cur.kind] || ''],
          ['Reference answers', h('span', null, h('span', { class: 'answer' }, fmtAns(b.atype, b.ref)), ' → ', h('span', { class: 'answer' }, fmtAns(v.atype, v.ref)), ' ',
            h('span', { class: 'small muted' }, refChanged ? '(changed)' : '(unchanged)'))]])),
      h('section', { class: 'panel' }, h('div', { class: 'toolbar' }, h('h3', { style: 'margin:0' }, 'Compare the drawings'), seg), compare,
        h('div', { class: 'mgrid' }, qa(b, 'Base question'), qa(v, 'Variant question'))),
      SER.length ? h('section', { class: 'panel' }, h('h3', null, 'Model answers on both', anyMock(SER) ? mockBadge() : null),
        h('div', { class: 'scrollx' }, tableOf(['series', 'base answer', 'variant answer', 'pair outcome'], modelRows)))
        : h('section', { class: 'panel' }, h('p', { class: 'pending', style: 'margin:0' }, pc.pending())));
    return h('div', null, head, filters, resline, h('div', { class: 'split list' }, listEl, viewer));
  }
  function norm(atype, v) {
    if (v === null || v === undefined) return null;
    if (Array.isArray(v)) { var a = v.map(function (x) { return String(x).trim().toUpperCase(); }); return JSON.stringify(atype === 'label_set' ? a.sort() : a); }
    if (typeof v === 'string') { var sv = v.trim().toLowerCase(); if (atype === 'bool') return String(sv === 'yes' || sv === 'true'); return JSON.stringify(sv.toUpperCase()); }
    return JSON.stringify(v);
  }
  function pairOutcome(sr, p, T) {
    T = T || TASK;
    var rb = sr.results[p.base], rv = sr.results[p.variant];
    if (!rb || !rv) return 'missing';
    if (rb.c === true && rv.c === true) return 'both_correct';
    var nb = norm(T[p.base].atype, rb.p), nv = norm(T[p.variant].atype, rv.p);
    if (p.kind === 'sensitivity' && nb !== null && nb === nv) return 'sensitivity_failure';
    if (p.kind === 'invariance' && nb !== null && nv !== null && nb !== nv) return 'invariance_failure';
    return 'other_error';
  }

  // ------------------------------------------------------------------ results
  function cellsFrom(field) { return SERIES.map(function (sr) { return { label: sr.label, color: sr.color, mock: sr.mock, cells: sr.summary[field] || {} }; }); }
  function catsOf(field, labelFn) {
    var keys = uniq([].concat.apply([], SERIES.map(function (sr) { return Object.keys(sr.summary[field] || {}); })));
    keys = field === 'by_level' ? sortNum(keys) : keys.sort();
    return keys.map(function (k) { return { key: k, label: labelFn ? labelFn(k) : pretty(k) }; });
  }
  function viewResults() {
    var lede = 'Accuracy with 95% Wilson intervals by family, level and trap tag, response status, pair outcomes and cost.';
    if (!SERIES.length) return h('div', null, pageHead('Results', lede),
      h('section', { class: 'callout pending' }, h('h3', null, h('span', { class: 'status-dot', 'aria-hidden': 'true' }), 'Model results: ' + PENDING),
        h('p', null, 'No evaluation runs were included in this build. Rebuild with ', h('span', { class: 'mono' }, '--run RUN_DIR'), ' to add model results.')));
    var out = [pageHead('Results', lede, anyMock(SERIES) ? mockBadge() : null)];
    if (anyMock(SERIES)) out.push(h('section', { class: 'callout mock' }, h('p', null, h('b', null, 'Series marked MOCK'), ' were produced by a scripted mock provider to test the evaluation pipeline. Their numbers say nothing about any model.' +
      (REAL.length ? '' : ' Real-model results: ' + PENDING + '.'))));
    out.push(h('section', { class: 'panel' }, h('h3', null, 'Model series'),
      h('div', { class: 'tablewrap flat' }, tableOf(['series', 'provider', 'condition', 'prompt', 'tasks', 'accuracy', '95% CI', 'median latency', 'tokens in / out', 'est. cost', 'unmatched ids'],
        SERIES.map(function (sr) {
          var sm = sr.summary, o = sm.overall;
          return [seriesName(sr), sr.provider, sr.condition, sr.prompt_version || '—', o.n, pct(o.acc), '[' + pct(o.lo) + ', ' + pct(o.hi) + ']',
            sm.latency.median === null ? '—' : num(sm.latency.median, 2) + ' s', num(sm.input_tokens) + ' / ' + num(sm.output_tokens),
            sm.cost_usd === null ? '—' : '$' + num(sm.cost_usd, 4), sr.unmatched || 0];
        }), [4, 5, 7, 9, 10]))));

    var overallRows = SERIES.map(function (sr) { return { label: sr.label, color: sr.color, mock: sr.mock, cell: sr.summary.overall }; });
    out.push(h('section', { class: 'panel' }, h('h3', null, 'Overall accuracy', anyMock(SERIES) ? mockBadge() : null),
        h('div', { class: 'scrollx' }, forest(overallRows, { title: 'Overall accuracy per series' })),
        h('p', { class: 'note' }, 'Dot: accuracy over answered tasks. Line: 95% Wilson score interval. Hover a row for k/n.')));
    out.push(h('div', { class: 'grid2' },
      chartPanel('Trap-tagged vs untagged tasks (descriptive)', SERIES, barChart([{ key: 'trap', label: 'trap-tagged' }, { key: 'control', label: 'no trap tag' }], cellsFrom('trap_vs_control'), { xLabel: 'task group', title: 'Trap vs control' }),
        'Pooled across families, so answer distribution is confounded with trap status. The confirmatory test is the within-scene matched analysis under Matched traps.')));
    out.push(chartPanel('Accuracy by question family', SERIES, barChart(catsOf('by_family'), cellsFrom('by_family'), { xLabel: 'question family', title: 'Accuracy by family' })));
    out.push(h('div', { class: 'grid2' },
      chartPanel('Accuracy by difficulty level', SERIES, h('div', null, lineChart(catsOf('by_level', function (k) { return 'L' + k; }), cellsFrom('by_level'), { xLabel: 'difficulty level', title: 'Accuracy by level' }),
        SERIES.length > 1 ? valueTable(catsOf('by_level', function (k) { return 'L' + k; }), cellsFrom('by_level')) : null)),
      chartPanel('Accuracy by trap tag', SERIES, barChart(catsOf('by_trap_tag'), cellsFrom('by_trap_tag'), { xLabel: 'trap tag (tasks can carry several)', title: 'Accuracy by trap tag' }))));

    // image vs text-only: per model with both conditions
    var models = uniq(SERIES.map(function (x) { return x.provider + '|' + x.model; }));
    var both = models.filter(function (m) {
      var cs = SERIES.filter(function (x) { return x.provider + '|' + x.model === m; }).map(function (x) { return x.condition; });
      return cs.indexOf('image') >= 0 && cs.indexOf('text_only') >= 0;
    });
    if (both.length) {
      var condRows = [], condMock = false;
      both.forEach(function (m) {
        ['image', 'text_only'].forEach(function (cnd, i) {
          var sr = SERIES.filter(function (x) { return x.provider + '|' + x.model === m && x.condition === cnd; })[0];
          condMock = condMock || sr.mock;
          condRows.push({ label: m.split('|')[1] + (cnd === 'image' ? ' · with image' : ' · text only'), color: i ? '#E69F00' : '#0072B2', mock: sr.mock, cell: sr.summary.overall });
        });
      });
      out.push(h('section', { class: 'panel' }, h('h3', null, 'Image vs text-only: does the model need the picture?', condMock ? mockBadge() : null),
        h('div', { class: 'legend' }, h('span', null, h('span', { class: 'sw', style: 'background:#0072B2' }), 'with image'), h('span', null, h('span', { class: 'sw', style: 'background:#E69F00' }), 'text only (no image)')),
        h('div', { class: 'scrollx' }, forest(condRows, { title: 'Image vs text-only accuracy' })),
        h('p', { class: 'note' }, 'Text-only accuracy is the blind baseline: the same questions without the diagram. Lines: 95% Wilson interval.')));
    } else {
      out.push(h('div', { class: 'panel note' }, 'Image vs text-only comparison: no model has both an image run and a text_only run loaded.'));
    }

    // status breakdown
    var STATUS_COL = { ok: '#009E73', invalid: '#E69F00', refusal: '#CC79A7', api_error: '#D55E00', timeout: '#56B4E9' };
    var statuses = uniq([].concat.apply([], SERIES.map(function (sr) { return Object.keys(sr.summary.status); }))).sort();
    out.push(h('section', { class: 'panel' }, h('h3', null, 'Response status', anyMock(SERIES) ? mockBadge() : null),
      h('div', { class: 'legend' }, statuses.map(function (st) { return h('span', null, h('span', { class: 'sw', style: 'background:' + (STATUS_COL[st] || '#999') }), st); })),
      h('div', { class: 'scrollx' }, tableOf(['series', 'distribution', 'counts'], SERIES.map(function (sr) {
        var st = sr.summary.status, n = Object.keys(st).reduce(function (a, k) { return a + st[k]; }, 0) || 1;
        return [seriesName(sr), h('div', { class: 'barrow', role: 'img', 'aria-label': statuses.map(function (k) { return k + ' ' + (st[k] || 0); }).join(', ') },
          statuses.map(function (k) { return st[k] ? h('span', { style: 'width:' + (100 * st[k] / n) + '%;background:' + (STATUS_COL[k] || '#999'), title: k + ': ' + st[k] }) : null; })),
          statuses.map(function (k) { return k + ' ' + (st[k] || 0); }).join(' · ')];
      })))));

    // pair outcomes
    if ((D.pairs || []).length) {
      var oks = ['both_correct', 'sensitivity_failure', 'invariance_failure', 'other_error', 'missing'];
      out.push(h('section', { class: 'panel' }, h('h3', null, 'Counterfactual pair outcomes', anyMock(SERIES) ? mockBadge() : null),
        h('div', { class: 'scrollx' }, tableOf(['series'].concat(oks.map(pretty)), SERIES.map(function (sr) { return [seriesName(sr)].concat(oks.map(function (k) { return sr.summary.pair_outcomes[k] || 0; })); }), [1, 2, 3, 4, 5]))));
    }

    // latency / cost
    out.push(h('section', { class: 'panel' }, h('h3', null, 'Latency and cost', anyMock(SERIES) ? mockBadge() : null),
      h('div', { class: 'scrollx' }, tableOf(['series', 'n timed', 'mean latency', 'median', 'p90', 'input tokens', 'output tokens', 'est. cost (USD)'], SERIES.map(function (sr) {
        var l = sr.summary.latency;
        return [seriesName(sr), l.n, num(l.mean, 2), num(l.median, 2), num(l.p90, 2), num(sr.summary.input_tokens), num(sr.summary.output_tokens), sr.summary.cost_usd === null ? '—' : num(sr.summary.cost_usd, 4)];
      }), [1, 2, 3, 4, 5, 6, 7])),
      h('p', { class: 'note' }, 'Latency in seconds. Cost is the evaluation harness’s estimate, not an invoice.')));

    // metrics.json headline
    var seenRun = {};
    SERIES.forEach(function (sr) {
      if (!sr.metrics || seenRun[sr.run_id]) return;
      seenRun[sr.run_id] = true;
      var m = sr.metrics, flat = {};
      Object.keys(m).forEach(function (k) { if (m[k] === null || typeof m[k] !== 'object') flat[k] = m[k]; });
      if (m.overall && typeof m.overall === 'object') {
        Object.keys(m.overall).forEach(function (k) { var v = m.overall[k]; if (v === null || typeof v !== 'object') flat['overall.' + k] = v; });
      }
      var scal = Object.keys(flat).sort();
      out.push(h('details', { class: 'panel' }, h('summary', null, h('b', null, 'metrics.json — run '), h('span', { class: 'mono' }, sr.run_id), sr.mock ? mockBadge() : null),
        h('p', { class: 'note' }, 'Headline values as written by the evaluation harness (not recomputed here).'),
        scal.length ? kv(scal.map(function (k) { var v = flat[k]; return [pretty(k), typeof v === 'number' && v >= 0 && v <= 1 && /acc|rate|share/.test(k) ? pct(v) + ' (' + v + ')' : String(v)]; })) : null,
        h('details', null, h('summary', null, 'Full metrics.json'), h('pre', null, JSON.stringify(m, null, 2)))));
    });
    return h('div', null, out);
  }

  // ------------------------------------------------------------------ failures
  /* Sequential single-hue ramp (light -> dark) for error rates; text flips to white on dark cells. */
  var RAMP = ['#f1f5fa', '#d3e1f0', '#a9c4e2', '#7aa3d0', '#4f80bb', '#2f60a0', '#1b4f8f', '#0f3463'];
  function rampColor(x) { return RAMP[Math.min(RAMP.length - 1, Math.max(0, Math.floor(x * RAMP.length)))]; }
  function viewFailures() {
    var lede = 'Where a model goes wrong: filter wrong answers by family, level, trap tag and response status, and see which misreading would explain them.';
    if (!SERIES.length) return h('div', null, pageHead('Failure explorer', lede),
      h('section', { class: 'callout pending' }, h('h3', null, h('span', { class: 'status-dot', 'aria-hidden': 'true' }), 'Failure analysis: ' + PENDING),
        h('p', null, 'No evaluation runs were included in this build.')));
    var fs = state.fail;
    var sr = SERIES.filter(function (x) { return x.id === fs.series; })[0] || SERIES[0];
    function upd(k) { return function (v) { fs[k] = v; render(); }; }
    var answered = Object.keys(sr.results).sort();
    var fams = uniq(answered.map(function (tid) { return TASK[tid].family; })).sort();
    var levels = sortNum(uniq(answered.map(function (tid) { return String(TASK[tid].level); })));
    var traps = uniq([].concat.apply([], answered.map(function (tid) { return TASK[tid].traps; }))).sort();
    var statuses = uniq(answered.map(function (tid) { return sr.results[tid].s || 'ok'; })).sort();
    function pass(tid, skip) {
      var t = TASK[tid], r = sr.results[tid];
      if (!fs.nonok && r.s !== 'ok') return false;
      if (skip !== 'family' && fs.family && t.family !== fs.family) return false;
      if (skip !== 'level' && fs.level && String(t.level) !== fs.level) return false;
      if (fs.trap === '(none)' && t.traps.length) return false;
      if (fs.trap && fs.trap !== '(none)' && t.traps.indexOf(fs.trap) < 0) return false;
      if (fs.status && (r.s || 'ok') !== fs.status) return false;
      return true;
    }
    var wrong = answered.filter(function (tid) { return sr.results[tid].c === false && pass(tid); });
    var controls = h('div', { class: 'filters', role: 'search', 'aria-label': 'Failure filters' },
      select('Model series', SERIES.map(function (x) { return [x.id, x.label + (x.mock ? ' [MOCK]' : '')]; }), sr.id, upd('series')),
      select('Family', [['', 'all']].concat(fams.map(function (x) { return [x, x]; })), fs.family, upd('family')),
      select('Level', [['', 'all']].concat(levels.map(function (x) { return [x, 'L' + x]; })), fs.level, upd('level')),
      select('Trap tag', [['', 'any'], ['(none)', 'no trap tag']].concat(traps.map(function (x) { return [x, pretty(x)]; })), fs.trap, upd('trap')),
      select('Response status', [['', 'any']].concat(statuses.map(function (x) { return [x, x]; })), fs.status, upd('status')),
      select('Include', [['1', 'all wrong answers'], ['0', 'only parsed (status ok)']], fs.nonok ? '1' : '0', function (v) { fs.nonok = v === '1'; render(); }),
      select('Group by', [['family', 'question family'], ['trap', 'trap tag'], ['level', 'difficulty level'], ['explained', 'misreading attribution']], fs.group, upd('group')),
      h('button', { class: 'btn', type: 'button', onclick: function () { state.fail = { series: sr.id, group: fs.group, nonok: true, family: '', level: '', trap: '', status: '' }; render(); } }, 'Reset'));

    // error-rate heatmap: family x level, respecting the trap/status filters; a click filters to that cell
    var cellN = {}, cellW = {};
    answered.forEach(function (tid) {
      if (!pass(tid, 'family') || !pass(tid, 'level')) return;
      var t = TASK[tid], key = t.family + '|' + t.level;
      cellN[key] = (cellN[key] || 0) + 1;
      if (sr.results[tid].c === false) cellW[key] = (cellW[key] || 0) + 1;
    });
    var heat = h('table', { class: 'heat' },
      h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'family \\ level'), levels.map(function (l) { return h('th', { scope: 'col', class: 'num', style: 'text-align:center' }, 'L' + l); }))),
      h('tbody', null, fams.map(function (f) {
        return h('tr', null, h('th', { scope: 'row', style: 'position:static;border-bottom:1px solid var(--rule);font-weight:500' }, f), levels.map(function (l) {
          var key = f + '|' + l, n = cellN[key] || 0, w = cellW[key] || 0;
          if (!n) return h('td', { class: 'empty-cell' }, '·');
          var rate = w / n, dark = rate >= 0.5, on = fs.family === f && fs.level === l;
          return h('td', { class: 'cell' + (on ? ' on' : ''), tabindex: 0, role: 'button', 'aria-pressed': String(on),
            style: 'background:' + rampColor(rate) + ';color:' + (dark ? '#fff' : '#121a23'),
            'data-tip': f + ' · L' + l + ': ' + w + ' wrong of ' + n + ' answered (' + pct(rate) + ')' + (sr.mock ? ' [MOCK]' : ''),
            onclick: function () { if (on) { fs.family = ''; fs.level = ''; } else { fs.family = f; fs.level = l; } render(); },
            onkeydown: function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.click(); } } },
            pct(rate).replace('.0%', '%'), h('small', null, w + '/' + n));
        }));
      })));
    var heatPanel = h('section', { class: 'panel' }, h('h3', null, 'Error rate by family and level', sr.mock ? mockBadge() : null),
      h('div', { class: 'scrollx' }, heat),
      h('div', { class: 'toolbar', style: 'margin:8px 0 0' }, h('span', { class: 'ramp' }, '0%', h('span', { class: 'r', style: 'background:linear-gradient(90deg,' + RAMP.join(',') + ')' }), '100% wrong'),
        h('span', { class: 'note', style: 'margin:0' }, 'Cell: wrong / answered. Click a cell to filter the list below.')));

    var expl = {};
    wrong.forEach(function (tid) { (sr.results[tid].mis || []).forEach(function (op) { expl[op] = (expl[op] || 0) + 1; }); });
    var nExpl = wrong.filter(function (tid) { return (sr.results[tid].mis || []).length; }).length;
    var summary = h('section', { class: 'panel' }, h('h3', null, 'Misreading attribution', sr.mock ? mockBadge() : null),
      h('p', { style: 'margin-top:0' }, h('b', null, wrong.length), ' wrong answers match the filters; ', h('b', null, nExpl), ' (' + (wrong.length ? pct(nExpl / wrong.length) : '—') + ') exactly equal the answer a specific misreading would produce.'),
      hbars(OPS.map(function (op) { return [OP_SHORT[op] || pretty(op), expl[op] || 0]; }), wrong.length),
      h('p', { class: 'note' }, 'Computed at build time: a wrong answer is explained by misreading X when its normalised value equals the answer the solver computes under X. One answer can match several misreadings.'));

    var groups = {};
    wrong.forEach(function (tid) {
      var t = TASK[tid];
      var keys = fs.group === 'family' ? [t.family] : fs.group === 'trap' ? (t.traps.length ? t.traps.map(pretty) : ['(no trap)']) : fs.group === 'level' ? ['L' + t.level] : [(sr.results[tid].mis || []).length ? sr.results[tid].mis.map(pretty).join(' + ') : 'not explained'];
      keys.forEach(function (k) { (groups[k] = groups[k] || []).push(tid); });
    });
    var gkeys = Object.keys(groups).sort(function (a, b) { return groups[b].length - groups[a].length || (a < b ? -1 : 1); });
    var gpanels = gkeys.map(function (k, gi) {
      var ids = groups[k];
      return h('details', { class: 'panel', open: gi === 0 }, h('summary', null, h('b', null, k), ' · ' + ids.length + ' wrong'),
        h('div', { class: 'tablewrap' }, tableOf(['task', 'L', 'question', 'reference', 'model answer', 'status', 'attribution'], ids.map(function (tid) {
          var t = TASK[tid], r = sr.results[tid];
          return [h('a', { href: '#tasks/' + tid, class: 'mono' }, tid), t.level, t.q, h('span', { class: 'answer' }, fmtAns(t.atype, t.ref)),
            h('span', { class: 'answer bad' }, fmtAns(t.atype, r.p)), r.s,
            (r.mis || []).length ? r.mis.map(pretty).join(', ') : h('span', { class: 'na' }, 'not explained')];
        }), [1])));
    });
    return h('div', null, pageHead('Failure explorer', lede, sr.mock ? mockBadge() : null), controls,
      sr.mock ? h('section', { class: 'callout mock' }, h('p', null, h('b', null, 'MOCK series. '), 'These wrong answers come from a scripted mock provider used to test the pipeline: infrastructure test, not model performance.')) : null,
      h('div', { class: 'grid2' }, heatPanel, summary),
      h('h3', { class: 'section-title' }, 'Wrong answers by ' + ({ family: 'family', trap: 'trap tag', level: 'level', explained: 'misreading attribution' }[fs.group])),
      gpanels.length ? gpanels : h('div', { class: 'panel empty' }, 'No wrong answers match these filters.'));
  }

  // ------------------------------------------------------------------ reproducibility
  function viewRepro() {
    var ds = D.dataset, hs = ds.hashes || {}, c = ds.counts || {}, comp = ds.computed || {}, val = ds.validation || {};
    var sa = val.solver_agreement || {};
    var ident = panel('Dataset identity', kv([
      ['Dataset', (ds.name || '—') + (ds.split ? ' · split ' + ds.split : '')],
      ['Git commit', h('span', { class: 'hash' }, ds.git_sha || 'unknown')],
      ['Generator version', ds.generator_version || '—'], ['Schema version', ds.schema_version || '—'], ['Python', ds.python || '—'],
      ['Master seed', num(ds.master_seed)], ['Seed derivation', h('span', { class: 'small' }, ds.seed_derivation || '—')],
      ['Config SHA-256', h('span', { class: 'hash' }, ds.config_sha256 || '—')],
      ['Report schema', h('span', { class: 'mono' }, D.schema || '—')]]));
    var hashRows = Object.keys(hs).sort().map(function (k) { return [pretty(k), h('span', { class: 'hash' }, hs[k])]; });
    var hashes = panel('Manifest content hashes (SHA-256)', [hashRows.length ? tableOf(['artifact', 'sha-256'], hashRows) : h('p', { class: 'muted' }, 'No hashes in the manifest.'),
      h('p', { class: 'note' }, 'Regenerating with the same config and commit reproduces these hashes byte for byte; the report build is itself deterministic (byte-identical data.js and index.html).',
        [evLink('benchmark_regen_check.txt', 'regeneration check'), evLink(CROSS_EV, 'cross-platform check')].filter(Boolean).map(function (x) { return [' Evidence: ', x, '.']; }))]);

    var mgm = c.matched_groups || {}, mgc = comp.matched_groups || {}, mgi = comp.matched_incomplete || {};
    var ops = uniq(Object.keys(mgm).concat(Object.keys(mgc)).concat(Object.keys(mgi))).sort();
    var tot = [0, 0, 0];
    var mgRows = ops.map(function (op) { tot[0] += mgm[op] || 0; tot[1] += mgc[op] || 0; tot[2] += mgi[op] || 0; return [pretty(op), num(mgm[op] || 0), num(mgc[op] || 0), num(mgi[op] || 0)]; });
    if (mgRows.length) mgRows.push(['total', tot[0], tot[1], tot[2]]);
    var countRows = [['scenes', c.scenes], ['tasks (total)', c.tasks_total !== undefined ? c.tasks_total : comp.tasks], ['tasks accepted', c.tasks_accepted !== undefined ? c.tasks_accepted : comp.accepted],
      ['tasks quarantined', c.tasks_quarantined], ['tasks with a trap tag', c.with_traps !== undefined ? c.with_traps : comp.with_traps], ['counterfactual pairs', c.pairs]]
      .filter(function (r) { return r[1] !== undefined; }).map(function (r) { return [r[0], num(r[1])]; });
    var counts = panel('Counts', [tableOf(['quantity', 'manifest'], countRows, [1]),
      h('h4', null, 'Matched trap–control groups'),
      mgRows.length ? tableOf(['operator', 'manifest', 'complete in tasks', 'incomplete'], mgRows, [1, 2, 3], { totalLast: true }) : h('p', { class: 'muted' }, 'No matched groups.'),
      mgRows.length && tot[0] !== tot[1] ? h('p', { class: 'bad small' }, 'Manifest count differs from the complete groups found in tasks.jsonl.') : null]);

    var vs = val.summary;
    var rej = val.scene_rejections || {};
    var rejKeys = Object.keys(rej).sort(function (a, b) { return rej[b] - rej[a] || (a < b ? -1 : 1); });
    var vc = vs && vs.content || null;
    var checks = vc && vc.checks_run ? Object.keys(vc.checks_run).sort() : [];
    var failed = vc && vc.failed_checks ? Object.keys(vc.failed_checks).sort() : [];
    var valid = panel('Validation summary', [
      kv([['Solver agreement', sa.agree !== undefined ? sa.agree + ' / ' + sa.checked + ' tasks (Solver A on the scene graph vs independent Solver B on the rendered SVG)' : '—'],
        ['Quarantined tasks', String((val.quarantined || []).length)],
        vc ? ['Dataset validator', h('span', null, h('span', { class: vc.ok ? 'ok' : 'bad' }, vc.ok ? 'passed' : 'FAILED'), ' · ' + num(vc.n_issues) + ' issues · ', h('span', { class: 'mono small' }, vs.source))]
          : ['Dataset validator', h('span', { class: 'muted' }, 'no validation_summary.json in the evidence directory (run visuforge validate and pass --evidence)')]]),
      checks.length ? h('details', null, h('summary', null, 'Checks run (' + checks.length + ' kinds, ' + checks.reduce(function (a, k) { return a + vc.checks_run[k]; }, 0) + ' checks)'),
        tableOf(['check', 'count', 'failed'], checks.map(function (k) { return [pretty(k), vc.checks_run[k], (vc.failed_checks || {})[k] ? h('span', { class: 'bad' }, String(vc.failed_checks[k])) : '0']; }), [1, 2])) : null,
      failed.length ? h('p', { class: 'bad' }, 'Failed checks: ' + failed.join(', ')) : null,
      h('h4', null, 'Scene rejections (generator retries)'),
      rejKeys.length ? tableOf(['reason', 'count'], rejKeys.map(function (k) { return [k, rej[k]]; }), [1]) : h('p', { class: 'muted' }, 'None.'),
      h('p', { class: 'note' }, 'Rejected scenes never enter the dataset; they are regenerated from the next derived seed.')]);

    var pubHash = hs.public_tasks;
    var runs = SERIES.length ? panel('Run provenance', [h('div', { class: 'scrollx' }, tableOf(['series', 'run id', 'prompt', 'prompt sha', 'run commit', 'dataset hash'], SERIES.map(function (sr) {
      var mf = sr.manifest || {};
      var dh = mf.dataset_public_tasks_sha256;
      return [seriesName(sr), h('span', { class: 'mono' }, sr.run_id), sr.prompt_version || '—', h('span', { class: 'hash', title: mf.prompt_sha256 || '' }, short(mf.prompt_sha256)),
        h('span', { class: 'hash', title: mf.git_sha || '' }, short(mf.git_sha)),
        !dh ? h('span', { class: 'na' }, 'not recorded') : dh === pubHash ? h('span', { class: 'ok' }, '✓ matches') : h('span', { class: 'bad' }, '✗ different dataset')];
    }))), h('p', { class: 'note' }, '“dataset hash” compares the run’s recorded public-task hash with this dataset’s manifest.')])
      : panel('Run provenance', h('p', { class: 'pending', style: 'margin:0' }, 'No runs loaded: ' + PENDING + '.'));

    var rb = V.rust, rc = V.rust_challenge, xp = V.cross_platform, fm = V.faults;
    var vrow = function (label, x, name) { return [label, x ? h('span', null, h('b', null, x), name ? [' · ', evLink(name, name) || h('span', { class: 'mono small' }, name)] : null) : h('span', { class: 'muted' }, 'no evidence file in this build')]; };
    var verif = panel('Independent verification', [kv([
      vrow('Solver A vs Solver B (Python)', sa.checked ? sa.agree + ' / ' + sa.checked + ' agree' : null, null),
      vrow('Rust verifier, benchmark', rb ? rb.agree + ' / ' + rb.tasks + ' agree (' + num(rb.disagree) + ' disagree, ' + num(rb.undefined) + ' undefined, ' + num(rb.errors) + ' errors)' : null, rb && rb.source),
      CH ? vrow('Rust verifier, challenge', rc ? rc.agree + ' / ' + rc.tasks + ' agree' : null, rc && rc.source) : null,
      vrow('Injected faults detected', fm ? fm.detected + ' / ' + fm.total : null, fm && fm.source),
      vrow('Docker cross-platform hashes', xp ? xp.match + ' / ' + xp.checks + ' MATCH' + (xp.platforms.length ? ' (' + xp.platforms.join('; ') + ')' : '') : null, xp && xp.source)]),
      h('p', { class: 'note' }, 'Copied from the evidence files at build time. The three answer engines share one structural input and none reads the PNG: “verified” means verified against the SVG and scene (see the limitations index below).')], { class: 'panel', id: 'rp-verification' });
    var LI = D.limitations;
    var lim = LI ? panel('Known limitations and audit findings', [
      h('p', { class: 'note', style: 'margin-top:0' }, 'Index of the finding tables in ', h('span', { class: 'mono' }, 'docs/' + LI.source), ' (titles and statuses only; the file is authoritative and holds the evidence for each item).'),
      LI.sections.map(function (sec) {
        return h('div', null, h('h4', null, sec.title), h('div', { class: 'scrollx' }, tableOf(['ID', 'finding', 'status'], sec.items.map(function (x) {
          return [h('b', { class: 'mono' }, x.id), x.title, h('span', { class: /open/.test(x.status) ? 'bad' : /fixed/.test(x.status) ? 'ok' : null }, x.status)];
        }))));
      })], { class: 'panel', id: 'rp-limitations' }) : null;
    var cfg = panel('Generation config', h('details', null, h('summary', null, 'Show config used to generate this dataset'), h('pre', null, JSON.stringify(ds.config || {}, null, 2))));
    return h('div', null, pageHead('Reproducibility', 'Everything needed to regenerate and verify this benchmark: commit, generator, config and content hashes, independent verification, validation, run provenance and the known limitations.'),
      h('div', { class: 'grid2' }, ident, counts), hashes, verif, validationKinds(), h('div', { class: 'grid2' }, valid, h('div', null, runs, cfg)), lim);
  }

  // ------------------------------------------------------------------ evidence
  function jsonView(v) {
    if (Array.isArray(v) && v.length && v.every(function (r) { return r && typeof r === 'object' && !Array.isArray(r); })) {
      var cols = uniq([].concat.apply([], v.map(Object.keys)));
      if (cols.length <= 14) {
        return h('div', { class: 'tablewrap' }, tableOf(cols, v.map(function (r) {
          return cols.map(function (c) { var x = r[c]; return x === undefined ? '' : typeof x === 'object' ? JSON.stringify(x) : String(x); });
        })));
      }
    }
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      var keys = Object.keys(v);
      var scal = keys.filter(function (k) { return v[k] === null || typeof v[k] !== 'object'; });
      var rest = keys.filter(function (k) { return scal.indexOf(k) < 0; });
      return h('div', null, scal.length ? kv(scal.map(function (k) { return [k, String(v[k])]; })) : null,
        rest.map(function (k) { return h('div', null, h('h4', null, k), jsonView(v[k])); }));
    }
    return h('pre', null, JSON.stringify(v, null, 2));
  }
  function viewEvidence() {
    var E = D.evidence || [];
    var ds = D.dataset, sa = ds.validation.solver_agreement || {};
    var out = [pageHead('Validation evidence', 'Raw validation artefacts bundled with this build (logs, fault-injection matrix, validator output).'),
      h('section', { class: 'panel' }, h('h3', null, 'From the dataset build'),
        kv([['Solver agreement', sa.agree !== undefined ? sa.agree + ' / ' + sa.checked : '—'],
          ['Quarantined tasks', String((ds.validation.quarantined || []).length)],
          ['Rejected scene examples', String((ds.validation.rejected_scene_examples || []).length)]]),
        (ds.validation.rejected_scene_examples || []).length ? h('details', null, h('summary', null, 'Rejected scene examples'), h('pre', null, JSON.stringify(ds.validation.rejected_scene_examples, null, 1))) : null)];
    if (!E.length) out.push(h('div', { class: 'panel empty' }, 'No evidence directory was included in this build (pass --evidence DIR).'));
    E.forEach(function (it) {
      out.push(h('details', { class: 'panel', id: 'ev-' + it.name, open: E.length <= 4 || state.ev === it.name }, h('summary', null, h('span', { class: 'mono' }, it.name), it.truncated ? h('span', { class: 'muted' }, ' (truncated)') : null),
        it.kind === 'json' ? jsonView(it.content) : it.kind === 'text' ? h('pre', null, it.content)
          : it.kind === 'withheld' ? h('p', { class: 'muted' }, 'Withheld: this file is marked do-not-open (for example a blind audit answer key), so its ' + it.size + ' bytes are not embedded in the report.')
          : h('p', { class: 'muted' }, 'Binary file, ' + it.size + ' bytes (not shown).')));
    });
    return h('div', null, out);
  }

  // ------------------------------------------------------------------ evidence tiers
  function methodLink(id, text) {
    var has = ME && ME.sections.some(function (x) { return x.id === id; });
    return has ? h('a', { href: '#method/' + id }, text) : h('span', { title: 'docs/methodology.md' }, text);
  }
  function tierChip(tier) { return h('span', { class: 'tier tier-' + tier }, TIERS[tier].label); }
  function tierLine(tier) {
    var t = TIERS[tier];
    return h('div', { class: 'tierline tier-' + tier, role: 'note' }, tierChip(tier), h('span', null, t.desc),
      h('span', { class: 'refs' }, t.refs.map(function (r, i) { return [i ? ' · ' : '', methodLink(r[0], r[1])]; })));
  }
  function tierBanner() {
    var views = { confirmatory: [['tasks', 'Tasks'], ['matched', 'Matched traps'], ['pairs', 'Counterfactuals'], ['results', 'Results']],
      supplementary: CH ? [['challenge', 'Directional challenge']] : [], exploratory: (BL ? [['baselines', 'Shortcut baselines']] : []).concat([['failures', 'Failures']]) };
    return h('section', { class: 'tiers', 'aria-label': 'Evidence tiers' },
      h('h3', null, 'Three evidence tiers, never pooled'),
      h('div', { class: 'tiergrid' }, ['confirmatory', 'supplementary', 'exploratory'].map(function (k) {
        var t = TIERS[k];
        return h('div', { class: 'tiercol tier-' + k }, tierChip(k), h('p', null, t.desc),
          h('p', { class: 'small' }, 'Methodology: ', t.refs.map(function (r, i) { return [i ? ' · ' : '', methodLink(r[0], r[1])]; })),
          views[k].length ? h('p', { class: 'small' }, 'Views: ', views[k].map(function (v, i) { return [i ? ' · ' : '', h('a', { href: '#' + v[0] }, v[1])]; }))
            : h('p', { class: 'small muted' }, 'Not included in this build.'));
      })));
  }

  // ------------------------------------------------------------------ methodology (snapshot of the linked sections)
  function mdInline(text) {
    return text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).map(function (part) {
      if (/^`[^`]+`$/.test(part)) return h('code', null, part.slice(1, -1));
      if (/^\*\*[^*]+\*\*$/.test(part)) return h('b', null, part.slice(2, -2));
      return part;
    });
  }
  function mdBlocks(text) {
    var out = [], lines = text.split('\n'), i = 0;
    while (i < lines.length) {
      var ln = lines[i];
      if (!ln.trim()) { i++; continue; }
      var hm = /^(#{2,6})\s+(.*)$/.exec(ln);
      if (hm) { out.push(h('h4', null, mdInline(hm[2]))); i++; continue; }
      if (/^\s*\|/.test(ln)) {
        var tb = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) tb.push(lines[i++]);
        out.push(h('pre', null, tb.join('\n'))); continue;
      }
      if (/^\s*(- |\d+\. )/.test(ln)) {
        var ordered = /^\s*\d+\. /.test(ln), items = [];
        while (i < lines.length && lines[i].trim()) {
          if (/^\s*(- |\d+\. )/.test(lines[i]) && !/^\s{4,}/.test(lines[i])) items.push(lines[i].replace(/^\s*(- |\d+\. )/, ''));
          else if (items.length) items[items.length - 1] += ' ' + lines[i].trim();
          i++;
        }
        out.push(h(ordered ? 'ol' : 'ul', null, items.map(function (x) { return h('li', null, mdInline(x)); }))); continue;
      }
      var para = [];
      while (i < lines.length && lines[i].trim() && !/^(#{2,6}\s|\s*\||\s*- |\s*\d+\. )/.test(lines[i])) para.push(lines[i++].trim());
      out.push(h('p', null, mdInline(para.join(' '))));
    }
    return out;
  }
  function viewMethod() {
    var out = [pageHead('Methodology (linked sections)', 'A build-time snapshot of the sections of ' + ME.source + ' that the evidence tiers refer to. The repository file is authoritative.'), tierBanner()];
    out.push(h('nav', { class: 'filters', 'aria-label': 'Sections' }, ME.sections.map(function (x) { return h('a', { class: 'btn', href: '#method/' + x.id }, '§' + x.id); })));
    ME.sections.forEach(function (x) {
      out.push(h('section', { class: 'panel md', id: 'msec-' + x.id, 'aria-current': state.msec === x.id ? 'true' : null }, h('h3', null, x.title), mdBlocks(x.text)));
    });
    return h('div', null, out);
  }

  // ------------------------------------------------------------------ exploratory: deterministic shortcut baselines (§11b.3 item 3)
  var BL_LABEL = { layout_prior: 'Layout prior (arrow-blind, west → east)', ltr_ignore_closed: 'Left-to-right, ignores closed valves',
    undirected: 'Undirected connectivity', spatial_proximity: 'Spatial proximity', majority: 'Per-family majority answer (dev-fitted)',
    question_only: 'Question only (dev-fitted)', legend_inclusive: 'Legend-inclusive counter' };
  function blName(b) { return BL_LABEL[b] || pretty(b); }
  function frac(c) { return c && c.n ? c.k + '/' + c.n : 'N/A'; }
  function heatCell(c) {
    if (!c || !c.n) return h('span', { class: 'na' }, 'N/A');
    return h('span', { class: 'heat-v', style: 'background:rgba(27,79,143,' + (0.06 + 0.3 * c.acc).toFixed(3) + ')', title: pct(c.acc) + ' (' + c.k + '/' + c.n + '), 95% CI ' + pct(c.lo) + '–' + pct(c.hi) },
      h('b', null, c.k + '/' + c.n), h('small', null, ' ' + pct(c.acc)));
  }
  function blTable(groups, names, labelFn) {
    var keys = Object.keys(groups);
    return h('div', { class: 'scrollx' }, tableOf(['group'].concat(names.map(function (b) { return h('span', { title: blName(b) }, pretty(b)); })), keys.map(function (g) {
      return [labelFn ? labelFn(g) : pretty(g)].concat(names.map(function (b) { return heatCell(groups[g][b]); }));
    }), names.map(function (_, i) { return i + 1; }), null));
  }
  function majorityNo(fitted) {
    var mt = (fitted && fitted.majority_table) || {};
    return Object.keys(mt).sort().filter(function (f) { return mt[f] === false || (Array.isArray(mt[f]) && !mt[f].length); })
      .map(function (f) { return f + ' → ' + (mt[f] === false ? '“no”' : '“none”'); });
  }
  function viewBaselines() {
    var names = BL.baselines, T = BL.tables || {}, M = BL.matched;
    var head = pageHead('Shortcut baselines', 'Fixed programs run on the benchmark scene files: idealised readers that skip one part of the drawing (arrowheads, valve states, the image itself). They measure what the dataset lets a shortcut get right. They are dataset properties, not model results.');
    var out = [head, h('div', { class: 'callout xp', role: 'note' }, h('b', null, 'EXPLORATORY — dataset properties, not model results. '),
      'No model is involved. Where a model later agrees with a baseline, that is behavioural agreement only, never evidence of the model’s strategy (', methodLink('11b.3', '§11b.3 item 3'), ').')];

    // key finding, every number read from the baselines JSON
    var idg = M && M.subsets.ignore_direction, oth = M && M.subsets.not_ignore_direction;
    var lpM = idg && idg.layout_prior, ds = (T.by_trap_tag || {}).ignore_direction || (T.direction_sensitive || {}).direction_sensitive || {};
    var lpT = ds.layout_prior, mjT = ds.majority, undT = ds.undirected;
    if (lpM && lpT) {
      var tie = mjT && mjT.k === lpT.k && mjT.n === lpT.n;
      var kpi = function (v, k, sub) { return h('div', { role: 'listitem' }, h('div', { class: 'v' }, v, sub ? h('small', null, sub) : null), h('div', { class: 'k' }, k)); };
      var mno = majorityNo(BL.fitted);
      out.push(h('section', { class: 'callout keyfind', 'aria-labelledby': 'kf-h' },
        h('h3', { id: 'kf-h' }, 'Key finding: an arrow-blind reader passes every ignore_direction matched group'),
        h('div', { class: 'spec', role: 'list', 'aria-label': 'Key numbers' },
          kpi(lpM.members.k + '/' + lpM.members.n, 'layout-prior reader on the members of the ' + lpM.groups + ' ignore_direction matched groups', lpM.both + '/' + lpM.groups + ' groups'),
          kpi(lpT.k + '/' + lpT.n, 'layout-prior reader on all ignore_direction-tagged tasks', pct(lpT.acc)),
          mjT ? kpi(mjT.k + '/' + mjT.n, 'majority answer (' + (mno.length ? mno.join(', ') : 'see table') + ')' + (tie ? ' — ties the layout prior' : ''), pct(mjT.acc)) : null,
          undT ? kpi(undT.k + '/' + undT.n, 'undirected reader on the same tasks (reads pipes both ways)', pct(undT.acc)) : null),
        h('p', null, 'The benchmark’s pipes almost all run west to east, so assuming left-to-right flow reproduces the arrowheads. For these groups the confirmatory H3 test therefore measures whether a model treats pipes as one-way rather than undirected; it does not show arrow reading (', methodLink('11b.3', '§11b.3 item 1'), '). Arrow reading is tested only by the ', CH ? h('a', { href: '#challenge' }, 'Directional challenge') : 'Directional challenge', ' (supplementary).'),
        tie ? h('p', { class: 'small muted' }, 'Because always answering “no”/“none” ties the layout prior on these tasks, direction-sensitive accuracy is compared with the majority baseline, not with 0.5.') : null));
    }

    // matched groups: ignore_direction (11) vs the other operators (26)
    if (M) {
      var subs = [['ignore_direction', 'ignore_direction groups'], ['not_ignore_direction', 'other operators'], ['all', 'all groups']].filter(function (x) { return M.subsets[x[0]]; });
      var useNames = names.filter(function (b) { return subs.some(function (x) { var c = M.subsets[x[0]][b]; return c && c.members && c.members.n; }); });
      var nG = function (k) { var any = M.subsets[k][useNames[0]]; return any ? any.n_groups : '?'; };
      var cats = subs.map(function (x) { return { key: x[0], label: x[1] + ' (' + nG(x[0]) + ')' }; });
      var ser = useNames.map(function (b, i) {
        var cells = {}; subs.forEach(function (x) { var c = M.subsets[x[0]][b]; if (c) cells[x[0]] = c.members; });
        return { label: blName(b), color: PALETTE[i % PALETTE.length], cells: cells };
      });
      var rows = [];
      useNames.forEach(function (b) {
        rows.push([h('span', null, h('span', { class: 'sw', style: 'display:inline-block;width:10px;height:10px;margin-right:6px;background:' + PALETTE[useNames.indexOf(b) % PALETTE.length] }), blName(b))].concat(subs.map(function (x) {
          var c = M.subsets[x[0]][b];
          return c ? h('span', null, h('b', null, frac(c.members)), h('span', { class: 'small muted' }, ' members · ' + c.both + '/' + c.groups + ' groups · b ' + c.b + ', c ' + c.c)) : '—';
        })));
      });
      out.push(h('h3', { class: 'section-title' }, 'Matched trap–control groups'),
        h('section', { class: 'panel' }, h('h3', null, 'Members answered correctly: ignore_direction groups vs the other operators'),
          h('div', { class: 'legend' }, ser.map(function (x) { return h('span', null, h('span', { class: 'sw', style: 'background:' + x.color }), x.label); })),
          h('div', { class: 'scrollx' }, barChart(cats, ser, { title: 'Baseline accuracy on matched-group members', yLabel: 'members correct' })),
          h('div', { class: 'scrollx' }, tableOf(['baseline'].concat(cats.map(function (c) { return c.label; })), rows)),
          h('p', { class: 'note' }, 'b = control right and trap wrong, c = trap right and control wrong: what each reader would contribute to the H3 McNemar test. Whiskers: 95% Wilson interval. ' + (M.n_groups || '?') + ' complete groups, ' + (M.incomplete || 0) + ' incomplete.')));
      if (M.per_group && M.per_group.length) {
        var gn = useNames;
        var body = [];
        var lastOp = null;
        M.per_group.forEach(function (g) {
          if (g.operator !== lastOp) { lastOp = g.operator; body.push(h('tr', null, h('th', { colspan: gn.length + 2, scope: 'colgroup', class: 'grouprow' }, (OP_SHORT[g.operator] || pretty(g.operator)) + ' · ' + M.per_group.filter(function (x) { return x.operator === g.operator; }).length + ' groups'))); }
          body.push(h('tr', null, h('td', { class: 'mono small' }, MGI[g.group_id] ? h('a', { href: '#matched/' + g.group_id }, g.group_id) : g.group_id),
            h('td', { class: 'small' }, (g.family || '') + ' L' + (g.level || '?')),
            gn.map(function (b) {
              var t = g.trap_ok[b], c = g.control_ok[b];
              var mk = function (v, role) { return v === true ? h('span', { class: 'mark ok', title: role + ' correct' }, '✓') : v === false ? h('span', { class: 'mark bad', title: role + ' wrong' }, '✗') : h('span', { class: 'mark na', title: role + ': N/A' }, '·'); };
              return h('td', { class: 'pm', 'aria-label': b + ': trap ' + t + ', control ' + c }, mk(t, 'trap'), mk(c, 'control'));
            })));
        });
        out.push(h('details', { class: 'panel' }, h('summary', null, 'Per group: trap and control member for each baseline (' + M.per_group.length + ' groups)'),
          h('p', { class: 'note' }, 'Each cell: trap member, then control member. ✓ correct, ✗ wrong.'),
          h('div', { class: 'tablewrap' }, h('table', { class: 'compact' },
            h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'group'), h('th', { scope: 'col' }, 'task'), gn.map(function (b) { return h('th', { scope: 'col', title: blName(b) }, pretty(b)); }))),
            h('tbody', null, body)))));
      }
    }

    // breakdowns
    out.push(h('h3', { class: 'section-title' }, 'Accuracy by group'));
    var TT = [['overall', 'Overall', null], ['by_trap_tag', 'By trap tag (tasks may carry several)', null], ['by_family', 'By family', null],
      ['direction_sensitive', 'Direction-sensitive graph tasks (tag ignore_direction)', function (g) { return g === 'not' ? 'not direction-sensitive' : pretty(g); }],
      ['by_level', 'By difficulty level', function (g) { return 'L' + g; }], ['scene_has_non_eastward_pipe', 'Graph tasks by whether the scene draws a non-eastward pipe', null],
      ['by_count_target', 'Count tasks by target', null]];
    TT.forEach(function (x, i) {
      if (!T[x[0]] || !Object.keys(T[x[0]]).length) return;
      var body2 = [blTable(T[x[0]], names, x[2])];
      out.push(i < 4 ? panel(x[1], body2) : h('details', { class: 'panel' }, h('summary', null, x[1]), body2));
    });
    if (BL.pairs) {
      var pk = Object.keys(BL.pairs).sort();
      out.push(h('details', { class: 'panel' }, h('summary', null, 'Counterfactual pairs'),
        h('div', { class: 'scrollx' }, tableOf(['pairs', 'baseline', 'both correct', 'identical answers', 'member accuracy'], [].concat.apply([], pk.map(function (k) {
          return names.filter(function (b) { var v = BL.pairs[k][b]; return v && v.n_pairs_applicable; }).map(function (b) {
            var v = BL.pairs[k][b];
            return [pretty(k), pretty(b), v.both_correct + '/' + v.n_pairs_applicable, String(v.identical_answers), pct(v.member_accuracy)];
          });
        })), [2, 3, 4]))));
    }
    var dsn = BL.dataset || {}, fit = BL.fitted || {};
    out.push(h('h3', { class: 'section-title' }, 'Definitions and source'), h('div', { class: 'grid2' },
      panel('Baselines', [kv(names.map(function (b) { return [h('span', { class: 'mono' }, b), blName(b)]; })),
        h('p', { class: 'note' }, 'Full definitions: module docstring of src/visuforge/shortcuts/baselines.py.')]),
      panel('Source', [kv([['File', h('span', { class: 'mono' }, BL.source)], ['Dataset', (dsn.path || '—') + (dsn.split ? ' (' + dsn.split + ' split)' : '')],
        ['Tasks / scenes', num(dsn.n_tasks) + ' / ' + num(dsn.n_scenes)], ['Private tasks SHA-256', h('span', { class: 'hash' }, dsn.private_tasks_sha256 || '—')],
        ['Fitted baselines', (fit.path || '—') + (fit.split ? ' (' + fit.split + ')' : '') + (fit.in_sample === false ? ', out-of-sample' : fit.in_sample ? ', in-sample' : '')]].concat(
        Object.keys(BL.definitions || {}).sort().map(function (k) { return [pretty(k), String(BL.definitions[k])]; }))),
        h('p', { class: 'note' }, BL.role || '')])));
    return h('div', null, out);
  }

  // ------------------------------------------------------------------ supplementary: Directional Shortcut Challenge (§14)
  var PTYPE_LABEL = { reverse_query: 'Reverse query', reverse_pipe: 'Reversed arrowhead (reverse_pipe)', reorient: 'Reorient (mirrored / rotated)' };
  var PTYPE_INFO = { reverse_query: 'Same image, the question asked both ways (A → B and B → A). One answer is yes, the other no; only the arrowheads decide.',
    reverse_pipe: 'Sensitivity pair: one arrowhead on the asked route is reversed and only its pixels change. The answer flips yes → no; an arrow-blind reader answers both the same.',
    reorient: 'Invariance pair: identical graph, labels and states, with every band mirrored (E↔W, S↔N) or rotated. The answer is unchanged; a layout-prior reader changes it.' };
  var ORIENT = { E: ['→', 'left to right'], W: ['←', 'right to left (mirrored)'], S: ['↓', 'top to bottom (rotated)'], N: ['↑', 'bottom to top (rotated)'] };
  var READER_LABEL = { layout_E: 'Layout prior W→E (the audit’s reader)', layout_W: 'Layout prior E→W', layout_S: 'Layout prior N→S', layout_N: 'Layout prior S→N',
    ltr_ignore_closed: 'W→E traversal ignoring closed valves', undirected: 'Undirected connectivity', spatial_proximity: 'Spatial proximity',
    dominant_arrow_direction: 'Dominant arrow direction (glance reader)', lone_tank_source: 'Lone tank is the source', majority_dev: 'Majority answer (fitted on dev)',
    majority_in_sample: 'Majority answer (fitted in-sample)', question_only: 'Question only', always_yes_or_nonempty: 'Always yes / non-empty', always_no_or_none: 'Always no / none',
    per_band_orientation_oracle: 'Per-band orientation oracle (reads one arrow per band)', per_scene_best_orientation: 'Per-scene best orientation (hindsight)' };
  function readerName(r) { return READER_LABEL[r] || pretty(r); }
  function bandChip(b) {
    var o = ORIENT[b.orient] || ['?', b.orient];
    return h('span', { class: 'band', title: 'flows ' + o[1] + '; fan-' + b.fan + '; ' + b.shape }, h('b', null, o[0]), ' ' + b.orient + ' · ' + b.fan + ' · ' + b.shape);
  }
  var PC_CH = { P: CH ? CH.pairs : [], T: CTASK, SC: CH ? CH.scenes : {}, SER: CSER,
    st: function () { return state.cpf; }, reset: function (st) { state.cpf = { kind: '', mutation: '', series: st.series, outcome: '' }; },
    route: 'challenge/pairs', key: 'cpair', cur: function () { return state.ch.pair; },
    taskHref: function (id) { var t = CTASK[id]; return '#challenge/images/' + (t ? t.scene : ''); },
    mutTitle: 'Pair type', mutLabel: function (m) { return PTYPE_LABEL[m] || pretty(m); },
    pending: function () { return 'Model answers: ' + CH.pending_text + '.'; } };
  function chPending() { return h('span', { class: 'pending' }, CH.pending_text); }
  function s1Verdict(x, sr) {
    if (sr.mock) return h('span', { class: 'na' }, 'no verdict (MOCK)');
    if (!x.complete) return h('span', { class: 'na' }, 'incomplete run: no S1 verdict');
    return x.above_chance ? h('span', { class: 'ok' }, 'above chance (§14 rule)') : h('span', { class: 'muted' }, 'not distinguishable from shortcut readers');
  }
  function challengeResults() {
    if (!CSER.length) {
      return h('section', { class: 'callout pending', 'aria-labelledby': 'chres-h' },
        h('h3', { id: 'chres-h' }, h('span', { class: 'status-dot', 'aria-hidden': 'true' }), 'Model results: ' + CH.pending_text),
        h('p', null, 'No challenge run was passed to this build, so no model number appears anywhere in this view. The protocol (S1: accuracy on the ' + CH.n_direction_sensitive + ' direction-sensitive tasks, one-sided exact binomial test against 0.5; S2: pairs with both members correct) was committed before any model request (', methodLink('14', '§14'), ').'),
        h('p', { class: 'small muted' }, 'Add a run explicitly with ', h('span', { class: 'mono' }, 'visuforge report build --challenge-run RUN_DIR'), '.'));
    }
    var mock = anyMock(CSER);
    var rows = CSER.map(function (sr) {
      var x = sr.s14.s1, s2 = sr.s14.s2;
      return [seriesName(sr), h('span', null, h('b', null, x.k + '/' + x.n), ' ' + pct(x.acc) + ' [' + pct(x.lo) + ', ' + pct(x.hi) + ']'), pval(x.p), s1Verdict(x, sr)]
        .concat(CH.pair_types.map(function (pt) { var c = s2[pt]; return c ? c.both + '/' + c.n_pairs : '—'; }))
        .concat([x.answered + '/' + x.n + (x.nonterminal ? ' (' + x.nonterminal + ' non-terminal)' : '')]);
    });
    return h('section', { class: 'callout' + (mock ? ' mock' : ''), 'aria-labelledby': 'chres-h' },
      h('h3', { id: 'chres-h' }, 'Model results on the challenge (supplementary, §14)', mock ? mockBadge() : null),
      h('div', { class: 'scrollx' }, tableOf(['series', 'S1 direction-sensitive (95% CI)', 'one-sided p vs 0.5', 'S1 reading'].concat(CH.pair_types.map(function (pt) { return 'S2 ' + (PTYPE_LABEL[pt] || pt).split(' (')[0].toLowerCase() + ' both right'; })).concat(['answered']), rows, [2])),
      h('p', { class: 'small' }, 'Non-ok rows count wrong. “Above chance” needs p < 0.05 on a complete run (≥ 24/36). Never pooled with H1–H4.'));
  }
  function viewChallenge() {
    var g = CH.gate, sub = state.ch.sub;
    var ptCount = {}; CH.pairs.forEach(function (p) { ptCount[p.ptype] = (ptCount[p.ptype] || 0) + 1; });
    var head = pageHead('Directional Shortcut Challenge', 'A separate 40-task set built so that ignoring arrowheads cannot pay off: each image holds two subsystems that flow in opposite directions (left/right or up/down), so no single layout direction is correct.');
    var kpi = function (v, k, sub2) { return h('div', { role: 'listitem' }, h('div', { class: 'v' }, v, sub2 ? h('small', null, sub2) : null), h('div', { class: 'k' }, k)); };
    var tiles = h('div', { class: 'spec', role: 'list', 'aria-label': 'Challenge at a glance' },
      kpi(CH.tasks.length, 'tasks'), kpi(CH.images.length, 'images'), kpi(CH.n_direction_sensitive, 'direction-sensitive tasks'),
      kpi(CH.pairs.length, 'pairs', CH.pair_types.map(function (pt) { return (ptCount[pt] || 0); }).join(' + ')),
      g ? kpi(g.pass ? 'PASS' : 'FAIL', 'shortcut gate: every gated reader ≤ ' + pct(g.threshold).replace('.0%', '%')) : kpi('—', 'no gate JSON in this build'),
      kpi(CH.solver_agreement && CH.solver_agreement.checked ? CH.solver_agreement.agree + '/' + CH.solver_agreement.checked : '—', 'Solver A / Solver B agreement', V.rust_challenge ? 'Rust ' + V.rust_challenge.agree + '/' + V.rust_challenge.tasks : null));
    var subs = [['images', 'Images (' + CH.images.length + ')'], ['pairs', 'Pairs (' + CH.pairs.length + ')'], ['gate', 'Shortcut gate']];
    var seg = h('div', { class: 'seg subnav', role: 'group', 'aria-label': 'Challenge sections' }, subs.map(function (x) {
      return h('button', { type: 'button', 'aria-pressed': String(sub === x[0]), onclick: function () { go('challenge/' + x[0]); } }, x[1]);
    }));
    var body = sub === 'pairs' ? challengePairs(ptCount) : sub === 'gate' ? challengeGate() : challengeImages();
    return h('div', null, head, challengeResults(), tiles, seg, body);
  }
  function challengeImages() {
    var IM = CH.images;
    var cur = IM.filter(function (x) { return x.scene === state.ch.img; })[0] || IM[0];
    var listEl = h('div', { class: 'listcol keepscroll', 'aria-label': 'Images' }, IM.map(function (x) {
      return h('button', { class: 'listbtn', type: 'button', 'data-id': x.scene, 'aria-current': String(x === cur), onclick: function () { go('challenge/images/' + x.scene); } },
        h('div', null, h('span', { class: 'mono' }, x.scene), h('span', { class: 'small muted' }, ' · ' + x.tasks.length + ' task' + (x.tasks.length > 1 ? 's' : ''))),
        h('div', { class: 'row2' }, x.bands.map(bandChip)),
        h('div', { class: 'row2 small muted' }, x.role === 'main' ? 'main scene' : 'pair ' + x.role, x.ptypes.length ? ' · ' + x.ptypes.map(function (p) { return (PTYPE_LABEL[p] || p).split(' (')[0].toLowerCase(); }).join(', ') : ''));
    }));
    var tasks = cur.tasks.map(function (id) { return CTASK[id]; });
    var selT = tasks.filter(function (t) { return t.id === state.ch.task; })[0] || null;
    var marks = selT ? taskMarks(selT) : { entities: [] };
    var ins = inspector({ key: 'cimg', src: cur.img, alt: 'Challenge diagram ' + cur.scene, scene: cur.scene, geo: CH.scenes[cur.scene] || null, marks: marks, focusLabel: selT ? 'Entities of the selected question' : null });
    var bandsPanel = h('div', { class: 'bandgrid' }, cur.bands.map(function (b, i) {
      var o = ORIENT[b.orient] || ['?', b.orient];
      return h('div', { class: 'bandcard' }, h('div', { class: 'bandarrow', 'aria-hidden': 'true' }, o[0]),
        h('div', null, h('b', null, (cur.bands.length === 2 ? (i ? 'Right half' : 'Left half') : 'Band ' + (i + 1)) + ': ' + b.orient), h('div', { class: 'small' }, 'flows ' + o[1]),
          h('div', { class: 'small muted' }, (b.fan === 'out' ? 'fan-out: one source, several destinations' : 'fan-in: several sources, one destination') + ' · ' + b.shape)));
    }));
    var pairOf = {}; CH.pairs.forEach(function (p) { pairOf[p.base] = p; pairOf[p.variant] = p; });
    var head = ['task', 'family', 'question', 'reference', 'tags'].concat(CSER.length ? CSER.map(function (sr) { return h('span', { class: 'sname' }, seriesShort(sr)); }) : ['model (§14)']);
    var rows = tasks.map(function (t) {
      var p = pairOf[t.id];
      var tags = [t.ds ? h('span', { class: 'tag', title: 'direction-sensitive (graph family): counts towards S1' }, 'direction-sensitive') : null,
        t.traps.map(function (x) { return h('span', { class: 'tag trap', title: x === 'reverse_direction' ? 'answer changes if every arrow is reversed' : (D.trap_info[x] || '') }, pretty(x)); }),
        p ? h('a', { class: 'tag pair', href: '#challenge/pairs/' + pairKey(p), title: PTYPE_INFO[p.ptype] || '' }, (PTYPE_LABEL[p.ptype] || p.ptype).split(' (')[0].toLowerCase() + (t.ch.role ? ' · ' + t.ch.role : p.base === t.id ? ' · base' : ' · variant')) : null,
        t.ch.band_orient ? h('span', { class: 'small muted' }, ' band ' + t.ch.band_orient + (t.ch.variant_band_orient ? '→' + t.ch.variant_band_orient : '')) : null];
      var sel = t === selT;
      return h('tr', { class: 'clickable' + (sel ? ' sel' : ''), tabindex: 0, 'data-id': 'ct-' + t.id, 'aria-selected': String(sel),
        onclick: function () { state.ch.task = sel ? null : t.id; render(); },
        onkeydown: function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); state.ch.task = sel ? null : t.id; render(); } } },
        h('td', { class: 'mono small' }, t.id), h('td', null, t.family), h('td', { class: 'qcell' }, t.q), h('td', null, h('b', { class: 'answer' }, fmtAns(t.atype, t.ref))), h('td', null, tags),
        CSER.length ? CSER.map(function (sr) { var r = sr.results[t.id]; return h('td', { title: r ? 'answer: ' + fmtAns(t.atype, r.p) : 'no answer' }, markOf(r), sr.mock ? h('span', { class: 'small muted' }, ' mock') : null); }) : h('td', { title: CH.pending_text }, h('span', { class: 'pending small' }, 'pending')));
    });
    var detail = h('div', null,
      h('section', { class: 'panel' }, h('div', { class: 'toolbar' }, h('h3', { style: 'margin:0' }, 'Image ', h('span', { class: 'mono' }, cur.scene)), h('span', { class: 'mono small muted' }, cur.plan || '')),
        bandsPanel, ins),
      h('section', { class: 'panel' }, h('h3', null, 'Questions on this image', CSER.length && anyMock(CSER) ? mockBadge() : null),
        h('div', { class: 'tablewrap flat' }, h('table', null, h('thead', null, h('tr', null, head.map(function (x) { return h('th', { scope: 'col' }, x); }))), h('tbody', null, rows))),
        h('p', { class: 'note' }, 'Select a question to highlight its tanks in the drawing. Model columns: ' + (CSER.length ? CSER.length + ' explicitly passed run(s).' : CH.pending_text + '.'))));
    return h('div', { class: 'split list' }, listEl, detail);
  }
  function challengePairs(ptCount) {
    var g = CH.gate;
    var rows = CH.pair_types.map(function (pt) {
      var best = null;
      if (g && g.pairs_by_type[pt]) {
        var bt = g.pairs_by_type[pt].both;
        g.readers.filter(function (r) { return r.gated; }).forEach(function (r) { if (best === null || bt[r.id] > bt[best]) best = r.id; });
      }
      return [h('b', null, PTYPE_LABEL[pt] || pt), String(ptCount[pt] || 0), PTYPE_INFO[pt] || '',
        best !== null ? h('span', null, g.pairs_by_type[pt].both[best] + '/' + g.pairs_by_type[pt].n_pairs, h('span', { class: 'small muted' }, g.pairs_by_type[pt].both[best] ? ' ' + readerName(best) : ' every gated reader')) : '—'];
    });
    var intro = h('section', { class: 'panel' }, h('h3', null, 'Pair types'),
      h('div', { class: 'scrollx' }, tableOf(['type', 'pairs', 'what it tests', 'best gated reader, both right'], rows, [1])),
      h('p', { class: 'note' }, 'Reader counts come from the gate’s per-task reader correctness (idealised readers on scene files, not models). Filter by pair type below.'));
    return h('div', null, pairExplorer(PC_CH, intro, 'This challenge build contains no pairs.'));
  }
  function challengeGate() {
    var g = CH.gate;
    if (!g) return h('div', { class: 'panel empty' }, 'No gate JSON was included in this build (pass --challenge-gate FILE).');
    var gated = g.readers.filter(function (r) { return r.gated; }), rep = g.readers.filter(function (r) { return !r.gated; });
    var frows = gated.map(function (r, i) { return { label: readerName(r.id), color: '#5a6573', cell: g.direction_sensitive[r.id] }; });
    frows = frows.concat(rep.map(function (r) { return { label: readerName(r.id) + ' *', color: '#9aa3ae', cell: g.direction_sensitive[r.id] }; }));
    if (CSER.length) frows = frows.concat(CSER.map(function (sr) { var x = sr.s14.s1; return { label: sr.label, color: sr.color, mock: sr.mock, bold: true, cell: x }; }));
    else frows.push({ label: 'Models', bold: true, cell: null, empty: CH.pending_text });
    var verdict = h('section', { class: 'callout' + (g.pass ? '' : ' pending'), 'aria-labelledby': 'gate-h' },
      h('h3', { id: 'gate-h' }, h('span', { class: 'status-dot' + (g.pass ? ' ok' : ''), 'aria-hidden': 'true' }), 'Shortcut gate: ' + (g.pass ? 'PASS' : 'FAIL')),
      h('p', null, 'Rejection rule: any gated reader above ' + pct(g.threshold) + ' on the ' + g.n_direction_sensitive + ' direction-sensitive tasks, an unbalanced yes share, or one answer dominating. ' + (g.failures.length ? 'Failures: ' + g.failures.join('; ') : 'No failures.')),
      h('p', { class: 'small muted' }, (g.role || '') + ' Direction-sensitive = ' + (g.definition || '') + '.'));
    var chart = h('section', { class: 'panel' }, h('h3', null, 'Accuracy on the ' + g.n_direction_sensitive + ' direction-sensitive tasks', CSER.length && anyMock(CSER) ? mockBadge() : null),
      h('div', { class: 'scrollx' }, forest(frows, { labelW: 360, title: 'Reader accuracy on direction-sensitive tasks', refs: [{ v: g.chance, label: 'chance ' + pct(g.chance), anchor: 'end' }, { v: g.threshold, label: 'gate ' + pct(g.threshold), color: '#b42318' }] })),
      h('p', { class: 'note' }, '* Reported, not gated: the oracle reads one arrowhead per band and the hindsight reader picks orientations using the references. Whiskers: 95% Wilson interval.'));
    var pt = CH.pair_types;
    var prow = g.readers.map(function (r) {
      return [h('span', null, readerName(r.id), r.gated ? null : h('span', { class: 'small muted' }, ' (not gated)')), frac(g.direction_sensitive[r.id])]
        .concat(pt.map(function (k) { var x = g.pairs_by_type[k]; return x ? x.both[r.id] + '/' + x.n_pairs : '—'; }))
        .concat([g.pairs_both_correct[r.id] ? g.pairs_both_correct[r.id].both_correct + '/' + g.pairs_both_correct[r.id].n_pairs : '—']);
    });
    CSER.forEach(function (sr) {
      var x = sr.s14.s1, s2 = sr.s14.s2, tb = 0, tn = 0;
      pt.forEach(function (k) { tb += s2[k].both; tn += s2[k].n_pairs; });
      prow.push([h('b', null, seriesName(sr)), x.k + '/' + x.n].concat(pt.map(function (k) { return s2[k].both + '/' + s2[k].n_pairs; })).concat([tb + '/' + tn]));
    });
    if (!CSER.length) prow.push([h('b', null, 'Models'), chPending()].concat(pt.map(function () { return '—'; })).concat(['—']));
    var ptab = h('section', { class: 'panel' }, h('h3', null, 'Pairs with both members right (S2 comparison)'),
      h('div', { class: 'scrollx' }, tableOf(['reader', 'direction-sensitive'].concat(pt.map(function (k) { return (PTYPE_LABEL[k] || k).split(' (')[0]; })).concat(['all pairs']), prow, [1, 2, 3, 4, 5])),
      h('p', { class: 'note' }, 'Per-type counts are derived from the gate’s per-task correctness; the last column is the gate’s own total.'));
    var ors = Object.keys(g.by_band_orientation);
    var orow = g.readers.filter(function (r) { return r.gated; }).map(function (r) { return [readerName(r.id)].concat(ors.map(function (o) { return heatCell(g.by_band_orientation[o][r.id]); })); });
    var otab = h('details', { class: 'panel' }, h('summary', null, 'Gated readers by band orientation'),
      h('div', { class: 'scrollx' }, tableOf(['reader'].concat(ors.map(function (o) { return h('span', null, (ORIENT[o] || [''])[0] + ' ' + o); })), orow, ors.map(function (_, i) { return i + 1; }))),
      h('p', { class: 'note' }, 'A layout prior is right exactly where the band agrees with its assumed direction.'));
    var bal = g.balance || {};
    var btab = panel('Balance and source', [kv([['Flow answers', num(bal.flow_yes) + ' yes / ' + num(bal.flow_no) + ' no'],
      ['Count answers', Object.keys(bal.count_answers || {}).sort().join(', ') || '—'],
      ['Gate file', h('span', { class: 'mono' }, g.source || '—')], ['Dataset', (CH.name || '—') + (CH.split ? ' (' + CH.split + ' split)' : '')],
      ['Public tasks SHA-256', h('span', { class: 'hash' }, (CH.hashes || {}).public_tasks || '—')], ['Images SHA-256', h('span', { class: 'hash' }, (CH.hashes || {}).images || '—')]])]);
    return h('div', null, verdict, chart, ptab, h('div', { class: 'grid2' }, otab, btab));
  }

  render();
})();
