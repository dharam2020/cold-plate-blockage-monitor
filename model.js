// Simulation, detector, hotspot model and action rules for a manifold of parallel cold-plate branches.
const Fluid = { rho: 1020, cp: 3900 };
const Thermal = { rFixed: 0.0025, rConv: 0.0018, qNom: 7.5, exp: 0.5, eta: 0.75 };
const Cfg = {
  baseline: 1440, alpha: 0.02, watch: 0.05, warn: 0.10, alarm: 0.25, persist: 30,
  slack: 0.01, cusumLimit: 4.0, minDt: 3.0, minPower: 500, settle: 3, stepFrac: 0.08, manifoldRatio: 1.20
};
const STATES = ['LEARNING', 'NORMAL', 'WATCH', 'WARNING', 'ALARM'];

const massFlow = l => l * Fluid.rho / 60000;
const toLpm = m => m / Fluid.rho * 60000;
function rng(seed) {
  let s = seed | 0;
  return () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
function gauss(r) { let u = 0, v = 0; while (u === 0) u = r(); while (v === 0) v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
function median(a) { const b = a.filter(Number.isFinite).sort((x, y) => x - y); const m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; }

// ---------------------------------------------------------------- thermal / hotspot
function chipTemp(heat, flow, tin) {
  flow = Math.max(flow, 1e-6);
  return tin + heat / (massFlow(flow) * Fluid.cp) + heat * (Thermal.rFixed + Thermal.rConv * Math.pow(Thermal.qNom / flow, Thermal.exp));
}
function bisect(f, lo, hi, n = 50) { for (let i = 0; i < n; i++) { const m = (lo + hi) / 2; if (f(m)) lo = m; else hi = m; } return (lo + hi) / 2; }
function lossAtLimit(power, healthy, tin, limit) {
  const heat = Thermal.eta * power, T = l => chipTemp(heat, healthy * (1 - l), tin);
  if (T(0) >= limit) return 0;
  if (T(0.95) < limit) return null;
  return bisect(l => T(l) < limit, 0, 0.95);
}
function flowForLimit(power, tin, target) {
  const heat = Thermal.eta * power;
  if (chipTemp(heat, 200, tin) > target) return null;
  return bisect(f => chipTemp(heat, f, tin) > target, 0.05, 200, 60);
}
function maxPower(flow, tin, target) {
  const T = p => chipTemp(Thermal.eta * p, flow, tin);
  if (T(20000) <= target) return 20000;
  return bisect(p => T(p) <= target, 0, 20000);
}
function hoursToLimit(hours, loss, limit, windowH = 6) {
  const n = hours.length; if (n < 5) return null;
  const t1 = hours[n - 1], idx = []; for (let i = 0; i < n; i++) if (hours[i] >= t1 - windowH) idx.push(i);
  if (idx.length < 5) return null;
  let sx = 0, sy = 0, sxx = 0, sxy = 0; idx.forEach(i => { sx += hours[i]; sy += loss[i]; sxx += hours[i] * hours[i]; sxy += hours[i] * loss[i]; });
  const m = idx.length, slope = (m * sxy - sx * sy) / (m * sxx - sx * sx);
  if (!(slope > 1e-6)) return null;
  return Math.max(0, (limit - loss[n - 1]) / slope);
}
// advisory response for one branch
function recommend(state, loss, power, healthy, tin, limit, hist, peak, marginC = 5, maxSpeed = 1.15) {
  if (state <= 1) return { kind: 'none', text: 'Branch healthy.', info: {} };
  const design = peak != null ? Math.max(power, peak) : power;
  const flowNow = healthy * (1 - loss);
  const tNow = chipTemp(Thermal.eta * power, flowNow, tin), tPeak = chipTemp(Thermal.eta * design, flowNow, tin), margin = limit - tPeak;
  const lim = lossAtLimit(design, healthy, tin, limit);
  const eta = hist && lim != null ? hoursToLimit(hist.hours, hist.loss, lim) : null;
  const info = { tNow, tPeak, margin, lim, eta };
  if (state === 2) return { kind: 'monitor', text: `Flow share down ${(loss * 100).toFixed(0)} %. Log it and review at the next visit.`, info };
  if (margin > marginC) {
    const e = eta != null ? `, about ${eta.toFixed(0)} h to the chip limit at the current trend` : '';
    return { kind: 'inspect', text: `Flow capacity down ${(loss * 100).toFixed(0)} %${e}. ${state === 4 ? 'Inspect or flush soon.' : 'Schedule inspection or flush.'}`, info };
  }
  const target = limit - marginC, need = flowForLimit(design, tin, target);
  if (need != null) {
    const speed = need / Math.max(flowNow, 1e-6);
    if (speed <= maxSpeed) return { kind: 'raise pump', text: `Raise pump speed by ${((speed - 1) * 100).toFixed(0)} % (pump power ×${Math.pow(speed, 3).toFixed(2)}) to hold the chip ${marginC} K below its limit.`, info };
  }
  const cap = maxPower(flowNow, tin, target), frac = power > 0 ? cap / power : 0;
  if (frac >= 0.3) return { kind: 'power cap', text: `Cap server power at ${cap.toFixed(0)} W (${(frac * 100).toFixed(0)} % of present) and schedule a flush.`, info };
  return { kind: 'isolate', text: `Cooling cannot support more than ${(frac * 100).toFixed(0)} % of present load. Migrate the workload and isolate the branch.`, info };
}

// ---------------------------------------------------------------- simulation + detector
function run(p) {
  const N = 12, dt = 60, steps = Math.floor(p.hours * 3600 / dt), r = rng(p.seed);
  const k0 = [], basePower = [], level = new Array(N).fill(1), nextChange = [];
  for (let i = 0; i < N; i++) { k0.push(1 + 0.10 * gauss(r)); basePower.push(5000 * (1 + 0.15 * (2 * r() - 1))); }
  for (let i = 0; i < N; i++) nextChange.push(-Math.log(1 - r()) * 6 * 3600 / dt);
  const etaTrue = 0.78, tin = 35, totalHeat = etaTrue * basePower.reduce((a, b) => a + b, 0);
  const totalFlow = toLpm(totalHeat / (Fluid.cp * 10));
  const tout = new Array(N).fill(tin + 10), alpha = Math.min(1, dt / 60);
  const out = { N, steps, dt, tin, limit: p.limit, trueLoss: new Float32Array(steps * N), chip: new Float32Array(steps * N), estLoss: new Float32Array(steps * N),
    state: new Uint8Array(steps * N), power: new Float32Array(steps * N), manifold: new Float32Array(steps), manFlag: new Uint8Array(steps), healthy: null };
  // detector state
  const buf = [], flowBuf = [], manBuf = [];
  let base = null, manBase = null, manEwma = null, prevPower = null;
  const ewma = new Array(N).fill(0), cusum = new Array(N).fill(0), st = new Array(N).fill(0), pend = new Array(N).fill(0), settle = new Array(N).fill(0);
  const level_of = (loss, cs, sc) => loss >= Cfg.alarm * sc ? 4 : (loss >= Cfg.warn * sc || cs >= Cfg.cusumLimit * sc) ? 3 : loss >= Cfg.watch * sc ? 2 : 1;

  for (let s = 0; s < steps; s++) {
    const h = s * dt / 3600;
    for (let i = 0; i < N; i++) if (nextChange[i] <= s) { level[i] = clamp(1 + 0.15 * gauss(r), 0.5, 1.2); nextChange[i] = s - Math.log(1 - r()) * 6 * 3600 / dt; }
    const dn = 1 + 0.08 * Math.sin(2 * Math.PI * (h - 8) / 24);
    const power = basePower.map((b, i) => b * level[i] * dn * (1 + 0.02 * gauss(r)));
    const frac = clamp((h - p.onsetH) / p.rampH, 0, 1), loss = new Array(N).fill(0);
    if (p.blocked >= 0) loss[p.blocked] = p.finalLoss * Math.pow(frac, 1.2);
    const k = k0.map((v, i) => v / Math.pow(1 - loss[i], 2) * (1 + (p.common - 1) * frac));
    const inv = k.map(v => 1 / Math.sqrt(v)), sinv = inv.reduce((a, b) => a + b, 0);
    const flows = inv.map(v => totalFlow * v / sinv), dp = k[0] * flows[0] * flows[0];
    for (let i = 0; i < N; i++) {
      const heat = etaTrue * power[i];
      tout[i] += alpha * (tin + heat / (massFlow(flows[i]) * Fluid.cp) - tout[i]);
      out.trueLoss[s * N + i] = loss[i]; out.chip[s * N + i] = chipTemp(heat, flows[i], tin); out.power[s * N + i] = power[i];
    }
    // measurements
    const tinM = tin + 0.05 * gauss(r), toutM = tout.map(v => v + p.noise * gauss(r)), powM = power.map(v => v * (1 + 0.01 * gauss(r)));
    const dpM = dp * (1 + 0.01 * gauss(r)), totM = totalFlow * (1 + 0.01 * gauss(r));
    // --- detector
    if (prevPower) for (let i = 0; i < N; i++) if (Math.abs(powM[i] - prevPower[i]) / Math.max(prevPower[i], 1) > Cfg.stepFrac) settle[i] = Cfg.settle;
    prevPower = powM;
    const fl = powM.map((pw, i) => { const d = toutM[i] - tinM; if (d < Cfg.minDt || pw < Cfg.minPower || settle[i] > 0) return NaN; return toLpm(Cfg.heat * pw / (Fluid.cp * d)); });
    for (let i = 0; i < N; i++) settle[i] = Math.max(settle[i] - 1, 0);
    const nValid = fl.filter(Number.isFinite).length;
    if (nValid >= Math.max(3, N >> 1)) {
      const med = median(fl), share = fl.map(v => v / med);
      if (!base) {
        if (share.every(Number.isFinite)) { buf.push(share); flowBuf.push(fl); manBuf.push(dpM / (totM * totM)); }
        if (buf.length >= Cfg.baseline) {
          base = Array.from({ length: N }, (_, i) => median(buf.map(b => b[i])));
          out.healthy = Array.from({ length: N }, (_, i) => median(flowBuf.map(b => b[i])));
          manBase = median(manBuf); st.fill(1);
        }
      } else {
        for (let i = 0; i < N; i++) {
          const x = Math.log(share[i] / base[i]);
          if (!Number.isFinite(x)) continue;
          ewma[i] += Cfg.alpha * (x - ewma[i]);
          cusum[i] = Math.min(Math.max(0, cusum[i] - x - Cfg.slack), 3 * Cfg.cusumLimit);
        }
        for (let i = 0; i < N; i++) {
          const l = clamp(1 - Math.exp(ewma[i]), 0, 0.99);
          if (l < 0.5 * Cfg.watch) cusum[i] = 0;
          const up = level_of(l, cusum[i], 1), down = level_of(l, cusum[i], 0.8);
          if (up > st[i]) { if (++pend[i] >= Cfg.persist) { st[i] = up; pend[i] = 0; } }
          else { pend[i] = 0; if (down < st[i]) st[i] = down; }
        }
        const rel = (dpM / (totM * totM)) / manBase;
        manEwma = manEwma == null ? rel : manEwma + Cfg.alpha * (rel - manEwma);
      }
    }
    for (let i = 0; i < N; i++) {
      out.estLoss[s * N + i] = base ? clamp(1 - Math.exp(ewma[i]), 0, 0.99) : 0;
      out.state[s * N + i] = st[i];
    }
    out.manifold[s] = manEwma == null ? 1 : manEwma;
    out.manFlag[s] = manEwma != null && manEwma >= Cfg.manifoldRatio ? 1 : 0;
  }
  return out;
}
Cfg.heat = 0.75;   // heat-to-liquid fraction the detector assumes (the simulation uses a different true value on purpose)
