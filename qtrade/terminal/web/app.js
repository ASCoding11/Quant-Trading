"use strict";
{
  const $ = id => document.getElementById(id), { SIGNALS, METHODS, DEFAULTS } = Engine, KEY = "signal-stack-v1";
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const minus = s => String(s).replace("-", "\u2212"), num = (x, d = 2) => (Number.isFinite(x) ? minus(x.toFixed(d)) : "n/a"), pct = (x, d = 1) => (Number.isFinite(x) ? minus((x * 100).toFixed(d)) + "%" : "n/a");
  const usd = x => "$" + Math.round(x).toLocaleString("en-US"), many = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" "), day = d => `${+d.slice(6)} ${MON[d.slice(4, 6) - 1]} ${d.slice(0, 4)}`;
  const NUMS = ["names", "cost", "borrow"], SELS = ["step", "liquid", "delay"], CKS = ["neutral", "hedge", "buffer"];

  let saved = {}; try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
  const S = { cfg: { ...DEFAULTS, ...saved.cfg }, capital: saved.capital || 10000, stock: saved.stock || "", trials: saved.trials || {} };
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch {} };
  let mk = null, res = {}, now = null, card = null, cardKey = "", id = 0, timer = 0, done = false;
  const worker = new Worker("worker.js");
  worker.onerror = e => { $("what").textContent = "The calculator could not start: " + (e.message || "unknown error"); };

  // ---- loading
  async function load() {
    const r = await fetch("prices.json"); if (!r.ok) throw Error("prices.json: " + r.status);
    const rd = r.body.getReader(), parts = []; let got = 0;
    for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); got += value.length; $("bar").value = Math.min(0.6, got / 24e6); $("what").textContent = `${(got / 1e6).toFixed(1)} MB received`; }
    $("what").textContent = "Scoring 21 signals for every stock and week";
    worker.postMessage({ load: JSON.parse(await new Blob(parts).text()) });
  }
  worker.onmessage = e => {
    const m = e.data;
    if (m.type === "progress") $("bar").value = 0.6 + 0.4 * m.p;
    else if (m.type === "ready") { mk = m; $("load").hidden = true; $("asof").textContent = "Closing prices to " + day(mk.dates[mk.dates.length - 1]); $("all").innerHTML = mk.stocks.map(s => `<option value="${esc(s)}">`).join(""); route(); run(); }
    else if (m.id !== id) return;
    else if (m.type === "main") { now = m.today; res = { [m.method]: m.r }; document.querySelectorAll(".busy").forEach(x => x.classList.remove("busy")); draw(); }
    else if (m.type === "method") { res[m.method] = m.r; draw(); }
    else if (m.type === "done") { done = true; log(); draw(); }
    else if (m.type === "card") { card = m.card; cardKey = m.key; drawCard(); }
  };
  const ckey = () => [S.cfg.neutral, S.cfg.liquid, S.cfg.step, S.cfg.delay].join();
  function run() {
    keep(); form(); if (!mk) return; done = false; id++;
    ["hero", "methods", "longs", "shorts", "detail"].forEach(x => $(x).classList.add("busy"));
    clearTimeout(timer); timer = setTimeout(() => { worker.postMessage({ run: S.cfg, id }); needCard(); }, 120);
  }
  function needCard() { if (view() === "signals" && ckey() !== cardKey) { $("shead").textContent = "Scoring each signal alone"; worker.postMessage({ card: S.cfg, id }); } }

  /* Every distinct version tried on this data is a lottery ticket. The log feeds the deflated Sharpe. */
  function log() {
    const { method, ...c } = S.cfg, base = JSON.stringify([mk.asof, { ...c, on: [...c.on].sort() }]);
    for (const [m, r] of Object.entries(res)) S.trials[m + base] = +r.all.sharpe.toFixed(4);
    const k = Object.keys(S.trials); if (k.length > 3000) k.slice(0, k.length - 3000).forEach(x => delete S.trials[x]);
    keep();
  }

  // ---- views
  const VIEWS = ["stack", "today", "signals"], view = () => (VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "stack");
  function route() {
    if (!mk) return;
    VIEWS.forEach(v => ($(v).hidden = v !== view()));
    document.querySelectorAll("nav a").forEach(a => (a.hash.slice(1) === view() ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
    needCard(); draw(); drawCard();
  }
  addEventListener("hashchange", route);

  function form() {
    NUMS.concat(SELS).forEach(k => { if (document.activeElement !== $(k)) $(k).value = S.cfg[k]; });
    CKS.forEach(k => ($(k).checked = S.cfg[k])); if (document.activeElement !== $("capital")) $("capital").value = S.capital;
  }
  NUMS.forEach(k => $(k).addEventListener("change", () => { const e = $(k), v = Math.min(+e.max, Math.max(+e.min, +e.value)); S.cfg[k] = e.value === "" || !Number.isFinite(v) ? DEFAULTS[k] : k === "names" ? Math.round(v) : v; e.value = S.cfg[k]; run(); }));
  SELS.forEach(k => $(k).addEventListener("change", () => { S.cfg[k] = +$(k).value; run(); }));
  CKS.forEach(k => $(k).addEventListener("change", () => { S.cfg[k] = $(k).checked; run(); }));
  $("reset").onclick = () => { S.cfg = { ...DEFAULTS, on: [...DEFAULTS.on] }; run(); };
  $("capital").addEventListener("input", () => { const v = +$("capital").value; if (v > 0) { S.capital = v; keep(); drawToday(); } });
  $("find").addEventListener("input", () => { const t = $("find").value.trim().toUpperCase().replace(".", "-"); if (mk && mk.stocks.includes(t)) { S.stock = t; keep(); drawDetail(); } });

  // ---- charts
  const tip = (e, html) => { const t = $("tip"); t.innerHTML = html; t.hidden = false; const x = Math.min(e.clientX + 14, innerWidth - t.offsetWidth - 8), y = e.clientY + 16 + t.offsetHeight > innerHeight ? e.clientY - t.offsetHeight - 12 : e.clientY + 16; t.style.left = Math.max(8, x) + "px"; t.style.top = y + "px"; };
  const untip = () => ($("tip").hidden = true);
  function ticks(lo, hi, n) { const s = 10 ** Math.floor(Math.log10((hi - lo) / n)), q = [1, 2, 5, 10].map(k => k * s).find(k => (hi - lo) / k <= n) || s * 10, a = []; for (let v = Math.ceil(lo / q) * q; v <= hi + 1e-12; v += q) a.push(v); return a; }
  const nameOf = m => METHODS.find(x => x.id === m).name;

  function drawCurve() {
    const svg = $("curve"), W = svg.clientWidth, H = 380, me = S.cfg.method; if (!W || !res[me]) return;
    const start = res[me].start, dates = mk.dates.slice(start), n = dates.length, keys = Object.keys(res).filter(k => k !== me).concat(me);
    const eq = {}; let lo = 0, hi = 0;
    for (const k of keys) { let v = 1; eq[k] = Array.from(res[k].net, r => { v *= 1 + r; lo = Math.min(lo, v - 1); hi = Math.max(hi, v - 1); return v - 1; }); }
    const L = 48, R = W > 620 ? 178 : 12, T = 10, B = 28, x = i => L + (W - L - R) * i / (n - 1), y = v => T + (H - T - B) * (hi - v) / (hi - lo || 1);
    const step = Math.max(1, Math.floor(n / 700)), path = a => { let s = ""; for (let i = 0; i < n; i += step) s += (i ? "L" : "M") + x(i).toFixed(1) + " " + y(a[i]).toFixed(1); return s + "L" + x(n - 1).toFixed(1) + " " + y(a[n - 1]).toFixed(1); };
    const look = k => (k === me ? ["var(--red)", 3] : k === "best" ? ["var(--ink)", 2] : ["var(--faint)", 1.5]);
    let g = ticks(lo, hi, 5).map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${Math.abs(v) < 1e-9 ? "var(--ink)" : "var(--line)"}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${pct(v, 0)}</text>`).join("");
    const every = W < 620 ? 3 : 1; dates.forEach((d, i) => { if (i && d.slice(0, 4) !== dates[i - 1].slice(0, 4) && d.slice(0, 4) % every === 0 && x(i) < W - R - 20) g += `<text x="${x(i)}" y="${H - 8}">${d.slice(0, 4)}</text>`; });
    g += keys.map(k => `<path d="${path(eq[k])}" fill="none" stroke="${look(k)[0]}" stroke-width="${look(k)[1]}" stroke-linejoin="round"/>`).join("");
    if (R > 100) { const lab = keys.map(k => ({ k, y: y(eq[k][n - 1]) })).sort((a, b) => a.y - b.y); for (let i = 1; i < lab.length; i++) lab[i].y = Math.max(lab[i].y, lab[i - 1].y + 17); const over = lab.length ? lab[lab.length - 1].y - (H - B) : 0; if (over > 0) { lab[lab.length - 1].y -= over; for (let i = lab.length - 2; i >= 0; i--) lab[i].y = Math.min(lab[i].y, lab[i + 1].y - 17); }
      g += lab.map(l => `<circle cx="${W - R + 9}" cy="${l.y}" r="4" fill="${look(l.k)[0]}"/><text x="${W - R + 18}" y="${l.y + 4}" style="fill:var(--ink);font-weight:${l.k === me ? 600 : 400}">${nameOf(l.k)}</text>`).join(""); }
    $("key").hidden = R > 100;
    svg.innerHTML = g + `<line id="cross" y1="${T}" y2="${H - B}" stroke="var(--ink)" visibility="hidden"/><rect x="${L}" y="0" width="${W - L - R}" height="${H}" fill="transparent"/>`;
    svg.onpointermove = e => { const i = Math.round((e.clientX - svg.getBoundingClientRect().left - L) / (W - L - R) * (n - 1)); if (i < 0 || i >= n) return untip(); const c = $("cross"); c.setAttribute("x1", x(i)); c.setAttribute("x2", x(i)); c.setAttribute("visibility", "visible");
      tip(e, `<b>${day(dates[i])}</b><br>` + keys.slice().sort((a, b) => eq[b][i] - eq[a][i]).map(k => `${k === me ? "<b>" : ""}${nameOf(k)} ${pct(eq[k][i])}${k === me ? "</b>" : ""}`).join("<br>")); };
    svg.onpointerleave = () => { untip(); $("cross")?.setAttribute("visibility", "hidden"); };
  }

  // ---- stack view
  function draw() {
    if (!mk || !now) return;
    if (view() === "stack") drawStack(); if (view() === "today") drawToday();
  }
  function drawStack() {
    const me = S.cfg.method, r = res[me]; if (!r) return;
    const count = Array.from(now.w).filter(w => w > 0.0005).length, a = r.all, tries = Object.values(S.trials), d = Engine.deflated(a, tries.length ? tries : [a.sharpe]);
    $("head").textContent = me === "best" ? `The best single signal ${a.ann >= 0 ? "made" : "lost"} ${pct(Math.abs(a.ann))} a year after costs` : `Stacking ${many(S.cfg.on.length, "signal")} ${a.ann >= 0 ? "made" : "lost"} ${pct(Math.abs(a.ann))} a year after costs`;
    $("sub").textContent = !S.cfg.on.length ? "No signals are switched on, so the ranking means nothing. Switch some on." :
      `${nameOf(me)}, ${S.cfg.names} stocks bought and ${S.cfg.names} sold short, traded on real prices since ${day(mk.dates[r.start])}. Weights at each date use only what was known then. Today ${many(count, "signal")} carr${count === 1 ? "ies" : "y"} weight.` + (d.p < 0.95 ? " This result is too weak to tell from luck." : "");
    $("facts").innerHTML = [[num(a.sharpe), "Sharpe after costs"], [num(r.gross.sharpe), "Sharpe before costs"], [pct(a.dd, 0), "worst drop"], [pct(r.cost + r.borrow), "costs a year"], [pct(d.p, 0), `chance of a real edge, allowing for ${many(Math.max(1, tries.length), "version")} tried`]].map(([v, k]) => `<div><span class="big">${v}</span><span class="small mute" style="max-width:22ch">${k}</span></div>`).join("");
    $("methods").innerHTML = `<thead><tr><th class="name">Method<th>Sharpe<th>Before costs<th>2016 to 2020<th>Since 2021<th>Return a year<th>Worst drop<th>Turnover a year</thead><tbody>` + METHODS.map(m => { const q = res[m.id]; return `<tr class="pick ${m.id === me ? "on" : ""}" data-m="${m.id}"><td class="name"><button aria-pressed="${m.id === me}">${m.name}</button>` + (q ? [num(q.all.sharpe), num(q.gross.sharpe), num(q.early.sharpe), num(q.late.sharpe), pct(q.all.ann), pct(q.all.dd, 0), num(q.turnover, 0) + "x"] : Array(7).fill("…")).map(v => `<td>${v}`).join(""); }).join("");
    $("methodwhy").textContent = `${nameOf(me)}: ${METHODS.find(x => x.id === me).why}`;
    let last = ""; const top = Math.max(...now.w, 1e-9);
    $("siglist").innerHTML = SIGNALS.map((s, i) => (s.family !== last ? (last = s.family, `<div class="fam"><h3>${s.family}</h3><button data-f="${s.family}">${SIGNALS.filter(q => q.family === s.family).every(q => S.cfg.on.includes(q.id)) ? "All off" : "All on"}</button></div>`) : "") +
      `<label class="sig" for="s-${s.id}" title="${esc(s.why)}"><input type="checkbox" id="s-${s.id}" data-s="${s.id}" ${S.cfg.on.includes(s.id) ? "checked" : ""}><span>${s.name}</span><span class="w"><i style="width:${now.w[i] / top * 100}%"></i>${now.w[i] ? pct(now.w[i], 0) : ""}</span></label>`).join("");
    drawCurve();
  }
  $("methods").addEventListener("click", e => { const t = e.target.closest("[data-m]"); if (t && t.dataset.m !== S.cfg.method) { S.cfg.method = t.dataset.m; run(); } });
  $("siglist").addEventListener("change", e => { const s = e.target.dataset.s; S.cfg.on = SIGNALS.map(q => q.id).filter(q => (q === s ? e.target.checked : S.cfg.on.includes(q))); run(); });
  $("siglist").addEventListener("click", e => { const f = e.target.dataset.f; if (!f) return; const ids = SIGNALS.filter(q => q.family === f).map(q => q.id), all = ids.every(q => S.cfg.on.includes(q)); S.cfg.on = SIGNALS.map(q => q.id).filter(q => (ids.includes(q) ? !all : S.cfg.on.includes(q))); run(); });

  // ---- today view
  const reasons = (j, sign) => SIGNALS.map((s, i) => [s.name, now.parts[j][i] * sign]).filter(a => a[1] > 0).sort((a, b) => b[1] - a[1]).slice(0, 2).map(a => a[0]).join(", ");
  function drawToday() {
    if (!now || view() !== "today") return;
    const each = S.capital / 2 / now.L.length, sum = { 1: 0, "-1": 0 }; let none = 0, b = 0;
    const rows = (list, sign) => `<thead><tr><th class="name">Stock<th>Score<th>Shares<th>Value<th style="text-align:left">${sign > 0 ? "Best on" : "Worst on"}</thead><tbody>` + list.slice().sort((a, b) => sign * (now.score[b] - now.score[a])).map(j => { const q = Math.floor(each / mk.price[j]), v = q * mk.price[j]; sum[sign] += v; b += sign * v * now.betas[j]; if (!q) none++; return `<tr class="pick" data-j="${j}"><td class="name"><button>${esc(mk.stocks[j])}</button><td>${num(now.score[j])}<td>${q}<td>${usd(v)}<td style="text-align:left">${reasons(j, sign)}`; }).join("");
    $("longs").innerHTML = rows(now.L, 1); $("shorts").innerHTML = rows(now.B, -1);
    const spy = S.cfg.hedge ? Math.round(-b / mk.spy) : 0;             // hedge what the whole shares add up to
    $("thead").textContent = `The stack's ${now.L.length} buys and ${now.B.length} shorts`;
    $("tsub").textContent = `Based on closing prices of ${day(mk.dates[mk.dates.length - 1])} and the rules on the Stack page. ${usd(sum[1])} long and ${usd(sum[-1])} short in whole shares` + (spy ? `, plus ${spy > 0 ? "buying" : "shorting"} ${Math.abs(spy)} SPY to offset market moves` : "") + ". Nothing here is sent to a broker.";
    $("small").hidden = none <= now.L.length * 0.2;
    $("small").textContent = `${usd(S.capital)} is too little for this many stocks: ${none} of ${now.L.length * 2} cost more than their ${usd(each)} share, so this list is not the book that was tested. Use fewer stocks per side on the Stack page, or a bigger size.`;
    drawDetail();
  }
  function drawDetail() {
    if (!now) return; let j = mk.stocks.indexOf(S.stock); if (j < 0) j = now.L[0];
    const p = now.parts[j], top = Math.max(...p.map(Math.abs), 1e-9), role = now.L.includes(j) ? "a buy" : now.B.includes(j) ? "a short" : !now.can[j] ? "not traded enough to be allowed" : "not picked";
    $("detail").innerHTML = `<h2>${esc(mk.stocks[j])} scores ${num(now.score[j])}: ${role}</h2><p class="mute small" style="margin:6px 0 12px">${esc(mk.sectors[mk.sector[j]])}, last price $${mk.price[j].toFixed(2)}. Each bar is what one signal adds to the score or takes away.</p><div class="half" style="gap:0 32px">` +
      [0, 1].map(c => `<div>` + SIGNALS.map((s, i) => [s, p[i], now.w[i]]).filter(a => a[2] > 0).sort((a, b) => b[1] - a[1]).filter((_, i, a) => (i < Math.ceil(a.length / 2)) === !c).map(([s, v]) => `<div class="dv"><span>${s.name}</span><span class="axis"><i style="background:var(--${v >= 0 ? "blue" : "red"});width:${Math.abs(v) / top * 50}%;${v >= 0 ? "left:50%" : "right:50%"}"></i></span><span>${num(v, 3)}</span></div>`).join("") + "</div>").join("") + "</div>";
  }
  ["longs", "shorts"].forEach(t => $(t).addEventListener("click", e => { const r = e.target.closest("[data-j]"); if (r) { S.stock = mk.stocks[r.dataset.j]; keep(); drawDetail(); $("detail").scrollIntoView({ block: "nearest" }); } }));

  // ---- signals view
  function drawCard() {
    if (!card || view() !== "signals" || !mk) return;
    const good = card.rows.filter(r => r.ic[1].t > 2).length, bad = card.rows.filter(r => r.ic[1].t < -2).length;
    $("shead").textContent = good ? `${many(good, "signal")} clearly predicted the next four weeks` : "No signal clearly predicted the next four weeks";
    $("ssub").textContent = `Average rank correlation between a signal today and returns afterwards, since 2016. 0.02 is already useful. The t-statistic says how sure we are: above 2 is clear, though one in 40 useless signals gets there by luck.` + (bad ? ` ${many(bad, "signal")} clearly pointed the wrong way.` : "");
    $("score").innerHTML = `<thead><tr><th class="name">Signal<th>1 week<th>t<th>4 weeks<th>t<th>12 weeks<th>t<th style="text-align:left">Idea</thead><tbody>` + card.rows.slice().sort((a, b) => b.ic[1].t - a.ic[1].t).map(r => `<tr><td class="name">${r.name}` + r.ic.map(c => `<td>${num(c.mean, 3)}<td style="${Math.abs(c.t) > 2 ? "font-weight:600;color:var(--" + (c.t > 0 ? "blue" : "red") + ")" : ""}">${num(c.t, 1)}`).join("") + `<td style="text-align:left;min-width:220px" class="mute">${r.why}`).join("");
    const n = SIGNALS.length, svg = $("heat"), W = svg.clientWidth; if (!W) return; const left = Math.min(150, W * 0.36), c = (W - left) / n; svg.setAttribute("height", c * n + 4);
    const col = v => `color-mix(in oklab, var(--${v >= 0 ? "blue" : "red"}) ${Math.round(Math.min(1, Math.abs(v)) * 100)}%, var(--mid))`;
    svg.innerHTML = SIGNALS.map((s, i) => `<text x="${left - 8}" y="${c * i + c / 2 + 4}" text-anchor="end" style="font-size:${Math.min(13, c + 1)}px">${s.name}</text>` + SIGNALS.map((_, k) => `<rect data-i="${i}" data-k="${k}" x="${left + c * k}" y="${c * i}" width="${c - 1}" height="${c - 1}" style="fill:${col(card.C[i][k])}"/>`).join("")).join("");
    svg.onpointermove = e => { const d = e.target.dataset; d.i ? tip(e, `${SIGNALS[d.i].name} and ${SIGNALS[d.k].name}<br><b>${num(card.C[d.i][d.k])}</b>`) : untip(); }; svg.onpointerleave = untip;
    $("mphead").textContent = `${n} signals, but only ${many(card.kept, "independent theme")} above the noise`;
    $("mpsub").textContent = `Each bar is the strength of one shared theme over ${card.T} periods. Random data would reach ${num(card.edge)} by itself (the Marchenko-Pastur limit). "Optimised, noise-cleaned" ignores what is below the line.`;
    const v = $("eig"), VW = v.clientWidth, H = 320, mx = Math.max(...card.eig), b = (VW - 36) / n, y = q => 10 + (H - 40) * (1 - q / mx);
    v.innerHTML = ticks(0, mx, 5).map(q => `<line x1="30" x2="${VW}" y1="${y(q)}" y2="${y(q)}" stroke="var(--line)"/><text x="22" y="${y(q) + 4}" text-anchor="end">${q}</text>`).join("") + card.eig.map((q, i) => `<rect data-q="${i}" x="${34 + b * i}" y="${y(q)}" width="${Math.max(2, b - 3)}" height="${Math.max(1, y(0) - y(q))}" fill="var(--${q >= card.edge ? "ink" : "faint"})"/>`).join("") + `<line x1="30" x2="${VW}" y1="${y(card.edge)}" y2="${y(card.edge)}" stroke="var(--red)" stroke-width="2"/><text x="${VW}" y="${y(card.edge) - 8}" text-anchor="end" style="fill:var(--ink)">Noise limit ${num(card.edge)}</text><text x="34" y="${H - 8}">Strongest</text><text x="${VW}" y="${H - 8}" text-anchor="end">Weakest</text>`;
    v.onpointermove = e => { const i = e.target.dataset.q; i ? tip(e, `Theme ${+i + 1}: <b>${num(card.eig[i])}</b>`) : untip(); }; v.onpointerleave = untip;
  }

  const ro = new ResizeObserver(() => { if (view() === "stack") drawCurve(); else if (view() === "signals") drawCard(); }); ro.observe($("curve")); ro.observe($("heat"));
  const begin = d => { if (d && d.cfg) Object.assign(S, d); form(); load().catch(e => { $("what").textContent = "Could not load the data. " + e.message; }); };
  window.claude?.hot?.snapshot?.(() => S);
  if (window.claude?.hot?.ready) window.claude.hot.ready(begin); else begin(window.claude?.hot?.data);
}
