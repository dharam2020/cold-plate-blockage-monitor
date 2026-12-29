const $ = id => document.getElementById(id);
const el = (tag, cls, text, parent) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; if (parent) parent.appendChild(e); return e; };
const f1 = x => x.toFixed(1);
const pct = x => (x * 100).toFixed(0) + ' %';
const ctl = $('controls'), res = $('results');
const app = { sim: null, sel: 6, seed: 0, table: false };

function slider(o) {
  const d = el('div', 'ctl', null, ctl), l = el('label', null, o.label, d); l.htmlFor = o.id;
  const out = el('output', null, null, d), i = el('input', null, null, d);
  i.type = 'range'; i.id = o.id; i.min = o.min; i.max = o.max; i.step = o.step; i.value = o.value;
  const upd = () => { out.textContent = o.fmt(+i.value); };
  i.addEventListener('input', () => { upd(); o.onchange(); }); upd();
  if (o.hint) el('div', 'hint', o.hint, d);
}
const val = id => +$(id).value;

// ---- controls
{
  const d = el('div', 'ctl', null, ctl), l = el('label', null, 'Blocked branch', d); l.htmlFor = 'blocked';
  const s = el('select', null, null, d); s.id = 'blocked'; s.style.cssText = 'width:100%;margin-top:3px;padding:4px;font:inherit';
  [['-1', 'None (healthy)']].concat(Array.from({ length: 12 }, (_, i) => [String(i), 'Branch ' + (i + 1)])).forEach(([v, t]) => { const o = el('option', null, t, s); o.value = v; });
  s.value = '6'; s.addEventListener('change', () => { resetCursor = true; simulate(); });
}
slider({ id: 'loss', label: 'Final flow capacity lost', min: 20, max: 90, step: 5, value: 70, fmt: x => x + ' %', onchange: () => simulate(true) });
slider({ id: 'ramp', label: 'Time to reach it', min: 1, max: 10, step: 1, value: 5, fmt: x => x + ' days', onchange: () => simulate(true), hint: 'Blockage starts at hour 48.' });
slider({ id: 'noise', label: 'Temperature sensor noise', min: 0.1, max: 1, step: 0.1, value: 0.1, fmt: x => x.toFixed(1) + ' K', onchange: () => simulate(true) });
slider({ id: 'common', label: 'Shared restriction (filter)', min: 1, max: 2.5, step: 0.1, value: 1, fmt: x => x === 1 ? 'none' : '×' + x.toFixed(1), onchange: () => simulate(true), hint: 'Raises resistance of every branch equally.' });
slider({ id: 'limit', label: 'Chip temperature limit', min: 75, max: 95, step: 1, value: 80, fmt: x => x + ' °C', onchange: () => simulate(true) });
const nb = el('button', 'btn', 'New random noise', ctl); nb.addEventListener('click', () => { app.seed = Math.floor(Math.random() * 1e6); simulate(true); });
const tb = el('button', 'btn', 'View as table', ctl); tb.addEventListener('click', () => { app.table = !app.table; tb.textContent = app.table ? 'View charts' : 'View as table'; render(); });

// ---- results skeleton
const verdict = el('div', 'verdict', null, res), tl = el('div', 'tiles', null, res);
el('div', 'chart-title', 'Branch status at the selected time', res);
const grid = el('div', 'grid12', null, res);
const timeRow = el('div', 'ctl', null, res);
{ const l = el('label', null, 'Time', timeRow); l.htmlFor = 'cursor'; app.cursorOut = el('output', null, null, timeRow);
  const i = el('input', null, null, timeRow); i.type = 'range'; i.id = 'cursor'; i.min = 0; i.max = 335; i.step = 1; i.value = 335; i.addEventListener('input', render); }
const detail = el('div', null, null, res), charts = el('div', null, null, res);
let resetCursor = true;

function simulate(keep) {
  const blocked = +$('blocked').value;
  app.sim = run({ seed: app.seed, hours: 336, onsetH: 48, rampH: val('ramp') * 24, finalLoss: val('loss') / 100, blocked, common: val('common'), noise: val('noise'), limit: val('limit') });
  if (blocked >= 0) app.sel = blocked;
  if (resetCursor || !keep) { $('cursor').value = defaultCursor(); resetCursor = false; }
  render();
}
function firstAt(sim, i, level) { for (let s = 0; s < sim.steps; s++) if (sim.state[s * sim.N + i] >= level) return s * sim.dt / 3600; return null; }
function defaultCursor() {
  const s = app.sim; let best = null;
  for (let i = 0; i < s.N; i++) { const t = firstAt(s, i, 4); if (t != null && (best == null || t < best)) best = t; }
  if (best == null) { for (let k = 0; k < s.steps; k += 60) if (s.manFlag[k]) { best = k / 60; break; } }
  return Math.min(335, Math.round(best != null ? best + 10 : 335));
}

function render() {
  const sim = app.sim, N = sim.N, hr = val('cursor'), s = Math.min(sim.steps - 1, hr * 60), blocked = +$('blocked').value;
  app.cursorOut.textContent = 'hour ' + hr + ' (day ' + (hr / 24).toFixed(1) + ')';
  const NAMES = ['Learning', 'Normal', 'Watch', 'Warning', 'Alarm'];
  // events
  let first = { first: null, idx: -1, warn: null, alarm: null, over: null, fa: 0 };
  if (blocked >= 0) {
    first.warn = firstAt(sim, blocked, 3); first.alarm = firstAt(sim, blocked, 4);
    for (let k = 0; k < sim.steps; k++) if (sim.chip[k * N + blocked] > sim.limit) { first.over = k / 60; break; }
    for (let k = 0; k < sim.steps; k++) for (let i = 0; i < N; i++) if (i !== blocked && sim.state[k * N + i] >= 2) first.fa++;
    let any = null, who = -1;
    for (let i = 0; i < N; i++) { const t = firstAt(sim, i, 3); if (t != null && (any == null || t < any)) { any = t; who = i; } }
    first.any = any; first.who = who;
  }
  let manAt = null; for (let k = 0; k < sim.steps; k += 10) if (sim.manFlag[k]) { manAt = k / 60; break; }
  if (blocked >= 0) {
    if (first.warn == null) { verdict.className = 'verdict bad'; verdict.textContent = 'The blockage was not detected within the 14 days at these settings.'; }
    else if (first.who !== blocked) { verdict.className = 'verdict bad'; verdict.textContent = `Warning raised on branch ${first.who + 1} first, but the fault is on branch ${blocked + 1}. Mis-localised in this run.`; }
    else {
      verdict.className = 'verdict ok';
      const lead = first.over != null ? ` The chip does not cross ${sim.limit} °C until hour ${f1(first.over)}, ${f1(first.over - first.warn)} hours later.` : ` The chip never crosses ${sim.limit} °C in this run.`;
      verdict.textContent = `Branch ${blocked + 1} flagged as WARNING at hour ${f1(first.warn)}.${lead}`;
    }
  } else if (manAt != null) { verdict.className = 'verdict ok'; verdict.textContent = `Shared restriction flagged at hour ${f1(manAt)}. No single branch is blamed because every branch's flow share is unchanged.`; }
  else { verdict.className = 'verdict ok'; verdict.textContent = 'Healthy run. Nothing is flagged.'; }
  const man = sim.manifold[s];
  tl.textContent = '';
  [['Warning', first.warn == null ? '–' : 'hour ' + f1(first.warn), 'first WARNING on the faulty branch'],
   ['Alarm', first.alarm == null ? '–' : 'hour ' + f1(first.alarm), 'loss above 25 %'],
   ['Chip over limit', first.over == null ? '–' : 'hour ' + f1(first.over), 'true simulated temperature'],
   ['Alerts on healthy branches', blocked >= 0 ? String(first.fa) : '–', 'samples at WATCH or above'],
   ['Manifold dP / flow²', '×' + man.toFixed(2), sim.manFlag[s] ? 'shared restriction flagged' : 'vs commissioning baseline']
  ].forEach(([k, v, sub]) => { const d = el('div', 'tile', null, tl); el('div', 'k', k, d); el('div', 'v', v, d); el('div', 's', sub, d); });

  grid.textContent = '';
  for (let i = 0; i < N; i++) {
    const st = sim.state[s * N + i], b = el('button', 'cell st-' + NAMES[st].toLowerCase(), null, grid);
    b.setAttribute('aria-pressed', i === app.sel); b.setAttribute('aria-label', `Branch ${i + 1}: ${NAMES[st]}, ${pct(sim.estLoss[s * N + i])} flow lost`);
    el('div', 'n', 'Branch ' + (i + 1), b); el('div', 'st', (st >= 3 ? '▲ ' : '') + NAMES[st], b); el('div', 'ls', st === 0 ? 'baseline' : pct(sim.estLoss[s * N + i]) + ' lost', b);
    b.addEventListener('click', () => { app.sel = i; render(); });
  }

  const i = app.sel, st = sim.state[s * N + i], est = sim.estLoss[s * N + i], tru = sim.trueLoss[s * N + i];
  detail.textContent = '';
  el('div', 'chart-title', `Branch ${i + 1} in detail`, detail);
  if (app.table) {
    const w = el('div', 'tablewrap', null, detail), t = el('table', null, null, w), hr1 = el('tr', null, null, el('thead', null, null, t));
    ['Branch', 'State', 'Estimated loss', 'True loss', 'Chip temp (°C)', 'Healthy flow (L/min)'].forEach(c => el('th', null, c, hr1));
    const tb2 = el('tbody', null, null, t);
    for (let j = 0; j < N; j++) { const r = el('tr', null, null, tb2); [j + 1, NAMES[sim.state[s * N + j]], pct(sim.estLoss[s * N + j]), pct(sim.trueLoss[s * N + j]), f1(sim.chip[s * N + j]), sim.healthy ? f1(sim.healthy[j]) : '–'].forEach(c => el('td', null, String(c), r)); }
    charts.textContent = ''; return;
  }
  const kv = el('div', 'kv', null, detail), add = (k, v) => { const d = el('div', null, null, kv); el('span', null, k, d); el('span', null, v, d); };
  add('State', NAMES[st]); add('Estimated flow lost', pct(est)); add('True flow lost (simulation)', pct(tru));
  const power = sim.power[s * N + i];
  if (sim.healthy && st >= 1) {
    const hist = { hours: [], loss: [] };
    for (let k = Math.max(0, s - 360); k <= s; k += 6) { hist.hours.push(k / 60); hist.loss.push(sim.estLoss[k * N + i]); }
    let peak = 0; for (let k = Math.max(0, s - 1439); k <= s; k++) peak = Math.max(peak, sim.power[k * N + i]);
    const lim = lossAtLimit(Math.max(power, peak), sim.healthy[i], sim.tin, sim.limit);
    add('Predicted chip temp', f1(chipTemp(Thermal.eta * power, sim.healthy[i] * (1 - est), sim.tin)) + ' °C');
    add('Flow loss at chip limit (at recent peak power)', lim == null ? 'not reached' : pct(lim));
    const act = recommend(st, est, power, sim.healthy[i], sim.tin, sim.limit, hist, peak);
    const a = el('div', 'action', null, detail); el('b', null, act.kind, a); a.appendChild(document.createTextNode(act.text));
  }
  charts.textContent = '';
  const series = (arr, scale) => { const o = []; for (let k = 0; k < sim.steps; k += 6) o.push(arr[k * N + i] * (scale || 1)); return o; };
  const xs = []; for (let k = 0; k < sim.steps; k += 6) xs.push(k / 60);
  el('div', 'chart-title', `Branch ${i + 1}: flow capacity lost (%)`, charts);
  const lg = el('div', 'legend', null, charts);
  [['True (simulation)', cssVar('--text-secondary')], ['Estimated by the detector', cssVar('--s1')]].forEach(([n, c]) => { const sp = el('span', null, null, lg); const ic = el('i', null, null, sp); ic.style.borderColor = c; sp.appendChild(document.createTextNode(n)); });
  const c1 = el('div', 'chart', null, charts);
  lineChart(c1, { xs, xDomain: [0, 336], yDomain: [0, 100], series: [
    { name: 'True loss', color: cssVar('--text-secondary'), ys: series(sim.trueLoss, 100), width: 1.5, fmt: x => x.toFixed(1) + ' %' },
    { name: 'Estimated loss', color: cssVar('--s1'), ys: series(sim.estLoss, 100), width: 2, fmt: x => x.toFixed(1) + ' %' }],
    hlines: [{ y: 25, label: 'Alarm 25 %' }, { y: 10, label: 'Warning 10 %' }], vlines: [{ x: hr, label: 'Selected time', color: cssVar('--text-primary'), dash: '2 4' }],
    xLabel: 'Hours', xFmt: x => 'Hour ' + f1(x), aria: 'True and estimated flow loss', height: 200 });
  el('div', 'chart-title', `Branch ${i + 1}: chip temperature (°C)`, charts);
  const c2 = el('div', 'chart', null, charts);
  const chip = series(sim.chip);
  lineChart(c2, { xs, xDomain: [0, 336], yDomain: [50, Math.max(sim.limit + 12, Math.min(130, Math.max(...chip) + 3))], series: [
    { name: 'Chip temperature', color: cssVar('--s2'), ys: chip, width: 1.5, fmt: x => f1(x) + ' °C' }],
    hlines: [{ y: sim.limit, label: `Limit ${sim.limit} °C` }], vlines: [{ x: hr, label: 'Selected time', color: cssVar('--text-primary'), dash: '2 4' }],
    xLabel: 'Hours', xFmt: x => 'Hour ' + f1(x), aria: 'Chip temperature', height: 200 });
  el('p', 'cap', 'Chip temperature steps up and down with server workload; the trend underneath is the blockage.', charts);
}
let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(render, 150); });
simulate();
