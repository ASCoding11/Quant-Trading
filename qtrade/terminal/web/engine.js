/* Signal stacking engine: every number the terminal shows is computed here.
   Plain script with no dependencies: runs in the page, in a web worker and in Node (tests).

   Conventions
   - Decisions happen on grid days (every 5th trading day). A decision at the close of day t uses
     data up to t and is filled at the close of day t + delay.
   - Every signal points the same way: higher should mean a higher future return, as published.
   - Books are dollar-neutral with gross exposure 1: half long, half short. Returns are on that 1. */
(function (root) {
  "use strict";
  const DAYS = 252, EULER = 0.5772156649015329;

  const SIGNALS = [
    ["rev5", "1-week reversal", "Price", "Last week's losers beat its winners"],
    ["resid", "Residual reversal", "Price", "Stocks cheap against their sector ETF drift back"],
    ["rev21", "1-month reversal", "Price", "Last month's losers beat its winners"],
    ["mom12", "12-month momentum", "Price", "Winners of the past year, skipping the last month"],
    ["mom6", "6-month momentum", "Price", "Winners of the past six months, skipping the last"],
    ["resmom", "Residual momentum", "Price", "Momentum after removing the market's part"],
    ["high52", "Near 52-week high", "Price", "Stocks close to their high keep rising"],
    ["season", "Seasonality", "Price", "Same four weeks in earlier years"],
    ["ltrev", "3-year reversal", "Price", "Long-run losers recover"],
    ["lowvol", "Low volatility", "Risk", "Calm stocks earn more per unit of risk"],
    ["lowbeta", "Low beta", "Risk", "Low market sensitivity is underpriced"],
    ["lottery", "No lottery days", "Risk", "Stocks with a recent big up day disappoint"],
    ["earnings_yield", "Earnings yield", "Fundamental", "Yearly profit over market value"],
    ["book_to_market", "Book to market", "Fundamental", "Book equity over market value"],
    ["gross_prof", "Gross profitability", "Fundamental", "Gross profit over assets"],
    ["asset_growth", "Low asset growth", "Fundamental", "Firms that expand slowly do better"],
    ["accruals", "Low accruals", "Fundamental", "Profits backed by cash"],
    ["net_buyback", "Net buybacks", "Fundamental", "Shrinking share count"],
    ["rd_intensity", "R&D intensity", "Fundamental", "Research spending over assets"],
    ["sue", "Earnings surprise", "Event", "Beat last year's quarter by more than usual"],
    ["ear", "Earnings reaction", "Event", "Three-day move around the filing carries on"],
  ].map(([id, name, family, why]) => ({ id, name, family, why }));

  const METHODS = [
    { id: "equal", name: "Equal weight", why: "Every live signal counts the same. Nothing is fitted." },
    { id: "ic", name: "Track record", why: "Weight by each signal's t-statistic over the past three years. Losers get zero." },
    { id: "kalman", name: "Kalman filter", why: "Each signal's strength is a drifting hidden state, updated after every period." },
    { id: "raw", name: "Optimised, raw", why: "Best weights from the past three years' correlations, noise included." },
    { id: "mp", name: "Optimised, noise-cleaned", why: "The same after Marchenko-Pastur cleaning flattens correlations that look like noise." },
    { id: "best", name: "Best single signal", why: "No stacking: whichever signal did best over the past three years." },
  ];

  const HEDGE = { "Information Technology": "XLK", "Industrials": "XLI", "Financials": "XLF", "Health Care": "XLV", "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Energy": "XLE", "Utilities": "XLU", "Materials": "XLB", "Communication Services": "SPY", "Real Estate": "VNQ" };

  const DEFAULTS = {
    method: "equal", on: SIGNALS.map(s => s.id),
    step: 4,          // grid steps between rebalances: 1 = weekly, 4 = every four weeks
    names: 50,        // stocks per side
    liquid: 50,       // trade only the top x% by dollar volume at the time
    buffer: true,     // keep a holding until it leaves the top (or bottom) 2 x names
    neutral: true,    // compare stocks only with their own sector
    hedge: true,      // offset the book's market beta with SPY
    cost: 5,          // bp per dollar traded: half-spread plus slippage
    borrow: 1,        // % a year on the short side
    delay: 1,
  };
  const HISTORY = 756, START = 252 + HISTORY + 5;       // three years to learn from before the first trade

  const bytes = b64 => { const s = atob(b64), a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a; };

  function decode(raw) {
    const n = raw.dates.length, lp = {};
    for (const [t, r] of Object.entries(raw.t)) {
      const d = new Int16Array(bytes(r.d).buffer), a = new Float64Array(n).fill(NaN);
      let q = 0; a[r.s] = 0;
      for (let i = 0; i < d.length; i++) { q += d[i]; a[r.s + 1 + i] = q / 1e4; }
      const off = Math.log(r.p) - a[n - 1];             // the last value becomes the log of the last price
      for (let i = r.s; i < n; i++) a[i] += off;
      lp[t] = a;
    }
    const stocks = raw.f.stocks, sectors = [...new Set(stocks.map(s => raw.t[s].g))].sort();
    const f = {};
    const G = raw.f.days.length, N = stocks.length;
    for (const [k, v] of Object.entries(raw.f.sig)) {   // spread snapshots over the grid: each day uses the latest one
      const a = new Int8Array(bytes(v.d).buffer), out = (f[k] = new Int8Array(G * N).fill(-128)), first = (G - 1) % v.e;
      for (let g = first; g < G; g++) { const r = Math.floor((g - first) / v.e); out.set(a.subarray(r * N, (r + 1) * N), g * N); }
    }
    return { liq: f.liq, dates: raw.dates, asof: raw.asof, source: raw.source, n, lp, stocks, sectors, sector: stocks.map(s => sectors.indexOf(raw.t[s].g)),
      price: stocks.map(s => raw.t[s].p), adv: stocks.map(s => raw.t[s].v), grid: raw.f.days, f };
  }

  // ---- raw signal values ---------------------------------------------------------------------------
  function betaTo(y, m, t, w) {
    let my = 0, mm = 0, c = 0, v = 0;
    for (let i = t - w + 1; i <= t; i++) { my += y[i] - y[i - 1]; mm += m[i] - m[i - 1]; }
    my /= w; mm /= w;
    for (let i = t - w + 1; i <= t; i++) { const u = m[i] - m[i - 1] - mm; c += u * (y[i] - y[i - 1] - my); v += u * u; }
    return { beta: c / v, my, mm };
  }

  /* Avellaneda-Lee s-score: 60 days of returns regressed on the sector ETF, cumulative residual fitted
     as a mean-reverting process, distance from equilibrium in standard deviations. */
  function sscore(y, x, t, w) {
    const { beta, my, mm } = betaTo(y, x, t, w), n = w - 1;
    let X = 0, a = 0, b = 0, aa = 0, ab = 0, bb = 0;
    for (let i = t - w + 1; i <= t; i++) {
      const prev = X;
      X += y[i] - y[i - 1] - my - beta * (x[i] - x[i - 1] - mm);
      if (i > t - w + 1) { a += prev; b += X; aa += prev * prev; ab += prev * X; bb += X * X; }
    }
    const den = aa - a * a / n, phi = (ab - a * b / n) / den;
    if (!(phi > 0 && phi < 1)) return NaN;
    const c = (b - phi * a) / n, rss = bb - b * b / n - phi * phi * den;
    return (X - c / (1 - phi)) / Math.sqrt(rss / (n - 2) / (1 - phi * phi));
  }

  function priceSignals(p, spy, etf, t) {
    const o = {}, has = k => t - k >= 0 && p[t - k] === p[t - k];
    if (has(5)) o.rev5 = -(p[t] - p[t - 5]);
    if (has(60) && etf) o.resid = -sscore(p, etf, t, 60);
    if (has(21)) {
      o.rev21 = -(p[t] - p[t - 21]);
      let m = -Infinity; for (let i = t - 20; i <= t; i++) m = Math.max(m, p[i] - p[i - 1]);
      o.lottery = -m;
    }
    if (has(126)) {
      o.mom6 = p[t - 21] - p[t - 126];
      const u = (p[t] - p[t - 126]) / 126; let v = 0;
      for (let i = t - 125; i <= t; i++) v += (p[i] - p[i - 1] - u) ** 2;
      o.lowvol = -Math.sqrt(v / 125);
    }
    if (has(252)) {
      o.mom12 = p[t - 21] - p[t - 252];
      let hi = -Infinity; for (let i = t - 251; i <= t; i++) hi = Math.max(hi, p[i]);
      o.high52 = p[t] - hi;
      const { beta } = betaTo(p, spy, t, 252);
      o.lowbeta = -beta; o.beta = beta;
      let s = 0, ss = 0;
      for (let i = t - 251; i <= t - 21; i++) { const e = p[i] - p[i - 1] - beta * (spy[i] - spy[i - 1]); s += e; ss += e * e; }
      o.resmom = s / Math.sqrt(ss);
    }
    if (has(504)) {
      let s = 0, k = 1;
      for (; k <= 5 && has(252 * k); k++) s += p[t - 252 * k + 20] - p[t - 252 * k];
      o.season = s / (k - 1);
    }
    if (has(756)) o.ltrev = -(p[t - 252] - p[t - 756]);
    return o;
  }

  /* All signals on every grid day, turned into comparable scores: percentile rank, minus the sector
     average when `neutral`, scaled to standard deviation 1. A stock without data scores 0. Only stocks
     in the top `liquid` % by dollar volume on that day take part. */
  function signals(mk, neutral, liquid, tick) {
    const G = mk.grid.length, N = mk.stocks.length, S = SIGNALS.length;
    if (!mk.raw) {
      mk.raw = SIGNALS.map(() => new Float32Array(G * N).fill(NaN));
      mk.beta = new Float32Array(G * N).fill(NaN);
      for (let j = 0; j < N; j++) {
        const p = mk.lp[mk.stocks[j]], etf = mk.lp[HEDGE[mk.sectors[mk.sector[j]]]];
        for (let g = 0; g < G; g++) {
          const o = priceSignals(p, mk.lp.SPY, etf, mk.grid[g]);
          for (let s = 0; s < S; s++) { const v = o[SIGNALS[s].id]; if (v !== undefined) mk.raw[s][g * N + j] = v; }
          if (o.beta !== undefined) mk.beta[g * N + j] = o.beta;
        }
        if (tick && j % 25 === 0) tick(j / N);
      }
      SIGNALS.forEach((s, k) => { const f = mk.f[s.id]; if (f) for (let i = 0; i < G * N; i++) mk.raw[k][i] = f[i] === -128 ? NaN : f[i]; });
    }
    const key = (neutral ? "zn" : "zp") + liquid, floor = 100 - 2 * liquid;       // ranks run from -100 to 100
    if (mk.zkey === key) return mk.zs;
    const can = new Uint8Array(G * N);
    for (let i = 0; i < G * N; i++) can[i] = mk.liq[i] !== -128 && mk.liq[i] >= floor ? 1 : 0;
    const z = SIGNALS.map(() => new Float32Array(G * N)), live = SIGNALS.map(() => new Uint8Array(G));
    const idx = new Int32Array(N), K = mk.sectors.length;
    for (let s = 0; s < S; s++) for (let g = 0; g < G; g++) {
      const r = mk.raw[s], o = g * N; let m = 0;
      for (let j = 0; j < N; j++) if (can[o + j] && Number.isFinite(r[o + j])) idx[m++] = j;
      if (m < 60) continue;
      const ord = Array.from(idx.subarray(0, m)).sort((a, b) => r[o + a] - r[o + b] || a - b), out = z[s];
      for (let i = 0; i < m;) {                          // ties share their average rank
        let e = i; while (e + 1 < m && r[o + ord[e + 1]] === r[o + ord[i]]) e++;
        for (let q = i; q <= e; q++) out[o + ord[q]] = ((i + e) / 2 + 0.5) / m - 0.5;
        i = e + 1;
      }
      const sum = new Float64Array(K), cnt = new Float64Array(K);
      for (const j of ord) { const c = neutral ? mk.sector[j] : 0; sum[c] += out[o + j]; cnt[c]++; }
      let v = 0;
      for (const j of ord) { const c = neutral ? mk.sector[j] : 0; out[o + j] -= sum[c] / cnt[c]; v += out[o + j] ** 2; }
      const sd = Math.sqrt(v / m);
      if (!(sd > 0)) { for (const j of ord) out[o + j] = 0; continue; }
      for (const j of ord) out[o + j] /= sd;
      live[s][g] = 1;
    }
    mk.zkey = key; mk.sched = {};
    return (mk.zs = { z, live, can, G, N, S });
  }

  // ---- linear algebra ------------------------------------------------------------------------------
  /* Eigen-decomposition of a symmetric matrix (Jacobi). Returns values (descending) and vectors as columns. */
  function eigen(A) {
    const n = A.length, a = A.map(r => Float64Array.from(r)), v = a.map((_, i) => { const r = new Float64Array(n); r[i] = 1; return r; });
    for (let sweep = 0; sweep < 60; sweep++) {
      let off = 0;
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) off += a[i][j] ** 2;
      if (off < 1e-20) break;
      for (let p = 0; p < n; p++) for (let q = p + 1; q < n; q++) {
        if (Math.abs(a[p][q]) < 1e-300) continue;
        const th = (a[q][q] - a[p][p]) / (2 * a[p][q]), t = (th >= 0 ? 1 : -1) / (Math.abs(th) + Math.sqrt(th * th + 1)), c = 1 / Math.sqrt(t * t + 1), s = t * c;
        for (let k = 0; k < n; k++) { const x = a[k][p], y = a[k][q]; a[k][p] = c * x - s * y; a[k][q] = s * x + c * y; }
        for (let k = 0; k < n; k++) { const x = a[p][k], y = a[q][k]; a[p][k] = c * x - s * y; a[q][k] = s * x + c * y; }
        for (let k = 0; k < n; k++) { const x = v[k][p], y = v[k][q]; v[k][p] = c * x - s * y; v[k][q] = s * x + c * y; }
      }
    }
    const order = a.map((r, i) => i).sort((i, j) => a[j][j] - a[i][i]);
    return { values: order.map(i => a[i][i]), vectors: v.map(r => order.map(i => r[i])) };
  }

  /* Marchenko-Pastur cleaning of a correlation matrix estimated from T observations: eigenvalues below
     the upper edge (1 + sqrt(N/T))^2 can't be told from noise, so they are replaced by their average. */
  function cleanCorrelation(C, T) {
    const n = C.length, { values, vectors } = eigen(C), edge = (1 + Math.sqrt(n / T)) ** 2;
    const noise = values.filter(v => v < edge), avg = noise.reduce((a, b) => a + b, 0) / (noise.length || 1);
    const val = values.map(v => (v < edge ? avg : v)), out = C.map(() => new Float64Array(n));
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { let s = 0; for (let k = 0; k < n; k++) s += vectors[i][k] * val[k] * vectors[j][k]; out[i][j] = s; }
    const d = out.map((r, i) => Math.sqrt(r[i]));
    return { C: out.map((r, i) => r.map((x, j) => x / d[i] / d[j])), values, edge, kept: values.length - noise.length };
  }

  function solve(A, b) {
    const n = b.length, m = A.map((r, i) => [...r, b[i]]);
    for (let i = 0; i < n; i++) {
      let p = i; for (let k = i + 1; k < n; k++) if (Math.abs(m[k][i]) > Math.abs(m[p][i])) p = k;
      [m[i], m[p]] = [m[p], m[i]];
      for (let k = i + 1; k < n; k++) { const f = m[k][i] / m[i][i]; if (f) for (let j = i; j <= n; j++) m[k][j] -= f * m[i][j]; }
    }
    const x = new Array(n);
    for (let i = n - 1; i >= 0; i--) { let s = m[i][n]; for (let j = i + 1; j < n; j++) s -= m[i][j] * x[j]; x[i] = s / m[i][i]; }
    return x;
  }

  function correlation(cols) {
    const T = cols[0].length, z = cols.map(c => { const m = c.reduce((a, b) => a + b, 0) / T, sd = Math.sqrt(c.reduce((a, b) => a + (b - m) ** 2, 0)); return c.map(v => (v - m) / (sd || 1)); });
    return z.map(a => z.map(b => { let s = 0; for (let i = 0; i < T; i++) s += a[i] * b[i]; return s; }));
  }

  // ---- learning the weights ------------------------------------------------------------------------
  /* Rebalance schedule plus what each signal alone earned in each period (gross of costs), counted back
     from the last grid day so today is always a rebalance. */
  function schedule(mk, sg, c) {
    const key = [c.step, c.delay, c.neutral].join();
    if (mk.sched[key]) return mk.sched[key];
    const { z, live, G, N, S } = sg, at = [];
    for (let g = G - 1; g >= 0; g -= c.step) if (mk.grid[g] >= 252) at.unshift(g);
    const P = at.length, ret = SIGNALS.map(() => new Float64Array(P).fill(NaN)), fwd = new Float64Array(N);
    for (let k = 0; k + 1 < P; k++) {
      const a = mk.grid[at[k]] + c.delay, b = mk.grid[at[k + 1]] + c.delay;
      if (b >= mk.n) continue;
      for (let j = 0; j < N; j++) { const p = mk.lp[mk.stocks[j]]; fwd[j] = p[a] === p[a] ? Math.exp(p[b] - p[a]) - 1 : 0; }
      for (let s = 0; s < S; s++) if (live[s][at[k]]) {
        let r = 0, g = 0; const o = at[k] * N;
        for (let j = 0; j < N; j++) { r += z[s][o + j] * fwd[j]; g += Math.abs(z[s][o + j]); }
        ret[s][k] = r / g;
      }
    }
    return (mk.sched[key] = { at, ret });
  }

  /* Signal weights for the decision at rebalance k. Only periods whose returns were complete by then. */
  function weights(mk, sg, sch, c, k) {
    const on = SIGNALS.map((s, i) => i).filter(i => c.on.includes(SIGNALS[i].id) && sg.live[i][sch.at[k]]), w = new Float64Array(SIGNALS.length);
    const put = (ids, v) => { let t = 0; v = v.map(x => (Number.isFinite(x) ? Math.max(0, x) : 0)); v.forEach(x => (t += x)); if (t > 0) ids.forEach((i, q) => (w[i] = v[q] / t)); else on.forEach(i => (w[i] = 1 / on.length)); return w; };
    const eq = () => put(on, on.map(() => 1));
    if (!on.length || c.method === "equal") return on.length ? eq() : w;
    const last = k - 1 - (c.delay > 0 ? 1 : 0), T = Math.floor(HISTORY / 5 / c.step), from = last - T + 1;
    const past = i => { const a = []; for (let q = Math.max(0, from); q <= last; q++) if (Number.isFinite(sch.ret[i][q])) a.push(sch.ret[i][q]); return a; };
    const H = on.map(past), ok = on.filter((_, q) => H[q].length >= T * 0.9), h = H.filter(a => a.length >= T * 0.9);
    if (!ok.length) return eq();
    const len = Math.min(...h.map(a => a.length)), cut = h.map(a => a.slice(a.length - len));
    const mean = cut.map(a => a.reduce((x, y) => x + y, 0) / len), sd = cut.map((a, i) => Math.sqrt(a.reduce((x, y) => x + (y - mean[i]) ** 2, 0) / (len - 1)));
    const sr = mean.map((m, i) => m / sd[i]);
    if (c.method === "ic") return put(ok, sr);
    if (c.method === "best") { const b = sr.indexOf(Math.max(...sr)); w[ok[b]] = 1; return w; }
    if (c.method === "kalman") {
      // y = x + noise, x a random walk; returns are scaled to noise variance 1. The gain settles near 10%.
      return put(ok, ok.map((i, q) => {
        let x = 0, P = 0.05;
        for (let t = 0; t <= last; t++) { const r = sch.ret[i][t]; if (!Number.isFinite(r)) continue; P += 0.01; const K = P / (P + 1); x += K * (r / sd[q] - x); P *= 1 - K; }
        return x;
      }));
    }
    let C = correlation(cut);
    if (c.method === "mp") C = cleanCorrelation(C, len).C;
    C = C.map((r, i) => Array.from(r, (v, j) => (i === j ? v + 1e-6 : v)));
    return put(ok, solve(C, sr));                       // scores already have equal size, so no division by sd
  }

  // ---- the book ------------------------------------------------------------------------------------
  function score(sg, w, g) {
    const s = new Float64Array(sg.N), o = g * sg.N;
    w.forEach((x, i) => { if (x) for (let j = 0; j < sg.N; j++) s[j] += x * sg.z[i][o + j]; });
    return s;
  }

  function choose(s, tradable, held, K, buffer) {
    const ord = Array.from(s.keys()).filter(j => tradable(j)).sort((a, b) => s[b] - s[a] || a - b), n = ord.length;
    K = Math.min(K, Math.floor(n / 2));
    const side = (list, sign) => {
      const zone = new Set(list.slice(0, 2 * K)), keep = buffer ? list.filter(j => held[j] * sign > 0 && zone.has(j)).slice(0, K) : [], out = new Set(keep);
      for (const j of list) { if (out.size >= K) break; out.add(j); }
      return out;
    };
    // the two ends can only meet when nearly every stock is held: then the higher rank wins
    const L = side(ord.slice(0, Math.ceil(n / 2)), 1), B = side(ord.slice(Math.ceil(n / 2)).reverse(), -1);
    return { L, B };
  }

  function backtest(mk, cfg) {
    const c = { ...DEFAULTS, ...cfg }, sg = signals(mk, c.neutral, c.liquid), sch = schedule(mk, sg, c), N = sg.N;
    const net = new Float64Array(mk.n), gross = new Float64Array(mk.n), W = [], turns = [];
    let start = null, pos = new Float64Array(N), hedge = 0, cost = 0, borrow = 0, turnover = 0;
    const lp = mk.stocks.map(s => mk.lp[s]), spy = mk.lp.SPY;
    for (let k = 0; k < sch.at.length; k++) {
      const g = sch.at[k], t = mk.grid[g];
      if (t < START) continue;
      const w = weights(mk, sg, sch, c, k);
      W.push({ t, w });
      const s = score(sg, w, g), pick = choose(s, j => sg.can[g * N + j] && lp[j][t] === lp[j][t], pos, c.names, c.buffer), K = pick.L.size;
      const fill = t + c.delay;
      if (fill >= mk.n) { W[W.length - 1].pick = pick; W[W.length - 1].score = s; continue; }
      if (start == null) start = fill;
      const next = new Float64Array(N); let b = 0, trade = 0;
      for (const j of pick.L) next[j] = 0.5 / K;
      for (const j of pick.B) next[j] = -0.5 / K;
      if (c.hedge) for (let j = 0; j < N; j++) if (next[j]) b += next[j] * (Number.isFinite(mk.beta[g * N + j]) ? mk.beta[g * N + j] : 1);
      for (let j = 0; j < N; j++) trade += Math.abs(next[j] - pos[j]);
      turnover += trade; trade += Math.abs(-b - hedge);
      net[fill] -= trade * c.cost / 1e4; cost += trade * c.cost / 1e4; turns.push(trade);
      // hold these shares until the next fill; weights drift with prices
      pos = next; hedge = -b;
      const end = k + 1 < sch.at.length ? Math.min(mk.grid[sch.at[k + 1]] + c.delay, mk.n - 1) : mk.n - 1;
      for (let d = fill + 1; d <= end; d++) {
        let r = 0, short = 0;
        for (let j = 0; j < N; j++) if (pos[j]) { const m = Math.exp(lp[j][d] - lp[j][d - 1]) - 1; r += pos[j] * m; if (pos[j] < 0) short -= pos[j]; pos[j] *= 1 + m; }
        const m = Math.exp(spy[d] - spy[d - 1]) - 1; r += hedge * m; if (hedge < 0) short -= hedge; hedge *= 1 + m;
        const f = short * c.borrow / 100 / DAYS;
        gross[d] += r; net[d] += r - f; borrow += f;
      }
      W[W.length - 1].pick = pick; W[W.length - 1].score = s;
    }
    const years = (mk.n - start) / DAYS;
    return { cfg: c, net, gross, W, start, held: pos, hedge, turnover: turnover / years, cost: cost / years, borrow: borrow / years };
  }

  // ---- statistics ----------------------------------------------------------------------------------
  function erfc(x) {
    const t = 1 / (1 + 0.5 * Math.abs(x)), r = t * Math.exp(-x * x - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
    return x >= 0 ? r : 2 - r;
  }
  const ncdf = z => 0.5 * erfc(-z / Math.SQRT2);
  function nppf(p) { let lo = -9, hi = 9; for (let i = 0; i < 80; i++) { const m = (lo + hi) / 2; if (ncdf(m) < p) lo = m; else hi = m; } return (lo + hi) / 2; }

  function stats(r, a, b) {
    const n = b - a; let m = 0, v = 0, g3 = 0, g4 = 0, eq = 1, hi = 1, dd = 0;
    for (let i = a; i < b; i++) { m += r[i]; eq *= 1 + r[i]; if (eq > hi) hi = eq; dd = Math.min(dd, eq / hi - 1); }
    m /= n;
    for (let i = a; i < b; i++) v += (r[i] - m) ** 2;
    const sp = Math.sqrt(v / n), sd = Math.sqrt(v / (n - 1));
    for (let i = a; i < b; i++) { const u = (r[i] - m) / sp; g3 += u ** 3; g4 += u ** 4; }
    return { n, sharpe: m / sd * Math.sqrt(DAYS), ann: m * DAYS, vol: sd * Math.sqrt(DAYS), dd, total: eq - 1, skew: g3 / n, kurt: g4 / n, t: m / sd * Math.sqrt(n) };
  }

  /* Deflated Sharpe ratio (Bailey and Lopez de Prado, 2014): the chance that the true Sharpe is above
     zero once you allow for skew, fat tails and having picked this result out of `trials` attempts. */
  function deflated(st, trials) {
    const N = trials.length; let bar = 0;
    if (N > 1) {
      const m = trials.reduce((a, b) => a + b, 0) / N, sd = Math.sqrt(trials.reduce((a, b) => a + (b - m) ** 2, 0) / (N - 1));
      bar = sd * ((1 - EULER) * nppf(1 - 1 / N) + EULER * nppf(1 - 1 / (N * Math.E)));
    }
    const s = st.sharpe / Math.sqrt(DAYS), d = Math.sqrt(Math.max(1e-12, 1 - st.skew * s + (st.kurt - 1) / 4 * s * s));
    return { p: ncdf((s - bar / Math.sqrt(DAYS)) * Math.sqrt(st.n - 1) / d), bar };
  }

  function rankIC(z, o, fwd, ok, N) {
    const ids = []; for (let j = 0; j < N; j++) if (ok(j) && z[o + j] !== 0) ids.push(j);
    if (ids.length < 60) return NaN;
    const rk = f => { const s = ids.slice().sort((a, b) => f(a) - f(b)), r = {}; s.forEach((j, i) => (r[j] = i)); return r; };
    const a = rk(j => z[o + j]), b = rk(j => fwd[j]), m = (ids.length - 1) / 2; let c = 0, v = 0;
    for (const j of ids) { c += (a[j] - m) * (b[j] - m); v += (a[j] - m) ** 2; }
    return c / v;
  }

  /* Scorecard for each signal alone from the first trading day: mean rank correlation with the next
     1, 4 and 12 weeks (non-overlapping samples), and correlations between the signals' returns. */
  function scorecard(mk, cfg) {
    const c = { ...DEFAULTS, ...cfg }, sg = signals(mk, c.neutral, c.liquid), { N, G } = sg, rows = SIGNALS.map(s => ({ ...s, ic: [] }));
    [1, 4, 12].forEach((h, q) => {
      const vals = SIGNALS.map(() => []), fwd = new Float64Array(N);
      for (let g = G - 1 - h; g >= 0 && mk.grid[g] >= START; g -= h) {
        const a = mk.grid[g] + c.delay, b = mk.grid[g + h] + c.delay; if (b >= mk.n) continue;
        for (let j = 0; j < N; j++) { const p = mk.lp[mk.stocks[j]]; fwd[j] = p[b] - p[a]; }
        for (let s = 0; s < sg.S; s++) if (sg.live[s][g]) { const v = rankIC(sg.z[s], g * N, fwd, j => fwd[j] === fwd[j], N); if (v === v) vals[s].push(v); }
      }
      vals.forEach((v, s) => { const n = v.length, m = v.reduce((x, y) => x + y, 0) / n, sd = Math.sqrt(v.reduce((x, y) => x + (y - m) ** 2, 0) / (n - 1)); rows[s].ic[q] = { mean: m, t: m / sd * Math.sqrt(n), n }; });
    });
    const sch = schedule(mk, sg, c), k0 = sch.at.findIndex(g => mk.grid[g] >= START), use = [];
    for (let k = k0; k < sch.at.length; k++) if (sch.ret.every(r => Number.isFinite(r[k]))) use.push(k);
    const cols = sch.ret.map(r => use.map(k => r[k])), C = correlation(cols), mp = cleanCorrelation(C, use.length);
    return { rows, C, eig: mp.values, edge: mp.edge, kept: mp.kept, T: use.length };
  }

  /* Whole-share orders for `capital` dollars of gross exposure, half long and half short. */
  function orders(mk, bt, capital) {
    const last = bt.W[bt.W.length - 1], K = last.pick.L.size, each = capital / 2 / K, out = [];
    for (const [set, side] of [[last.pick.L, 1], [last.pick.B, -1]]) for (const j of set) { const q = Math.floor(each / mk.price[j]); out.push({ j, side, q, value: q * mk.price[j] }); }
    return out;
  }

  const api = { DAYS, SIGNALS, METHODS, DEFAULTS, START, decode, priceSignals, sscore, signals, eigen, cleanCorrelation, solve, correlation, schedule, weights, score, choose, backtest, stats, deflated, scorecard, orders, ncdf, nppf };
  root.Engine = api;
  if (typeof module !== "undefined") module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
