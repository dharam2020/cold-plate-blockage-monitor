// Small SVG chart helpers: line chart with crosshair tooltip, bar chart with per-bar tooltip.
const NS = 'http://www.w3.org/2000/svg';
function svgEl(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
function niceTicks(lo, hi, count) {
  const span = hi - lo, raw = span / count, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(f => f * mag).find(s => s >= raw) || raw;
  const ticks = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) ticks.push(+v.toFixed(10));
  return ticks;
}
function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

function makeTip(host) {
  let tip = host.querySelector('.tip');
  if (!tip) { tip = document.createElement('div'); tip.className = 'tip'; tip.setAttribute('role', 'status'); host.appendChild(tip); }
  return tip;
}
function fillTip(tip, head, rows) {
  tip.textContent = '';
  const h = document.createElement('div'); h.className = 'tip-head'; h.textContent = head; tip.appendChild(h);
  rows.forEach(r => {
    const d = document.createElement('div'); d.className = 'tip-row';
    if (r.color) { const k = document.createElement('span'); k.className = 'tip-key'; k.style.borderColor = r.color; d.appendChild(k); }
    const v = document.createElement('strong'); v.textContent = r.value; d.appendChild(v);
    const n = document.createElement('span'); n.className = 'tip-name'; n.textContent = ' ' + r.name; d.appendChild(n);
    tip.appendChild(d);
  });
}
function placeTip(tip, host, px, py) {
  tip.style.display = 'block';
  const w = tip.offsetWidth, hw = host.clientWidth;
  let left = px + 14; if (left + w > hw - 4) left = px - w - 14;
  tip.style.left = Math.max(4, left) + 'px';
  tip.style.top = Math.max(0, py - 10) + 'px';
}

// cfg: {xs, xDomain, yDomain, series:[{name,color,ys,width,dash,opacity,fmt,endLabel}], hlines:[{y,label}],
//       vlines:[{x,label,color,dash}], xLabel, yLabel, xFmt, height}
function lineChart(host, cfg) {
  host.textContent = '';
  host.style.position = 'relative';
  const W = Math.max(320, host.clientWidth || 640), H = cfg.height || 210;
  const m = { l: 50, r: cfg.endLabels ? 78 : 14, t: 12, b: 34 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const [x0, x1] = cfg.xDomain, [y0, y1] = cfg.yDomain;
  const X = v => m.l + (v - x0) / (x1 - x0) * iw, Y = v => m.t + ih - (v - y0) / (y1 - y0) * ih;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img', tabindex: 0, 'aria-label': cfg.aria || cfg.yLabel }, host);
  const grid = cssVar('--grid'), tx2 = cssVar('--text-secondary');
  niceTicks(y0, y1, 4).forEach(t => {
    svgEl('line', { x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t), stroke: grid, 'stroke-width': 1 }, svg);
    svgEl('text', { x: m.l - 8, y: Y(t) + 4, 'text-anchor': 'end', class: 'ax' }, svg).textContent = (cfg.yFmt || (v => v))(t);
  });
  niceTicks(x0, x1, Math.max(3, Math.floor(iw / 90))).forEach(t => {
    svgEl('text', { x: X(t), y: H - m.b + 16, 'text-anchor': 'middle', class: 'ax' }, svg).textContent = t;
  });
  svgEl('line', { x1: m.l, x2: W - m.r, y1: m.t + ih, y2: m.t + ih, stroke: tx2, 'stroke-width': 1 }, svg);
  svgEl('text', { x: m.l + iw / 2, y: H - 4, 'text-anchor': 'middle', class: 'ax' }, svg).textContent = cfg.xLabel || '';
  (cfg.hlines || []).forEach(h => {
    svgEl('line', { x1: m.l, x2: W - m.r, y1: Y(h.y), y2: Y(h.y), stroke: tx2, 'stroke-width': 1.5, 'stroke-dasharray': '5 4' }, svg);
    svgEl('text', { x: m.l + 6, y: Y(h.y) - 5, class: 'ax lbl', style: 'paint-order:stroke;stroke:var(--surface-1);stroke-width:4px;stroke-linejoin:round' }, svg).textContent = h.label;
  });
  (cfg.vlines || []).forEach(v => {
    if (v.x == null) return;
    svgEl('line', { x1: X(v.x), x2: X(v.x), y1: m.t, y2: m.t + ih, stroke: v.color || tx2, 'stroke-width': 1.5, 'stroke-dasharray': v.dash || '' }, svg);
    const flip = X(v.x) > m.l + iw * 0.62;
    svgEl('text', { x: X(v.x) + (flip ? -6 : 6), y: m.t + 12 + (v.row || 0) * 14, 'text-anchor': flip ? 'end' : 'start', class: 'ax lbl', style: 'paint-order:stroke;stroke:var(--surface-1);stroke-width:4px;stroke-linejoin:round' }, svg).textContent = v.label;
  });
  cfg.series.forEach(s => {
    let d = '';
    for (let i = 0; i < cfg.xs.length; i++) d += (i ? 'L' : 'M') + X(cfg.xs[i]).toFixed(1) + ' ' + Y(s.ys[i]).toFixed(1);
    svgEl('path', { d, fill: 'none', stroke: s.color, 'stroke-width': s.width || 2, 'stroke-dasharray': s.dash || '', opacity: s.opacity || 1, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, svg);
  });
  if (cfg.endLabels) {   // direct labels at the right end, nudged apart
    const items = cfg.series.map(s => ({ s, y: Y(s.ys[s.ys.length - 1]) })).sort((a, b) => a.y - b.y);
    for (let i = 1; i < items.length; i++) if (items[i].y - items[i - 1].y < 13) items[i].y = items[i - 1].y + 13;
    items.forEach(it => svgEl('text', { x: W - m.r + 6, y: it.y + 4, class: 'ax lbl', style: 'fill:var(--text-primary)' }, svg).textContent = it.s.short || it.s.name);
  }
  // hover layer
  const cross = svgEl('line', { y1: m.t, y2: m.t + ih, stroke: tx2, 'stroke-width': 1, visibility: 'hidden' }, svg);
  const dots = cfg.series.map(s => svgEl('circle', { r: 4, fill: s.color, stroke: cssVar('--surface-1'), 'stroke-width': 2, visibility: 'hidden' }, svg));
  const tip = makeTip(host);
  let cur = 0;
  function show(i, px, py) {
    cur = i;
    const x = X(cfg.xs[i]);
    cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('visibility', 'visible');
    cfg.series.forEach((s, k) => { dots[k].setAttribute('cx', x); dots[k].setAttribute('cy', Y(s.ys[i])); dots[k].setAttribute('visibility', 'visible'); });
    fillTip(tip, (cfg.xFmt || (v => v))(cfg.xs[i]), cfg.series.map(s => ({ color: s.color, value: (s.fmt || (v => v.toFixed(2)))(s.ys[i]), name: s.name })));
    placeTip(tip, host, px != null ? px : x, py != null ? py : m.t + ih / 3);
  }
  function hide() { cross.setAttribute('visibility', 'hidden'); dots.forEach(d => d.setAttribute('visibility', 'hidden')); tip.style.display = 'none'; }
  const hit = svgEl('rect', { x: m.l, y: m.t, width: iw, height: ih, fill: 'transparent' }, svg);
  hit.addEventListener('pointermove', e => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * W / r.width;
    const xv = x0 + (px - m.l) / iw * (x1 - x0);
    let lo = 0, hi = cfg.xs.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (cfg.xs[mid] < xv) lo = mid; else hi = mid; }
    const i = Math.abs(cfg.xs[lo] - xv) <= Math.abs(cfg.xs[hi] - xv) ? lo : hi;
    show(i, e.clientX - host.getBoundingClientRect().left, e.clientY - host.getBoundingClientRect().top);
  });
  hit.addEventListener('pointerleave', hide);
  svg.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight') { show(Math.min(cfg.xs.length - 1, cur + (e.shiftKey ? 24 : 1))); e.preventDefault(); }
    else if (e.key === 'ArrowLeft') { show(Math.max(0, cur - (e.shiftKey ? 24 : 1))); e.preventDefault(); }
    else if (e.key === 'Escape') hide();
  });
  svg.addEventListener('blur', hide);
}

// cfg: {labels, values, yDomain, hline:{y,label}, limit, unit, color, aria, valueFmt, tipName}
function barChart(host, cfg) {
  host.textContent = '';
  host.style.position = 'relative';
  const W = Math.max(280, host.clientWidth || 420), H = cfg.height || 230;
  const m = { l: 40, r: 10, t: 16, b: 34 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b, n = cfg.values.length;
  const [y0, y1] = cfg.yDomain, Y = v => m.t + ih - (v - y0) / (y1 - y0) * ih;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img', 'aria-label': cfg.aria }, host);
  const grid = cssVar('--grid'), tx2 = cssVar('--text-secondary');
  niceTicks(y0, y1, 4).forEach(t => {
    svgEl('line', { x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t), stroke: grid }, svg);
    svgEl('text', { x: m.l - 6, y: Y(t) + 4, 'text-anchor': 'end', class: 'ax' }, svg).textContent = t;
  });
  svgEl('line', { x1: m.l, x2: W - m.r, y1: Y(y0), y2: Y(y0), stroke: tx2 }, svg);
  const slot = iw / n, bw = Math.min(26, slot - 6), tip = makeTip(host);
  cfg.values.forEach((v, i) => {
    const cx = m.l + slot * (i + .5), top = Y(Math.min(v, y1)), base = Y(y0);
    const over = cfg.limit != null && v > cfg.limit;
    const r = 4, hgt = Math.max(1, base - top), x = cx - bw / 2;
    const path = `M${x} ${base}V${top + r}Q${x} ${top} ${x + r} ${top}H${x + bw - r}Q${x + bw} ${top} ${x + bw} ${top + r}V${base}Z`;
    const bar = svgEl('path', { d: path, fill: over ? cssVar('--critical') : cfg.color, tabindex: 0, 'aria-label': `${cfg.labels[i]}: ${cfg.valueFmt(v)}` }, svg);
    svgEl('text', { x: cx, y: H - m.b + 16, 'text-anchor': 'middle', class: 'ax' }, svg).textContent = cfg.labels[i];
    if (over) svgEl('text', { x: cx, y: top - 5, 'text-anchor': 'middle', class: 'ax lbl' }, svg).textContent = '▲ ' + cfg.valueFmt(v);
    const enter = e => {
      bar.setAttribute('stroke', cssVar('--text-primary')); bar.setAttribute('stroke-width', 2);
      fillTip(tip, 'Branch ' + cfg.labels[i], [{ value: cfg.valueFmt(v), name: cfg.tipName }].concat((cfg.extra ? cfg.extra(i) : [])));
      const hb = host.getBoundingClientRect();
      placeTip(tip, host, e && e.clientX != null ? e.clientX - hb.left : cx, e && e.clientY != null ? e.clientY - hb.top : top);
    };
    const leave = () => { bar.removeAttribute('stroke'); tip.style.display = 'none'; };
    bar.addEventListener('pointermove', enter); bar.addEventListener('pointerleave', leave);
    bar.addEventListener('focus', () => enter(null)); bar.addEventListener('blur', leave);
  });
  if (cfg.hline) {
    svgEl('line', { x1: m.l, x2: W - m.r, y1: Y(cfg.hline.y), y2: Y(cfg.hline.y), stroke: tx2, 'stroke-width': 1.5, 'stroke-dasharray': '5 4' }, svg);
    svgEl('text', { x: W - m.r - 2, y: Y(cfg.hline.y) - 5, 'text-anchor': 'end', class: 'ax lbl' }, svg).textContent = cfg.hline.label;
  }
  if (cfg.limitLine) {
    svgEl('line', { x1: m.l, x2: W - m.r, y1: Y(cfg.limit), y2: Y(cfg.limit), stroke: cssVar('--critical'), 'stroke-width': 1.5, 'stroke-dasharray': '2 3' }, svg);
    svgEl('text', { x: m.l + 4, y: Y(cfg.limit) - 4, class: 'ax lbl', style: 'paint-order:stroke;stroke:var(--surface-1);stroke-width:4px' }, svg).textContent = 'Alarm ' + cfg.limit + ' K';
  }
  svgEl('text', { x: 4, y: 10, class: 'ax' }, svg).textContent = cfg.yLabel || '';
}
