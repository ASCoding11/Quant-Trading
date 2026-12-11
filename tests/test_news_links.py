"""News connections: links use only earlier articles, peer averages are right, the study runs."""
import numpy as np
import pandas as pd

from qtrade.features.context import FeatureContext
from qtrade.research import news_links as nl


def _news(md, n=6000, seed=0):
    rng = np.random.default_rng(seed)
    t = list(md.tickers)
    days = rng.choice(md.dates[300:-5], n)
    ts = pd.to_datetime(days).tz_localize("America/New_York") + pd.to_timedelta(rng.integers(8, 20, n), unit="h")
    syms = []
    for _ in range(n):
        i = int(rng.integers(0, len(t) - 1))
        k = rng.random()
        syms.append(t[i] if k < 0.4 else f"{t[i]},{t[i + 1]}" if k < 0.9 else ",".join(rng.choice(t, 12, replace=False)))
    return pd.DataFrame({"created_at": ts.tz_convert("UTC"), "symbols": syms,
                         "headline": rng.choice(["Company beats estimates", "Firm misses, cuts outlook", "Deal announced"], n)})


def test_links_only_use_earlier_articles():
    pairs = np.array([[5, 0, 1], [5, 1, 0], [10, 0, 2], [10, 2, 0], [300, 1, 2], [300, 2, 1]])
    W = nl.link_matrix(pairs, start=10, n=3)
    assert W[0, 1] == 1 and W[0, 2] == 0                      # the article entering on session 10 is not yet known
    assert nl.link_matrix(pairs, start=11, n=3)[0, 2] == 1
    assert nl.link_matrix(pairs, start=300, n=3, window=252)[0, 1] == 0   # older than the window


def test_peer_average_ignores_missing_and_self():
    W = np.array([[0, 2, 1], [2, 0, 0], [1, 0, 0]], dtype=float)
    X = np.array([[1.0, 4.0, np.nan]])
    out = nl.peer_average(X, W)
    assert out[0, 0] == 4.0 and out[0, 1] == 1.0 and out[0, 2] == 1.0
    assert np.isnan(nl.peer_average(np.array([[np.nan, np.nan, 3.0]]), W)[0, 1])


def test_roundups_make_no_links(market):
    md, _ = market
    art = nl.article_table(_news(md), md.dates, list(md.tickers))
    pairs = nl.comention_pairs(art)
    assert len(pairs) and (np.abs(pairs[:, 1] - pairs[:, 2]) == 1).all()      # only the two-company stories


def test_news_links_runs(market, cfg, tmp_path):
    md, _ = market
    ctx = FeatureContext(md, cfg)
    news = _news(md)
    rng = np.random.default_rng(1)
    C = pd.DataFrame(rng.poisson(1.0, md.close.shape).astype(float), index=md.dates, columns=md.tickers)
    V = pd.DataFrame(rng.poisson(50.0, md.close.shape).astype(float), index=md.dates, columns=md.tickers)
    sets = {"benzinga": nl.count_features("benzinga_articles", C), "wikipedia": nl.count_features("wiki_views", V)}
    res = nl.run(md, ctx, tmp_path, cfg, news=news, sets=sets)
    scan = pd.read_csv(tmp_path / "news_links_scan.csv")
    assert {"news_peer_ret_5d", "placebo_peer_ret_5d", "attention_dispersion"} <= set(scan["feature"])
    assert res["features"] >= 12 and (tmp_path / "news_links.md").exists()
    ll = pd.read_csv(tmp_path / "news_links_leadlag.csv")
    assert set(ll["lag_days"]) == set(range(-5, 6))


def test_return_features_wait_for_the_next_open(market, cfg):
    md, _ = market
    ctx = FeatureContext(md, cfg)
    art = nl.article_table(_news(md), md.dates, list(md.tickers))
    feats, _ = nl.link_features(md, ctx, art)
    rel = ctx.ret.sub(ctx.market_ret, axis=0).clip(-0.5, 0.5).rolling(5, min_periods=4).sum()
    pd.testing.assert_frame_equal(feats["own_ret_5d"], rel.shift(1))
    # changing the last day's returns cannot change any feature dated on or before that day
    d = md.dates[-1]
    assert feats["news_peer_ret_5d"].loc[d].notna().any()
    r2 = ctx.ret.copy()
    r2.loc[d] = 0.0
    base = r2.sub(ctx.market_ret, axis=0).clip(-0.5, 0.5).rolling(5, min_periods=4).sum().shift(1)
    np.testing.assert_allclose(base.loc[d].to_numpy(), feats["own_ret_5d"].loc[d].to_numpy(), equal_nan=True)
