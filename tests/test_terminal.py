"""Signal stacking terminal: the data file and the JavaScript engine (run with Node)."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats as st

from qtrade.terminal.data import GRID, decode, encode, pack, rank_matrix

ENGINE = Path(__file__).parents[1] / "qtrade/terminal/web/engine.js"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
SECTORS = ["Energy", "Utilities"]
ETFS = ["SPY", "XLE", "XLU"]


def node(code: str, data=None):
    src = (f"const E=require({json.dumps(str(ENGINE))});const D=JSON.parse(require('fs').readFileSync(0));"
           f"const J=a=>Array.from(a,v=>v===v?v:null);const R=(()=>{{{code}}})();console.log(JSON.stringify(R));")
    r = subprocess.run(["node", "-e", src], input=json.dumps(data), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def close_panel(n=1500, k=160, seed=0):
    g = np.random.default_rng(seed)
    mkt = g.normal(0.0003, 0.01, n)
    c = {t: 100 * np.exp(np.cumsum(mkt + g.normal(0, 0.003, n))) for t in ETFS}
    c.update({f"S{j}": 50 * np.exp(np.cumsum(mkt * g.uniform(0.5, 1.5) + g.normal(0, 0.015, n))) for j in range(k)})
    return pd.DataFrame(c, index=pd.bdate_range("2015-01-01", periods=n))


def market(close, seed=1):
    """A complete data file; every fundamental is random, every stock is always liquid."""
    g = np.random.default_rng(seed)
    stocks = [c for c in close if c not in ETFS]
    m = pack(close, {s: SECTORS[i % 2] for i, s in enumerate(stocks)} | {e: "ETF" for e in ETFS})
    n = len(close)
    days = list(range((n - 1) % GRID, n, GRID))
    names = ["earnings_yield", "book_to_market", "gross_prof", "asset_growth", "accruals", "net_buyback", "rd_intensity",
             "sue", "ear", "liq"]
    f = pd.DataFrame(g.normal(size=(len(days), len(stocks))))
    m["f"] = {"stocks": stocks, "days": days, "sig": {k: {"e": 1, "d": rank_matrix(f.sample(frac=1, axis=1, random_state=i))}
                                                      for i, k in enumerate(names)}}
    return m


@pytest.fixture(scope="module")
def mk():
    return market(close_panel())


def test_encode_round_trip_has_no_drift():
    c = pd.Series(np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.03, 4000))) * 20)
    c.iloc[:7] = np.nan
    c.iloc[500] = np.nan
    r = encode(c)
    want = np.log(c.ffill().dropna().to_numpy())
    assert r["s"] == 7
    assert np.abs(decode(r) - (want - want[0])).max() <= 0.51e-4


def test_pack_drops_stale_tickers():
    c = pd.DataFrame({"A": 10.0 + np.arange(400) % 7, "DEAD": 5.0}, index=pd.bdate_range("2020-01-01", periods=400))
    c.iloc[-20:, 1] = np.nan
    assert list(pack(c, {})["t"]) == ["A"]


def test_rank_matrix_marks_missing_and_thin_rows():
    x = pd.DataFrame([np.arange(100.0), [1.0] * 10 + [np.nan] * 90])
    import base64
    r = np.frombuffer(base64.b64decode(rank_matrix(x)), "int8").reshape(2, 100)
    assert r[0, 0] == -99 and r[0, -1] == 99 and (np.diff(r[0].astype(int)) > 0).all()
    assert (r[1] == -128).all()


@needs_node
def test_slow_snapshots_are_carried_forward_never_back():
    c = close_panel(400, 40)
    m = market(c)
    G = len(m["f"]["days"])
    kept = [g for g in range(G) if (G - 1 - g) % 4 == 0]
    rows = pd.DataFrame([np.roll(np.arange(40.0), g) for g in kept])
    m["f"]["sig"]["liq"] = {"e": 4, "d": rank_matrix(rows)}
    got = np.array(node("const m=E.decode(D);return [...m.liq]", m)).reshape(G, 40)
    for g in range(G):
        past = [i for i, k in enumerate(kept) if k <= g]
        if not past:
            assert (got[g] == -128).all()
        else:
            assert got[g].argmin() == rows.iloc[past[-1]].argmin()


@needs_node
def test_price_signals_match_pandas(mk):
    c = close_panel()
    t = 1200
    got = node("const m=E.decode(D);return E.priceSignals(m.lp.S3,m.lp.SPY,m.lp.XLU,1200)", mk)
    p, r, s = np.log(c["S3"]).to_numpy(), np.log(c["S3"]).diff().to_numpy(), np.log(c["SPY"]).diff().to_numpy()
    w = slice(t - 251, t + 1)
    assert got["mom12"] == pytest.approx(p[t - 21] - p[t - 252], abs=2e-4)
    assert got["rev5"] == pytest.approx(p[t - 5] - p[t], abs=2e-4)
    assert got["high52"] == pytest.approx(p[t] - p[w].max(), abs=2e-4)
    assert got["lowvol"] == pytest.approx(-r[t - 125:t + 1].std(ddof=1), rel=0.01)
    assert got["lowbeta"] == pytest.approx(-np.cov(r[w], s[w])[0, 1] / s[w].var(ddof=1), rel=0.01)
    assert got["season"] == pytest.approx(np.mean([p[t - 252 * k + 20] - p[t - 252 * k] for k in range(1, 5)]), abs=2e-4)


@needs_node
def test_residual_score_matches_a_direct_fit(mk):
    c = np.log(close_panel())
    ry, rx = c["S3"].diff().to_numpy()[1141:1201], c["XLU"].diff().to_numpy()[1141:1201]
    beta, a = np.polyfit(rx, ry, 1)
    X = np.cumsum(ry - a - beta * rx)
    b, k = np.polyfit(X[:-1], X[1:], 1)
    res = X[1:] - b * X[:-1] - k
    sd = np.sqrt((res ** 2).sum() / (len(res) - 2) / (1 - b * b))
    got = node("const m=E.decode(D);return E.sscore(m.lp.S3,m.lp.XLU,1200,60)", mk)
    assert got == pytest.approx((X[-1] - k / (1 - b)) / sd, abs=0.02)


@needs_node
def test_scores_are_sector_neutral_unit_scale_and_liquid_only(mk):
    got = node("const m=E.decode(D),s=E.signals(m,true,50),g=s.G-1,N=s.N;"
               "return {z:s.z.map(z=>[...z.slice(g*N)]),can:[...s.can.slice(g*N)],sec:m.sector}", mk)
    z, can, sec = np.array(got["z"]), np.array(got["can"], bool), np.array(got["sec"])
    assert 0.45 < can.mean() < 0.55
    assert (z[:, ~can] == 0).all()
    for s in (0, 1):
        assert np.abs(z[:, can & (sec == s)].mean(axis=1)).max() < 1e-5
    assert z[3][can].std() == pytest.approx(1, abs=0.01)


@needs_node
@pytest.mark.parametrize("method", ["equal", "ic", "kalman", "raw", "mp", "best"])
@pytest.mark.parametrize("step", [1, 4])
def test_no_look_ahead(method, step):
    """Scramble every price and fundamental after a cut: weights, picks and returns up to it must not move."""
    n, cut = 1500, 1350
    c = close_panel(n)
    c2 = c.copy()
    c2.iloc[cut + 1:] *= np.exp(np.cumsum(np.random.default_rng(9).normal(0, 0.05, (n - cut - 1, c.shape[1])), axis=0))
    a, b = market(c), market(c2)
    # the packed file is rescaled to the last price, so compare what the engine derives, not the levels
    code = ("const f=d=>{const m=E.decode(d),b=E.backtest(m,D.c);return {n:J(b.net.slice(0,D.cut+1)).map(v=>+v.toFixed(9)),"
            "w:b.W.filter(w=>w.t<=D.cut).map(w=>[w.t,[...w.w].map(v=>+v.toFixed(5)),[...w.pick.L].sort(),[...w.pick.B].sort()])}};return [f(D.a),f(D.b)]")
    x, y = node(code, {"a": a, "b": b, "cut": cut, "c": {"method": method, "step": step, "names": 20}})
    assert len(x["w"]) > 5
    assert np.abs(np.array(x["n"]) - np.array(y["n"])).max() < 1e-7
    for p, q in zip(x["w"], y["w"]):
        assert p[0] == q[0] and p[2:] == q[2:]
        assert np.abs(np.array(p[1]) - np.array(q[1])).max() < 1e-3


@needs_node
def test_book_matches_a_plain_python_replay(mk):
    """Rebuild daily returns from the picks alone: fills a day late, drifting shares, SPY hedge, costs, borrow."""
    c = close_panel()
    got = node("const m=E.decode(D),b=E.backtest(m,{names:20,cost:7,borrow:2,step:4});return {net:[...b.net],start:b.start,"
               "W:b.W.map(w=>({t:w.t,L:[...w.pick.L],B:[...w.pick.B]})),beta:J(m.beta),grid:m.grid,N:m.stocks.length}", mk)
    names = mk["f"]["stocks"]
    r, spy = c[names].pct_change().to_numpy(), c["SPY"].pct_change().to_numpy()
    beta = np.array(got["beta"], float).reshape(len(got["grid"]), -1)
    n, net, pos, h = len(c), np.zeros(len(c)), np.zeros(len(names)), 0.0
    W = [w for w in got["W"] if w["t"] + 1 < n]
    for i, w in enumerate(W):
        new = np.zeros(len(names))
        new[w["L"]], new[w["B"]] = 0.5 / len(w["L"]), -0.5 / len(w["B"])
        nh = -(new * beta[got["grid"].index(w["t"])]).sum()
        net[w["t"] + 1] -= (np.abs(new - pos).sum() + abs(nh - h)) * 7e-4
        pos, h = new, nh
        end = W[i + 1]["t"] + 1 if i + 1 < len(W) else n - 1
        for d in range(w["t"] + 2, end + 1):
            net[d] += (pos * r[d]).sum() + h * spy[d] - (-pos[pos < 0].sum() + max(-h, 0)) * 0.02 / 252
            pos, h = pos * (1 + r[d]), h * (1 + spy[d])
    assert np.abs(np.array(got["net"]) - net).max() < 2e-5
    assert net.std() > 1e-4


@needs_node
def test_a_planted_signal_is_found_and_upweighted():
    """If one fundamental really predicts returns, learning methods must load on it and the stack must profit."""
    c = close_panel(seed=3)
    m = market(c)
    stocks, days = m["f"]["stocks"], m["f"]["days"]
    fwd = np.log(c[stocks]).shift(-21) - np.log(c[stocks]).shift(-1)
    noisy = fwd.iloc[days].fillna(0) + np.random.default_rng(5).normal(0, 0.3, (len(days), len(stocks)))
    m["f"]["sig"]["gross_prof"] = {"e": 1, "d": rank_matrix(noisy)}
    k = "E.SIGNALS.findIndex(s=>s.id==='gross_prof')"
    for method in ("ic", "mp", "kalman"):
        got = node(f"const m=E.decode(D),b=E.backtest(m,{{method:'{method}',names:20}});"
                   f"return [b.W.map(w=>w.w[{k}]),E.stats(b.net,b.start,m.n).sharpe]", m)
        assert np.mean(got[0]) > 0.15, method
        assert got[1] > 1, method


@needs_node
def test_noise_cleaning_keeps_structure_and_flattens_noise():
    g = np.random.default_rng(0)
    T, N = 200, 40
    noise = g.normal(size=(T, N))
    x = noise + 1.0 * g.normal(size=(T, 1))
    got = node("return [E.cleanCorrelation(D.a,200),E.cleanCorrelation(D.b,200)]",
               {"a": np.corrcoef(noise.T).tolist(), "b": np.corrcoef(x.T).tolist()})
    assert got[0]["kept"] <= 1 and got[1]["kept"] == 1
    assert got[0]["edge"] == pytest.approx((1 + np.sqrt(N / T)) ** 2)
    assert np.allclose(got[1]["values"], np.sort(np.linalg.eigvalsh(np.corrcoef(x.T)))[::-1], atol=1e-8)
    C = np.array([list(r.values()) if isinstance(r, dict) else r for r in got[1]["C"]])
    assert np.allclose(np.diag(C), 1)
    true = np.full((N, N), 0.5) + 0.5 * np.eye(N)
    assert np.linalg.norm(C - true) < 0.7 * np.linalg.norm(np.corrcoef(x.T) - true)


@needs_node
def test_deflated_sharpe_matches_the_repo():
    from qtrade.backtest.metrics import deflated_sharpe

    r = np.random.default_rng(2).standard_t(5, 1500) * 0.005 + 0.0003
    trials = [0.1, 0.5, 0.9, -0.2, 0.4]
    got = node("return E.deflated(E.stats(D.r,0,D.r.length),D.t).p", {"r": r.tolist(), "t": trials})
    assert got == pytest.approx(deflated_sharpe(pd.Series(r), trials), abs=2e-4)
    assert node("return [E.ncdf(-1.3),E.nppf(0.975)]", {}) == pytest.approx([st.norm.cdf(-1.3), st.norm.ppf(0.975)], abs=1e-5)


@needs_node
def test_orders_are_whole_shares_within_capital(mk):
    got = node("const m=E.decode(D);return E.orders(m,E.backtest(m,{names:10}),10000)", mk)
    assert len(got) == 20 and sum(o["value"] for o in got) <= 10000
    assert all(o["q"] == int(o["q"]) for o in got) and {o["side"] for o in got} == {1, -1}
