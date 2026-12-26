"""A machine search over hundreds of thousands of candidate signals.

    python -m qtrade.research.signal_search --out reports/signal_search
    python -m qtrade.research.signal_search --synthetic --pool 40      # offline smoke test

The rules below were written down before the first run on real prices.

Candidates
    About 1,500 base features (price, volume and filing data x statistic x window x
    lag, plus the signal library and ideas waves 1-2). A pool of features that are
    not near-copies of each other is picked WITHOUT looking at returns, and every
    pair in the pool is combined seven ways: a+b, a-b, a*b, a where b is high / low,
    b where a is high / low. Each formula is held 1, 4 or 12 weeks.
    Ideas waves 3-5 are left out: they were written after seeing 2015-26 results.

Trading
    Decided at a weekly close, traded at the next open. Dollar- and beta-neutral,
    gross 1. Costs are the measured half-spread tiers + 1 bp, plus 50 bp a year on shorts.

Selection, on 2006-2014 only
    Rank by the t-stat of net returns; require a positive net return in both 2006-10
    and 2011-14; keep at most 50 finalists whose returns correlate below 0.6.
    The luck bar is the 95th percentile of the best |t| among ALL candidates when
    their true mean is zero (block bootstrap across all of them together).

Check, on 2015 onwards, once
    A finalist survives only if its net return is significant there after a Holm
    correction for the number of finalists. The equal-risk book of all finalists is
    judged as one strategy. A placebo search (each stock gets another stock's
    returns) shows what the same procedure finds when there is nothing to find.
    2015-26 has been looked at in earlier studies, so passing is necessary, not proof.
"""
from __future__ import annotations

import argparse
import json
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from ..utils import LOG, cs_rank_gauss, rolling_beta, safe_div, setup_logging

try:
    from numba import njit, prange
except ImportError:                       # correct but slow: enough for the small tests
    prange = range

    def njit(*a, **k):
        return a[0] if a and callable(a[0]) else (lambda f: f)

START, MID, SPLIT = "2006-01-01", "2011-01-01", "2015-01-01"
STEP = 5                                  # trading days between rebalances
WEEKS = 252 / STEP
HOLDS = (1, 4, 12)
OPS = ("a", "a+b", "a-b", "a*b", "a|b high", "a|b low", "b|a high", "b|a low")
BORROW = 0.0050 / WEEKS
MIN_NAMES, MIN_WEEKS = 100, 150
WINDOWS = (5, 10, 21, 42, 63, 126, 252)
STATS = ("mean", "std", "skew", "max", "min", "ir", "z")
LAGS = (0, 21)
CLOSE_ONLY = ("ret", "absret", "mrel", "up", "down", "dvol", "retvol")


# -----------------------------------------------------------------------------
# base features
# -----------------------------------------------------------------------------
def fields(ctx, close_only: bool = False) -> dict[str, pd.DataFrame]:
    r = ctx.log_ret.clip(-0.7, 0.7)
    dv = np.log(ctx.dollar_volume.where(ctx.dollar_volume > 0))
    out = {
        "ret": r,
        "absret": r.abs(),
        "mrel": r - ctx.beta_252.shift(1).mul(ctx.market_ret, axis=0),
        "up": r.clip(lower=0),
        "down": r.clip(upper=0),
        "dvol": dv,
        "retvol": r * (dv - dv.rolling(63, min_periods=40).mean()).clip(-3, 3),
    }
    if not close_only:
        h, l, c = ctx.md.high, ctx.md.low, ctx.md.close
        rng = np.log(safe_div(h, l))
        out |= {
            "resid": ctx.resid,
            "overnight": ctx.overnight.clip(-0.5, 0.5),
            "intraday": ctx.intraday.clip(-0.5, 0.5),
            "range": rng,
            "closeloc": safe_div(2 * c - h - l, h - l),
            "impact": np.log(safe_div(r.abs(), ctx.dollar_volume).where(lambda x: x > 0)),
        }
    return out


def rolling_stat(x: pd.DataFrame, stat: str, w: int) -> pd.DataFrame:
    roll = x.rolling(w, min_periods=max(1, int(0.7 * w)))
    if stat in ("mean", "std", "skew", "max", "min"):
        return getattr(roll, stat)()
    sd = roll.std()
    return safe_div(roll.mean() if stat == "ir" else x - roll.mean(), sd.where(sd > 1e-9))


def param_specs(names) -> list[tuple[str, str, int]]:
    grid = [(s, w) for s in STATS for w in WINDOWS] + [("mean", 1), ("mean", 3), ("mean", 504)]
    return [(f, s, w) for f in names for s, w in grid]


def price_features(ctx, close_only=False, only: set[str] | None = None):
    flds = fields(ctx, close_only)
    for f, s, w in param_specs(flds):
        names = {lag: f"{f}.{s}{w}" + (f".lag{lag}" if lag else "") for lag in LAGS}
        if only is not None and not only & set(names.values()):
            continue
        x = rolling_stat(flds[f], s, w)
        for lag, n in names.items():
            if only is None or n in only:
                yield n, f, (x.shift(lag) if lag else x)


def filing_features(md, facts: pd.DataFrame):
    """Every downloaded line item over market cap, over assets, and its change in a year."""
    from ..data.fundamentals import TAGS, point_in_time

    pit = lambda tag, annual: point_in_time(facts, tag, md.dates, md.tickers, annual).shift(1)  # noqa: E731
    shares = pit("dei:EntityCommonStockSharesOutstanding", False)
    shares = shares.fillna(pit("WeightedAverageNumberOfDilutedSharesOutstanding", False))
    cap = (md.traded_close * shares).where(lambda x: x > 0)
    assets = pit("Assets", False).where(lambda x: x > 0)
    for tag in TAGS:
        per_share = "Shares" in tag or "PerShare" in tag
        for annual in (False, True):
            v = pit(tag, annual)
            if v.notna().sum(axis=1).max() < MIN_NAMES:
                continue
            n = f"filing.{tag.split(':')[-1]}.{'year' if annual else 'latest'}"
            if per_share:
                yield n + ".growth", "filing", safe_div(v - v.shift(252), v.shift(252).abs())
                continue
            yield n + ".to_cap", "filing", v / cap
            yield n + ".to_assets", "filing", v / assets
            yield n + ".change", "filing", (v - v.shift(252)) / assets


def library_features(md, ctx, cache_dir, facts):
    from ..signals import REGISTRY
    from .alt_signals import fundamental_signals
    from .ideas import IDEAS

    for n, spec in REGISTRY.items():
        yield f"lib.{n}", "library", spec.fn(ctx)
    for n, (_, wave, fn) in IDEAS.items():
        if wave > 2 or n.startswith("short_vol"):     # short-volume data only starts in 2018
            continue
        try:
            x = fn(md, ctx, facts)
        except Exception as exc:
            LOG.warning("idea %s failed: %s", n, exc)
            continue
        if x is not None:
            yield f"idea.{n}", "library", x
    if facts is not None:
        for n, x in fundamental_signals(md, ctx, facts).items():
            yield f"alt.{n}", "library", x


# -----------------------------------------------------------------------------
# the weekly data every candidate is scored on
# -----------------------------------------------------------------------------
@dataclass
class Weekly:
    dates: pd.DatetimeIndex      # decision days
    exit: pd.DatetimeIndex       # day the week's return is complete
    ret: np.ndarray              # weeks x stocks, next open to the open 5 days later; missing = 0
    cost: np.ndarray             # one-way cost per dollar traded
    beta: np.ndarray             # NaN where the stock cannot be traded

    def slice(self, a, b) -> "Weekly":
        return Weekly(self.dates[a:b], self.exit[a:b], self.ret[a:b], self.cost[a:b], self.beta[a:b])


def weekly_data(ctx, price: pd.DataFrame, tradable: pd.DataFrame) -> tuple[Weekly, np.ndarray]:
    from .edge import cost_panel

    dates = price.index
    first = dates.searchsorted(pd.Timestamp(START))
    idx = np.arange(first, len(dates) - 1 - STEP, STEP)
    p = price.ffill().to_numpy()
    r = p[idx + 1 + STEP] / p[idx + 1] - 1
    beta = ctx.beta_252.where(tradable).to_numpy()[idx]
    wk = Weekly(dates[idx], dates[idx + 1 + STEP], np.nan_to_num(np.clip(r, -0.9, 1.0)).astype(np.float32),
                cost_panel(ctx).to_numpy()[idx].astype(np.float32), beta.astype(np.float32))
    return wk, idx


def build_store(feats, tradable: pd.DataFrame, idx: np.ndarray, path: Path) -> tuple[np.memmap, list, list]:
    """Rank each feature across tradable stocks on each decision day; keep on disk as float16."""
    names, fams = [], []
    mask = tradable.iloc[idx]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        for n, fam, x in feats:
            x = x.reindex(index=mask.index, columns=mask.columns)
            z = cs_rank_gauss(x.replace([np.inf, -np.inf], np.nan).where(mask))
            z.to_numpy(dtype=np.float16).tofile(fh)
            names.append(n)
            fams.append(fam)
            if len(names) % 100 == 0:
                LOG.info("%d features built", len(names))
    return np.memmap(path, np.float16, "r", shape=(len(names), *mask.shape)), names, fams


def pick_pool(store, fams: list[str], weeks: slice, size: int, max_corr: float = 0.9) -> list[int]:
    """Up to ``size`` features that are not near-copies of each other, taken in
    turn from each family. Looks at the features only, never at returns."""
    n = len(fams)
    sample = np.arange(weeks.start, weeks.stop)[::12]
    X = np.nan_to_num(np.asarray(store[:, sample], dtype=np.float32)).reshape(n, -1)
    enough = np.array([(np.isfinite(store[i, weeks]).sum(axis=1) >= MIN_NAMES).sum() >= MIN_WEEKS for i in range(n)])
    nrm = np.linalg.norm(X, axis=1)
    X /= np.where(nrm > 0, nrm, 1)[:, None]
    queues = {f: [i for i in range(n) if fams[i] == f and enough[i]] for f in dict.fromkeys(fams)}
    rng = np.random.default_rng(0)
    for q in queues.values():
        rng.shuffle(q)
    pool: list[int] = []
    while len(pool) < size and any(queues.values()):
        for q in queues.values():
            while q:
                i = q.pop()
                if not pool or np.abs(X[pool] @ X[i]).max() < max_corr:
                    pool.append(i)
                    break
            if len(pool) >= size:
                break
    return pool


# -----------------------------------------------------------------------------
# scoring
# -----------------------------------------------------------------------------
@njit(cache=False)
def _weights(a, b, op, beta, w):
    """Dollar- and beta-neutral weights with gross 1; a week with too few names stays flat."""
    T, N = a.shape
    for t in range(T):
        n = 0
        sx = sb = sbb = sxb = 0.0
        for i in range(N):
            w[t, i] = np.nan
            x, y, q = a[t, i], b[t, i], beta[t, i]
            if not (np.isfinite(x) and np.isfinite(y) and np.isfinite(q)):
                continue
            if op == 1:
                x = x + y
            elif op == 2:
                x = x - y
            elif op == 3:
                x = min(max(x * y, -4.0), 4.0)
            elif op == 4 or op == 5:
                if (y > 0) != (op == 4):
                    continue
            elif op == 6 or op == 7:
                if (x > 0) != (op == 6):
                    continue
                x = y
            w[t, i] = x
            n += 1
            sx += x
            sb += q
            sbb += q * q
            sxb += x * q
        need = MIN_NAMES if op < 4 else MIN_NAMES // 2
        gross = 0.0
        if n >= need:
            var = sbb - sb * sb / n
            g = (sxb - sx * sb / n) / var if var > 1e-9 else 0.0
            m = (sx - g * sb) / n
            for i in range(N):
                if np.isfinite(w[t, i]):
                    w[t, i] = w[t, i] - m - g * beta[t, i]
                    gross += abs(w[t, i])
        for i in range(N):
            w[t, i] = w[t, i] / gross if gross > 1e-6 and np.isfinite(w[t, i]) else 0.0


@njit(cache=False)
def _pnl(w, hold, ret, cost, gross_out, cost_out, side_out):
    """Average the last ``hold`` weekly books; return before costs, costs, and short exposure."""
    T, N = w.shape
    pos = np.zeros(N, dtype=np.float64)
    for t in range(T):
        g = c = s = 0.0
        for i in range(N):
            d = w[t, i] / hold
            if t >= hold:
                d -= w[t - hold, i] / hold
            pos[i] += d
            g += pos[i] * ret[t, i]
            c += abs(d) * cost[t, i]
            s += abs(pos[i])
        gross_out[t], cost_out[t], side_out[t] = g, c, 0.5 * s


@njit(parallel=True, cache=False)
def score(X, ia, ib, ops, ret, cost, beta, holds, borrow, net, sign):
    """Net weekly returns of every (formula, hold), traded in its better direction."""
    K, H = len(ia), len(holds)
    T, N = ret.shape
    for k in prange(K):
        w = np.empty((T, N), dtype=np.float32)
        g, c, s = np.empty(T), np.empty(T), np.empty(T)
        _weights(X[ia[k]], X[ib[k]], ops[k], beta, w)
        for h in range(H):
            _pnl(w, holds[h], ret, cost, g, c, s)
            sg = sign[k, h]
            if sg == 0:
                sg = 1.0 if g.sum() >= 0 else -1.0
                sign[k, h] = sg
            for t in range(T):
                net[k, h, t] = (sg * g[t] - c[t] - borrow * s[t]) if s[t] > 0 or c[t] > 0 else 0.0


def run_score(X, forms: np.ndarray, wk: Weekly, sign=None, cost_mult: float = 1.0):
    K, H, T = len(forms), len(HOLDS), len(wk.dates)
    net = np.zeros((K, H, T), dtype=np.float32)
    sign = np.zeros((K, H), dtype=np.float32) if sign is None else sign.astype(np.float32)
    score(X, forms[:, 0], forms[:, 1], forms[:, 2], wk.ret, wk.cost * np.float32(cost_mult), wk.beta,
          np.array(HOLDS), BORROW, net, sign)
    return net, sign


def tstats(net: np.ndarray, min_weeks: int = 2) -> np.ndarray:
    n = (net != 0).sum(axis=1)
    m = net.sum(axis=1, dtype=np.float64) / np.maximum(n, 1)
    v = (net.astype(np.float64) ** 2).sum(axis=1) / np.maximum(n, 1) - m ** 2
    t = m / np.sqrt(np.maximum(v, 1e-14)) * np.sqrt(n)
    return np.where(n >= min_weeks, t, np.nan)


def sharpe(x: np.ndarray) -> float:
    x = x[x != 0]
    return float(x.mean() / x.std() * np.sqrt(WEEKS)) if len(x) > 20 and x.std() > 0 else np.nan


def luck_bar(net: np.ndarray, ok: np.ndarray, draws: int = 500, block: int = 8, seed: int = 0) -> np.ndarray:
    """Best |t| across all candidates in each resampled history where every true mean is zero.
    Weeks are drawn in blocks, the same weeks for every candidate, so overlap between them is kept."""
    T = net.shape[1]
    rng = np.random.default_rng(seed)
    C = np.zeros((T, draws), dtype=np.float32)
    for d in range(draws):
        starts = rng.integers(0, T, T // block + 1)
        wk = ((starts[:, None] + np.arange(block)) % T).ravel()[:T]
        C[:, d] = np.bincount(wk, minlength=T)
    best = np.zeros(draws)
    rows = np.flatnonzero(ok)
    for i in range(0, len(rows), 20000):
        x = net[rows[i:i + 20000]].astype(np.float32)
        act = x != 0
        n = act.sum(axis=1)
        x = np.where(act, x - (x.sum(axis=1) / n)[:, None], 0)
        sd = np.sqrt((x ** 2).sum(axis=1) / n)
        best = np.maximum(best, np.abs((x @ C) / (sd * np.sqrt(n))[:, None]).max(axis=0))
    return best


def choose(net: np.ndarray, first: np.ndarray, t: np.ndarray, size: int = 50, max_corr: float = 0.6) -> list[int]:
    """The best distinct candidates on the selection period, by net t-stat."""
    def positive(part):
        n = (part != 0).sum(axis=1)
        return (part.sum(axis=1) > 0) | (n < 50)        # too little data in that half: no verdict

    ok = np.isfinite(t) & (t > 0) & positive(net[:, first]) & positive(net[:, ~first])
    order = np.flatnonzero(ok)[np.argsort(-t[ok])]
    kept, Z = [], np.empty((0, net.shape[1]))
    for i in order:
        x = net[i].astype(np.float64)
        x = (x - x.mean()) / (np.linalg.norm(x - x.mean()) + 1e-12)
        if len(kept) == 0 or (Z @ x).max() < max_corr:
            kept.append(int(i))
            Z = np.vstack([Z, x])
            if len(kept) == size:
                break
    return kept


def holm(p: np.ndarray, level: float = 0.05) -> np.ndarray:
    order = np.argsort(p)
    ok = np.zeros(len(p), dtype=bool)
    for k, i in enumerate(order):
        if p[i] > level / (len(p) - k):
            break
        ok[i] = True
    return ok


# -----------------------------------------------------------------------------
# the search
# -----------------------------------------------------------------------------
def formulas(n_features: int, pool: list[int]) -> np.ndarray:
    """(a, b, op) rows: every feature alone, then every pair of the pool seven ways."""
    one = np.array([(i, i, 0) for i in range(n_features)], dtype=np.int32).reshape(-1, 3)
    iu, ju = np.triu_indices(len(pool), 1)
    p = np.asarray(pool, dtype=np.int32)
    pair = np.concatenate([np.c_[p[iu], p[ju], np.full(len(iu), op)] for op in range(1, len(OPS))])
    return np.concatenate([one, pair]).astype(np.int32)


def label(form, names) -> str:
    a, b, op = form
    return OPS[op].replace("a", "\0").replace("b", names[b]).replace("\0", names[a]) if op else names[a]


def _load(store, ids: np.ndarray, weeks: slice) -> np.ndarray:
    return np.stack([np.asarray(store[i, weeks], dtype=np.float32) for i in ids])


def _remap(forms, ids):
    pos = {int(v): k for k, v in enumerate(ids)}
    out = forms.copy()
    out[:, 0] = [pos[int(v)] for v in forms[:, 0]]
    out[:, 1] = [pos[int(v)] for v in forms[:, 1]]
    return out


def score_formulas(store, forms, wk, weeks: slice, sign=None, cost_mult=1.0, chunk=20000):
    """Score in chunks that only load the features they need."""
    net = np.zeros((len(forms), len(HOLDS), len(wk.dates)), dtype=np.float32)
    sg = np.zeros((len(forms), len(HOLDS)), dtype=np.float32) if sign is None else sign.astype(np.float32)
    held, X = None, None
    t0, i = time.time(), 0
    while i < len(forms):
        size = 200 if forms[i, 2] == 0 else chunk
        part = forms[i:i + size]
        if forms[i, 2] == 0:
            part = part[part[:, 2] == 0]
        ids = np.unique(part[:, :2])
        if held is None or not np.isin(ids, held).all():
            held = np.unique(forms[i:, :2]) if part[0, 2] else ids
            X = _load(store, held, weeks)
        n = len(part)
        net[i:i + n], sg[i:i + n] = run_score(X, _remap(part, held), wk, sg[i:i + n], cost_mult)
        i += n
        LOG.info("%d of %d formulas scored (%.0f s)", i, len(forms), time.time() - t0)
    return net, sg


def search(store, names, pool, wk: Weekly, n_sel: int, ret=None) -> dict:
    """Everything here sees the selection weeks only."""
    sel = wk.slice(0, n_sel)
    if ret is not None:
        sel.ret = ret[:n_sel]
    forms = formulas(len(names), pool)
    net, sign = score_formulas(store, forms, sel, slice(0, n_sel))
    flat = net.reshape(-1, net.shape[-1])
    t = np.concatenate([tstats(flat[i:i + 50000], MIN_WEEKS) for i in range(0, len(flat), 50000)])
    first = np.asarray(sel.dates < pd.Timestamp(MID))
    best = luck_bar(flat, np.isfinite(t))
    kept = choose(flat, first, t)
    return {"forms": forms, "sign": sign, "t": t, "bar": float(np.quantile(best, 0.95)),
            "luck_median": float(np.median(best)), "kept": kept,
            "sharpe": [sharpe(flat[k]) for k in kept], "vol": [float(flat[k].std()) for k in kept]}


def check(store, res: dict, names, wk: Weekly, n_sel: int, ret=None, cost_mult=1.0) -> tuple[pd.DataFrame, np.ndarray]:
    """Finalists on the weeks after the selection period, direction frozen."""
    H = len(HOLDS)
    kept = np.array(res["kept"], dtype=int)
    if len(kept) == 0:
        return pd.DataFrame(), np.zeros((0, len(wk.dates)))
    full = wk.slice(0, len(wk.dates))
    if ret is not None:
        full.ret = ret
    forms = res["forms"][kept // H]
    net, _ = score_formulas(store, forms, full, slice(0, len(wk.dates)), res["sign"][kept // H], cost_mult)
    mine = net[np.arange(len(kept)), kept % H]
    out = mine[:, n_sel:]
    t = tstats(out)
    p = np.where(np.isfinite(t), norm.sf(np.nan_to_num(t)), 1.0)
    tab = pd.DataFrame({
        "signal": [label(f, names) for f in forms], "hold_weeks": [HOLDS[k % H] for k in kept],
        "direction": [int(res["sign"][k // H, k % H]) for k in kept],
        "t_2006_14": res["t"][kept], "net_sharpe_2006_14": res["sharpe"],
        "net_sharpe_2015_on": [sharpe(x) for x in out], "t_2015_on": t, "p_2015_on": p, "survives": holm(p),
    })
    return tab, mine


def finalist_book(store, res, wk: Weekly, n_sel: int, cost_mult=1.0) -> np.ndarray:
    """All finalists in one account at equal risk (volatility from 2006-14), trades netted."""
    H, T = len(HOLDS), len(wk.dates)
    total = np.zeros(wk.ret.shape)
    for k, vol in zip(res["kept"], res["vol"]):
        a, b, op = res["forms"][k // H]
        X = _load(store, np.array([a, b]), slice(0, T))
        w = np.empty(wk.ret.shape, dtype=np.float32)
        _weights(X[0], X[1], op, wk.beta, w)
        w = w.astype(np.float64)
        h = HOLDS[k % H]
        cs = np.vstack([np.zeros((h, w.shape[1])), np.cumsum(w, axis=0)])
        total += res["sign"][k // H, k % H] * (cs[h:] - cs[:-h]) / h / vol
    total /= np.abs(total).sum(axis=1)[:n_sel].mean() + 1e-12
    trade = np.abs(np.diff(total, axis=0, prepend=0))
    return ((total * wk.ret).sum(axis=1) - (trade * wk.cost).sum(axis=1) * cost_mult
            - BORROW * 0.5 * np.abs(total).sum(axis=1))


def placebo_returns(wk: Weekly, seed: int = 0) -> np.ndarray:
    """Give every stock another stock's market-adjusted returns, the same swap in every week."""
    r = wk.ret.astype(np.float64)
    live = np.isfinite(wk.beta)
    m = np.where(live, r, 0).sum(axis=1) / np.maximum(live.sum(axis=1), 1)
    r = r - np.nan_to_num(wk.beta, nan=1.0) * m[:, None]
    return r[:, np.random.default_rng(seed).permutation(r.shape[1])].astype(np.float32)


def persistence(store, res, wk, n_sel, sample=20000, seed=1) -> pd.DataFrame:
    """For a random sample of ALL candidates: does a good 2006-14 predict a good 2015 on?"""
    rng = np.random.default_rng(seed)
    pairs = np.flatnonzero(res["forms"][:, 2] > 0)
    pick = np.sort(rng.choice(pairs, min(sample, len(pairs)), replace=False))
    net, _ = score_formulas(store, res["forms"][pick], wk, slice(0, len(wk.dates)), res["sign"][pick])
    flat = net.reshape(-1, net.shape[-1])
    a, b = tstats(flat[:, :n_sel], MIN_WEEKS), tstats(flat[:, n_sel:], MIN_WEEKS)
    ok = np.isfinite(a) & np.isfinite(b)
    df = pd.DataFrame({"before": a[ok], "after": b[ok]})
    df["group"] = pd.qcut(df["before"].rank(method="first"), [0, .5, .9, .99, 1],
                          labels=["bottom half", "50-90%", "90-99%", "top 1%"])
    k = np.sqrt(WEEKS)
    out = df.groupby("group", observed=True).agg(candidates=("before", "size"), t_2006_14=("before", "mean"),
                                                 t_2015_on=("after", "mean"),
                                                 share_positive=("after", lambda x: (x > 0).mean()))
    out["net_sharpe_2006_14"] = out["t_2006_14"] / np.sqrt(n_sel) * k
    out["net_sharpe_2015_on"] = out["t_2015_on"] / np.sqrt(len(wk.dates) - n_sel) * k
    return out


def delisted_check(tab: pd.DataFrame, res, names, cfg, scratch: Path) -> pd.DataFrame | None:
    """Finalists built from close and volume only, on the top 1,000 stocks of each
    month since 2016 including those that later disappeared."""
    from ..data.market import MarketData
    from ..data.public import load_all_stocks_daily
    from ..features.context import FeatureContext
    from .survivorship import point_in_time_universe

    H = len(HOLDS)
    use = [j for j, k in enumerate(res["kept"])
           if all(names[i].split(".")[0] in CLOSE_ONLY for i in res["forms"][k // H][:2])]
    if not use:
        return None
    data = load_all_stocks_daily(cfg.data.cache_dir)
    close, vol = data["close"], data["volume"]
    if close.empty:
        return None
    pit = point_in_time_universe(close, vol)
    cols = pit.columns[pit.any()]
    close, vol, pit = close[cols], vol[cols], pit[cols]
    ctx = FeatureContext(MarketData(open=close, high=close, low=close, close=close, volume=vol), cfg)
    wk, idx = weekly_data(ctx, close, pit)
    need = {names[i] for j in use for i in res["forms"][res["kept"][j] // H][:2]}
    store, nm, _ = build_store(price_features(ctx, True, need), pit, idx, scratch / "pit.f16")
    pos = {n: i for i, n in enumerate(nm)}
    rows = []
    for j in use:
        k = res["kept"][j]
        a, b, op = res["forms"][k // H]
        net, _ = score_formulas(store, np.array([[pos[names[a]], pos[names[b]], op]], dtype=np.int32), wk,
                                slice(0, len(wk.dates)), res["sign"][[k // H]])
        rows.append({"signal": tab["signal"][j], "hold_weeks": tab["hold_weeks"][j],
                     "net_sharpe_with_delisted": sharpe(net[0, k % H])})
    return pd.DataFrame(rows)


def run(md, cfg, out: Path, pool_size: int = 400, scratch: Path = Path("scratch"), delisted: bool = True) -> dict:
    from ..data.fundamentals import load_fundamentals
    from ..features.context import FeatureContext

    out.mkdir(parents=True, exist_ok=True)
    ctx = FeatureContext(md, cfg)
    fpath = Path(cfg.data.cache_dir) / "fundamentals" / "fundamentals.parquet"
    facts = load_fundamentals(fpath.parent) if fpath.exists() else None
    wk, idx = weekly_data(ctx, md.open, ctx.tradable)

    def feats():
        yield from price_features(ctx)
        yield from library_features(md, ctx, cfg.data.cache_dir, facts)
        if facts is not None:
            yield from filing_features(md, facts)

    store, names, fams = build_store(feats(), ctx.tradable, idx, scratch / "features.f16")
    n_sel = int((wk.exit < pd.Timestamp(SPLIT)).sum())
    pool = pick_pool(store, fams, slice(0, n_sel), pool_size)
    LOG.info("%d features, pool of %d, %d weeks to select on, %d to check", len(names), len(pool), n_sel,
             len(wk.dates) - n_sel)

    res = search(store, names, pool, wk, n_sel)
    # the finalists are written down before anything looks at 2015 onwards
    H = len(HOLDS)
    frozen = pd.DataFrame([{"signal": label(res["forms"][k // H], names), "hold_weeks": HOLDS[k % H],
                            "direction": int(res["sign"][k // H, k % H]), "t_2006_14": res["t"][k]}
                           for k in res["kept"]])
    frozen.to_csv(out / "finalists_frozen.csv", index=False)

    tab, mine = check(store, res, names, wk, n_sel)
    if len(tab):
        tab["net_sharpe_2015_on_3x_cost"] = check(store, res, names, wk, n_sel, cost_mult=3.0)[0]["net_sharpe_2015_on"]
    books = {m: finalist_book(store, res, wk, n_sel, m) for m in (0.0, 1.0, 3.0)}
    keep = persistence(store, res, wk, n_sel)
    ok = np.isfinite(res["t"])
    summary = {
        "features": len(names), "pool": len(pool), "stocks": len(md.tickers),
        "formulas": len(res["forms"]), "variants_scored": int(ok.sum()),
        "select": [str(wk.dates[0].date()), str(wk.exit[n_sel - 1].date())],
        "check": [str(wk.dates[n_sel].date()), str(wk.exit[-1].date())],
        "net_positive_2006_14": float((res["t"][ok] > 0).mean()),
        "best_t": float(np.nanmax(res["t"])), "luck_bar_t": res["bar"], "luck_median_best_t": res["luck_median"],
        "above_luck_bar": int((res["t"][ok] > res["bar"]).sum()),
        "finalists": len(tab), **_verdict(tab),
        "book": {f"{m:g}x cost": {"sharpe_2006_14": sharpe(b[:n_sel]), "sharpe_2015_on": sharpe(b[n_sel:]),
                                  "t_2015_on": float(tstats(b[None, n_sel:])[0]),
                                  "return_2015_on": float(b[n_sel:].mean() * WEEKS),
                                  "vol_2015_on": float(b[n_sel:].std() * np.sqrt(WEEKS))} for m, b in books.items()},
    }
    pr = placebo_returns(wk)
    pres = search(store, names, pool, wk, n_sel, pr)
    ptab, _ = check(store, pres, names, wk, n_sel, pr)
    summary["placebo"] = {"best_t": float(np.nanmax(pres["t"])), "luck_bar_t": pres["bar"],
                          "above_luck_bar": int((np.nan_to_num(pres["t"]) > pres["bar"]).sum()),
                          "finalists": len(ptab), **_verdict(ptab)}
    keep.to_csv(out / "persistence.csv")
    pd.DataFrame({f"net_{m:g}x_cost": b for m, b in books.items()}, index=wk.exit).to_csv(out / "book_weekly.csv")
    counts, edges = np.histogram(res["t"][ok], bins=80)
    pc, _ = np.histogram(pres["t"][np.isfinite(pres["t"])], bins=edges)
    pd.DataFrame({"t_from": edges[:-1], "t_to": edges[1:], "real": counts, "placebo": pc}).to_csv(
        out / "t_histogram.csv", index=False)
    _save(out, summary, tab, keep)
    if delisted and len(tab):
        try:
            d = delisted_check(tab, res, names, cfg, scratch)
            if d is not None:
                tab = tab.merge(d, on=["signal", "hold_weeks"], how="left")
                x = d["net_sharpe_with_delisted"]
                summary["with_delisted"] = {"checked": len(d), "net_positive": int((x > 0).sum()),
                                            "median_net_sharpe": float(x.median())}
        except Exception as exc:
            LOG.exception("delisted check failed")
            summary["with_delisted"] = {"error": f"{type(exc).__name__}: {exc}"}
        _save(out, summary, tab, keep)
    return summary


def _save(out: Path, summary: dict, tab: pd.DataFrame, keep: pd.DataFrame) -> None:
    tab.to_csv(out / "finalists.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    (out / "README.md").write_text(report(summary, tab, keep))


def _verdict(tab: pd.DataFrame) -> dict:
    if not len(tab):
        return {"survivors": 0}
    a, b = tab["net_sharpe_2006_14"], tab["net_sharpe_2015_on"]
    return {"survivors": int(tab["survives"].sum()), "net_positive_2015_on": int((b > 0).sum()),
            "median_net_sharpe_2006_14": float(a.median()), "median_net_sharpe_2015_on": float(b.median()),
            "best_net_sharpe_2015_on": float(b.max())}


def report(s: dict, tab: pd.DataFrame, keep: pd.DataFrame) -> str:
    p, b = s["placebo"], s["book"]["1x cost"]
    n, pn = s["finalists"], p["finalists"]
    cols = [c for c in ("signal", "hold_weeks", "net_sharpe_2006_14", "net_sharpe_2015_on", "t_2015_on", "survives",
                        "net_sharpe_with_delisted") if c in tab]
    return "\n".join([
        "# Machine search over candidate signals", "",
        f"{s['formulas']:,} formulas ({s['variants_scored']:,} counting holding periods) on {s['stocks']} stocks. "
        f"Chosen on {s['select'][0]} to {s['select'][1]}, checked once on {s['check'][0]} to {s['check'][1]}. "
        "All figures are after costs. The rules are at the top of `qtrade/research/signal_search.py`.", "",
        "| | Real data | Placebo |", "|---|---|---|",
        f"| Best t-stat, 2006-14 | {s['best_t']:.2f} | {p['best_t']:.2f} |",
        f"| t-stat that luck alone would reach (95%) | {s['luck_bar_t']:.2f} | {p['luck_bar_t']:.2f} |",
        f"| Variants above that bar | {s['above_luck_bar']:,} | {p['above_luck_bar']:,} |",
        f"| Finalists that made money after 2015 | {s.get('net_positive_2015_on', 0)} of {n} | "
        f"{p.get('net_positive_2015_on', 0)} of {pn} |",
        f"| Finalists that survive (Holm, 5%) | {s['survivors']} of {n} | {p['survivors']} of {pn} |",
        f"| Median finalist net Sharpe | {s.get('median_net_sharpe_2006_14', np.nan):.2f} -> "
        f"{s.get('median_net_sharpe_2015_on', np.nan):.2f} | {p.get('median_net_sharpe_2006_14', np.nan):.2f} -> "
        f"{p.get('median_net_sharpe_2015_on', np.nan):.2f} |", "",
        f"All finalists in one book: net Sharpe {b['sharpe_2006_14']:.2f} in 2006-14, {b['sharpe_2015_on']:.2f} "
        f"since (t {b['t_2015_on']:.2f}).", "",
        "## Do good candidates stay good?", "", keep.round(2).to_markdown(), "",
        "## Finalists", "", tab[cols].round(2).to_markdown(index=False) if len(tab) else "None.", "",
        "The stock list is today's large companies, so failed companies are missing except in the "
        "`net_sharpe_with_delisted` column (close and volume signals only, since 2016).", ""])


def main(argv=None):
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/signal_search")
    ap.add_argument("--scratch", default="scratch")
    ap.add_argument("--pool", type=int, default=400)
    ap.add_argument("--synthetic", action="store_true")
    args = ap.parse_args(argv)
    setup_logging()
    from ..config import Config

    cfg = Config()
    if args.synthetic:
        from ..data import make_market

        md, _ = make_market(n_stocks=200, n_days=4700, seed=1, start="2003-01-02")
        cfg.universe.min_dollar_volume = 0
        cfg.data.cache_dir = "none"
    else:
        from ..cli import _market

        md = _market(cfg)
    s = run(md, cfg, Path(args.out), args.pool, Path(args.scratch), delisted=not args.synthetic)
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
