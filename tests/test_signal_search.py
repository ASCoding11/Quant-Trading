"""The signal search must score correctly, find a planted signal, and never let 2015 onwards touch the choice."""
import numpy as np
import pandas as pd
import pytest

from qtrade.research import signal_search as S

T, N, F = 700, 120, 6


def make(edge=0.0, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2006-01-02", periods=T, freq="5B")
    beta = np.tile(rng.uniform(0.5, 1.5, N), (T, 1)).astype(np.float32)
    X = rng.standard_normal((F, T, N)).astype(np.float32)
    ret = (beta * rng.normal(0, 0.02, (T, 1)) + rng.normal(0, 0.03, (T, N)) + edge * (X[2] + X[4])).astype(np.float32)
    return X, S.Weekly(dates, dates + pd.offsets.BDay(6), ret, np.full((T, N), 5e-4, np.float32), beta)


def slow_net(a, b, op, hold, wk):
    """Plain re-implementation of one candidate."""
    x = {0: a, 1: a + b, 2: a - b, 3: np.clip(a * b, -4, 4), 4: np.where(b > 0, a, np.nan),
         5: np.where(b <= 0, a, np.nan), 6: np.where(a > 0, b, np.nan), 7: np.where(a <= 0, b, np.nan)}[op]
    w = np.zeros_like(x, dtype=float)
    for t in range(len(x)):
        ok = np.isfinite(x[t]) & np.isfinite(wk.beta[t])
        if ok.sum() < (S.MIN_NAMES if op < 4 else S.MIN_NAMES // 2):
            continue
        A = np.c_[np.ones(ok.sum()), wk.beta[t, ok]].astype(float)
        e = x[t, ok] - A @ np.linalg.lstsq(A, x[t, ok].astype(float), rcond=None)[0]
        w[t, ok] = e / np.abs(e).sum()
    pos = np.stack([w[max(0, t - hold + 1):t + 1].sum(axis=0) / hold for t in range(len(w))])
    g = (pos * wk.ret).sum(axis=1)
    c = (np.abs(np.diff(pos, axis=0, prepend=0)) * wk.cost).sum(axis=1)
    sg = 1 if g.sum() >= 0 else -1
    return sg * g - c - S.BORROW * 0.5 * np.abs(pos).sum(axis=1)


@pytest.mark.parametrize("op", range(8))
def test_score_matches_plain_version(op):
    X, wk = make()
    wk = wk.slice(0, 30)
    X = X[:, :30].copy()
    X[0, 3, :5] = np.nan
    X[1, 7, :] = np.nan                                   # a week with no data stays flat
    forms = np.array([[0, 0 if op == 0 else 1, op]], dtype=np.int32)
    net, _ = S.run_score(X, forms, wk)
    for h, hold in enumerate(S.HOLDS):
        np.testing.assert_allclose(net[0, h], slow_net(X[0], X[forms[0, 1]], op, hold, wk), atol=1e-6)


def _names():
    return [f"f{i}" for i in range(F)]


def test_finds_planted_signal_and_it_survives(monkeypatch):
    pytest.importorskip("numba")
    X, wk = make(edge=0.003)
    n = int((wk.exit < pd.Timestamp(S.SPLIT)).sum())
    res = S.search(X, _names(), list(range(F)), wk, n)
    tab, _ = S.check(X, res, _names(), wk, n)
    assert tab["signal"][0] == "f2+f4" and tab["survives"][0]
    assert res["t"][res["kept"][0]] > res["bar"]


def test_nothing_survives_in_noise():
    pytest.importorskip("numba")
    X, wk = make(seed=3)
    wk.cost[:] = 0
    n = int((wk.exit < pd.Timestamp(S.SPLIT)).sum())
    res = S.search(X, _names(), list(range(F)), wk, n)
    assert (np.nan_to_num(res["t"]) > res["bar"]).sum() == 0
    tab, _ = S.check(X, res, _names(), wk, n)
    assert not tab["survives"].any()


def test_choice_ignores_everything_from_2015():
    pytest.importorskip("numba")
    X, wk = make(edge=0.001)
    n = int((wk.exit < pd.Timestamp(S.SPLIT)).sum())
    assert wk.exit[n - 1] < pd.Timestamp(S.SPLIT) <= wk.exit[n]
    a = S.search(X, _names(), list(range(F)), wk, n)
    X2, ret2 = X.copy(), wk.ret.copy()
    X2[:, n:], ret2[n:] = 9.0, -0.5
    b = S.search(X2, _names(), list(range(F)), S.Weekly(wk.dates, wk.exit, ret2, wk.cost, wk.beta), n)
    assert a["kept"] == b["kept"] and a["bar"] == b["bar"]
    np.testing.assert_array_equal(a["sign"], b["sign"])


def test_book_nets_trades_of_opposite_finalists():
    pytest.importorskip("numba")
    X, wk = make()
    n = int((wk.exit < pd.Timestamp(S.SPLIT)).sum())
    res = {"forms": np.array([[0, 0, 0]], dtype=np.int32), "sign": np.ones((1, 3)), "kept": [0], "vol": [1.0]}
    net, _ = S.run_score(X, res["forms"], wk, res["sign"])
    np.testing.assert_allclose(S.finalist_book(X, res, wk, n), net[0, 0], atol=1e-5)


def test_holm():
    assert S.holm(np.array([0.001, 0.02, 0.04, 0.5])).tolist() == [True, False, False, False]


def test_labels():
    names = ["back", "alpha"]
    assert S.label((0, 1, 1), names) == "back+alpha"
    assert S.label((0, 1, 7), names) == "alpha|back low"
