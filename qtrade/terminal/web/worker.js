/* Runs the engine off the main thread. Messages in: {load}, {run: cfg, id}, {card: cfg, id}. */
importScripts("engine.js");
let mk = null, latest = 0, card = {};
const say = (type, data) => postMessage({ type, ...data });

function one(cfg) {
  const b = Engine.backtest(mk, cfg), mid = mk.dates.findIndex(d => d >= "20210101");
  return { b, start: b.start, net: b.net.slice(b.start), all: Engine.stats(b.net, b.start, mk.n), gross: Engine.stats(b.gross, b.start, mk.n),
    early: Engine.stats(b.net, b.start, mid), late: Engine.stats(b.net, mid, mk.n), turnover: b.turnover, cost: b.cost, borrow: b.borrow };
}
const strip = ({ b, ...r }) => r;

function today(b) {
  const last = b.W[b.W.length - 1], sg = Engine.signals(mk, b.cfg.neutral, b.cfg.liquid), g = sg.G - 1, o = g * sg.N;
  const parts = Array.from(last.score, (_, j) => Array.from(last.w, (w, i) => w * sg.z[i][o + j]));
  return { score: last.score, w: last.w, parts, can: sg.can.slice(o), L: [...last.pick.L], B: [...last.pick.B], betas: mk.stocks.map((_, j) => { const v = mk.beta[o + j]; return Number.isFinite(v) ? v : 1; }) };
}
onmessage = async e => {
  const m = e.data;
  if (m.load) {
    mk = Engine.decode(m.load);
    Engine.signals(mk, true, Engine.DEFAULTS.liquid, p => say("progress", { p }));
    say("ready", { dates: mk.dates, asof: mk.asof, source: mk.source, stocks: mk.stocks, sectors: mk.sectors, sector: mk.sector, price: mk.price, adv: mk.adv, spy: m.load.t.SPY.p });
  } else if (m.run) {
    latest = m.id;
    const first = one(m.run);
    say("main", { id: m.id, method: m.run.method, r: strip(first), today: today(first.b) });
    for (const q of Engine.METHODS) {
      await new Promise(r => setTimeout(r));          // let a newer request in
      if (latest !== m.id) return;
      say("method", { id: m.id, method: q.id, r: q.id === m.run.method ? strip(first) : strip(one({ ...m.run, method: q.id })) });
    }
    say("done", { id: m.id });
  } else if (m.card) {
    const c = m.card, key = [c.neutral, c.liquid, c.step, c.delay].join();
    say("card", { id: m.id, key, card: card[key] || (card[key] = Engine.scorecard(mk, c)) });
  }
};
