"""Connections in the news (research task "newslinks").

The earlier news studies looked at each stock's own news. This one looks at
what news says about how stocks, and news sources, are *connected*.

1. **Stock-to-stock links.** Two companies tagged in the same Benzinga
   article (2 to 6 tagged companies; market round-ups are ignored) are linked;
   the link's weight is the number of such articles over the previous 12
   months. Links are rebuilt every month from articles already published.
   If investors are slow to carry news from one company to the companies it
   is written about with, a stock should follow its news-linked peers
   (Scherbina & Schlusche 2015). Features, per stock and day:

     news_peer_ret_1d / 5d / 21d   link-weighted peers' return, relative to the market
     news_peer_gap_5d              peers' 5-day return minus the stock's own
     xcluster_peer_ret_5d          the same, using only peers in a *different* price cluster
                                   (links that return correlation does not already know)
     larger_peer_ret_5d            only peers with more dollar volume (do big names lead?)
     news_peer_tone_5d             headline tone of the peers' own news
     news_peer_attention_5d        abnormal article count of the peers
     news_degree                   how many links a stock has
     placebo_peer_ret_5d           random peers with the same weights (should show nothing)
     cluster_peer_ret_5d, own_ret_5d   benchmarks: price-cluster peers, and plain reversal

2. **Source-to-source links.** Each source's abnormal attention per stock
   (Benzinga, GDELT online news, Wikipedia views, Hacker News, TV where
   collected) is compared across sources at leads and lags of up to 5 days:
   which source moves first? Then features from their (dis)agreement:

     sources_spiking               number of sources with an attention spike today
     multi_source_spike            two or more sources spike together
     benzinga_only_spike           a newswire spike that no other source has picked up
     crowd_only_spike              Wikipedia / Hacker News / GDELT spike with no newswire story
     attention_dispersion          spread of abnormal attention across sources

Dating follows ``news_zoo``: a feature is dated by the first session whose
open comes after the information was public, and traded from that open.
A = 2016-2021 fixes directions; B = 2022-2026 judges them. Books are daily,
dollar-neutral, z-score weighted on a 5-day-smoothed signal, charged the usual
half-spread + slippage.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..utils import LOG, cs_zscore, rank_ic
from .edge import _weights, cost_panel, portfolio_stats
from .news_zoo import SPLIT, count_features, entry_of_times, events_to_panel, scan_cross, targets

START_A = "2016-01-01"
LINK_WINDOW = 252            # sessions of articles behind each month's links
MIN_TAGGED, MAX_TAGGED = 2, 6
LAGS = range(-5, 6)
BOOK_HALFLIFE = 5
TARGETS = ["intraday", "next_1d", "next_5d", "next_20d"]


# -----------------------------------------------------------------------------
# co-mention links
# -----------------------------------------------------------------------------
def article_table(news: pd.DataFrame, dates: pd.DatetimeIndex, tickers: list[str]) -> pd.DataFrame:
    """One row per article: entry session, universe tickers tagged (as positions), headline tone."""
    from .alt_signals import _tone

    idx = {t: i for i, t in enumerate(tickers)}
    tagged = [[idx[s] for s in dict.fromkeys(str(x).split(",")) if s in idx] for x in news["symbols"].fillna("")]
    n_all = news["symbols"].fillna("").str.count(",").to_numpy() + 1
    return pd.DataFrame({"entry": entry_of_times(news["created_at"], dates), "tagged": tagged, "n_all": n_all,
                         "tone": news["headline"].fillna("").astype(str).map(_tone).to_numpy()})


def comention_pairs(art: pd.DataFrame) -> np.ndarray:
    """(entry, i, j) for every ordered pair of companies sharing an article, sorted by entry."""
    rows = []
    sel = art[(art["n_all"] >= MIN_TAGGED) & (art["n_all"] <= MAX_TAGGED)]
    for e, tg in zip(sel["entry"].to_numpy(), sel["tagged"]):
        if len(tg) >= 2:
            rows += [(e, i, j) for i in tg for j in tg if i != j]
    if not rows:
        return np.zeros((0, 3), dtype=np.int64)
    p = np.asarray(rows, dtype=np.int64)
    return p[np.argsort(p[:, 0], kind="stable")]


def month_blocks(dates: pd.DatetimeIndex) -> list[tuple[int, int]]:
    s = pd.Series(np.arange(len(dates)), index=dates).groupby(dates.to_period("M"))
    return [(int(a), int(b) + 1) for a, b in zip(s.min(), s.max())]


def link_matrix(pairs: np.ndarray, start: int, n: int, window: int = LINK_WINDOW) -> np.ndarray:
    """W[i, j] = articles naming i and j together with entry session in [start - window, start)."""
    lo, hi = np.searchsorted(pairs[:, 0], [start - window, start])
    W = np.zeros((n, n))
    if hi > lo:
        np.add.at(W, (pairs[lo:hi, 1], pairs[lo:hi, 2]), 1.0)
    return W


def peer_average(X: np.ndarray, W: np.ndarray) -> np.ndarray:
    """Row i: W-weighted average of the other stocks' values (NaN-aware; NaN if no linked peer has one)."""
    ok = np.isfinite(X)
    num = np.where(ok, X, 0.0) @ W.T
    den = ok.astype(float) @ W.T
    return np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)


def link_features(md, ctx, art: pd.DataFrame, seed: int = 0) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    dates, tickers = md.dates, list(md.tickers)
    n = len(tickers)
    pairs = comention_pairs(art)
    rel = ctx.ret.sub(ctx.market_ret, axis=0).clip(-0.5, 0.5)
    base = {"r1": rel, "r5": rel.rolling(5, min_periods=4).sum(), "r21": rel.rolling(21, min_periods=15).sum()}
    # peers' own news, by entry session (known before that session's open)
    ex = art.explode("tagged").dropna(subset=["tagged"])
    ex = ex.assign(ticker=np.asarray(tickers, dtype=object)[ex["tagged"].to_numpy(dtype=int)])
    C = events_to_panel(ex, dates, tickers)
    T = events_to_panel(ex, dates, tickers, "tone")
    news_base = {"tone5": T.rolling(5).sum().where(C.rolling(5).sum() > 0),
                 "att5": count_features("x", C)["x:abnormal_5d"]}
    clusters = ctx.clusters.to_numpy()
    adv = ctx.adv.to_numpy()
    rng = np.random.default_rng(seed)
    names = ["news_peer_ret_1d", "news_peer_ret_5d", "news_peer_ret_21d", "xcluster_peer_ret_5d",
             "larger_peer_ret_5d", "placebo_peer_ret_5d", "cluster_peer_ret_5d", "news_peer_tone_5d",
             "news_peer_attention_5d", "news_degree"]
    out = {k: np.full((len(dates), n), np.nan) for k in names}
    arr = {k: v.to_numpy(dtype=float) for k, v in {**base, **news_base}.items()}
    stats = []
    for s, e in month_blocks(dates):
        W = link_matrix(pairs, s, n)
        if W.sum() == 0:
            continue
        ref = max(s - 1, 0)                                   # the last session before the month
        cl = clusters[ref]
        same = (cl[:, None] == cl[None, :]) & np.isfinite(cl)[:, None] & np.isfinite(cl)[None, :]
        a = np.nan_to_num(adv[ref])
        blk = slice(s, e)
        out["news_peer_ret_1d"][blk] = peer_average(arr["r1"][blk], W)
        out["news_peer_ret_5d"][blk] = peer_average(arr["r5"][blk], W)
        out["news_peer_ret_21d"][blk] = peer_average(arr["r21"][blk], W)
        out["xcluster_peer_ret_5d"][blk] = peer_average(arr["r5"][blk], np.where(same, 0.0, W))
        out["larger_peer_ret_5d"][blk] = peer_average(arr["r5"][blk], np.where(a[None, :] > a[:, None], W, 0.0))
        out["placebo_peer_ret_5d"][blk] = peer_average(arr["r5"][blk], W[:, rng.permutation(n)])
        S = same.astype(float)
        np.fill_diagonal(S, 0.0)
        out["cluster_peer_ret_5d"][blk] = peer_average(arr["r5"][blk], S)
        out["news_peer_tone_5d"][blk] = peer_average(arr["tone5"][blk], W)
        out["news_peer_attention_5d"][blk] = peer_average(arr["att5"][blk], W)
        deg = (W > 0).sum(axis=1).astype(float)
        out["news_degree"][blk] = np.where(deg > 0, np.log1p(deg), np.nan)[None, :]
        linked = W > 0
        stats.append({"month": str(dates[s].to_period("M")), "stocks_with_links": int((deg > 0).sum()),
                      "links": int(linked.sum() // 2), "median_links": float(np.median(deg[deg > 0])) if (deg > 0).any() else 0,
                      "share_cross_cluster": float((linked & ~same).sum() / max(linked.sum(), 1))})
    frame = lambda a: pd.DataFrame(a, index=dates, columns=tickers)  # noqa: E731
    feats = {}
    for k in names:
        f = frame(out[k])
        # return-based features are known at the close: usable from the next open (news-based ones already are)
        feats[k] = f.shift(1) if "ret" in k or k == "news_degree" else f
    own5 = base["r5"].shift(1)
    feats["own_ret_5d"] = own5
    feats["news_peer_gap_5d"] = feats["news_peer_ret_5d"] - own5
    return feats, pd.DataFrame(stats)


# -----------------------------------------------------------------------------
# source-to-source
# -----------------------------------------------------------------------------
def attention_panels(sets: dict[str, dict]) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame]]:
    """(abnormal attention, spike flag) per source, from ``news_zoo`` feature sets."""
    want = {"benzinga": "benzinga_articles", "gdelt": "gdelt_news", "wikipedia": "wiki_views",
            "hacker_news": "hn_stories", "tv": "tv_news"}
    flat = {k: v for feats in sets.values() for k, v in feats.items()}
    ab, sp = {}, {}
    for label, key in want.items():
        a, s = flat.get(f"{key}:abnormal"), flat.get(f"{key}:spike")
        if a is not None and a.notna().sum().sum() > 0:
            # a stock is "covered" by a source once that source has ever shown it
            seen = (flat[f"{key}:level"] > 0).cummax()
            ab[label], sp[label] = a.where(seen), s.where(seen)
    return ab, sp


def lead_lag(ab: dict[str, pd.DataFrame], start: str = "2017-01-01") -> pd.DataFrame:
    """Average daily cross-sectional rank correlation of source A's abnormal attention on day d
    with source B's on day d+k. A peak at k > 0 means A moves first."""
    rows = []
    if not any((A.index >= start).any() for A in ab.values()):
        start = "1900-01-01"
    for a, A in ab.items():
        Aa = A[A.index >= start].to_numpy(dtype=float)
        for b, B in ab.items():
            if a == b:
                continue
            Bf = B[B.index >= start]
            for k in LAGS:
                ic = rank_ic(Aa, Bf.shift(-k).to_numpy(dtype=float))
                rows.append({"leader": a, "follower": b, "lag_days": k, "corr": float(np.nanmean(ic)) if np.isfinite(ic).any() else np.nan})
    return pd.DataFrame(rows)


def source_features(ab: dict, sp: dict) -> dict[str, pd.DataFrame]:
    if len(sp) < 2:
        return {}
    keys = list(sp)
    S = np.stack([sp[k].to_numpy(dtype=float) for k in keys], axis=2)
    covered = np.isfinite(S)
    n_cov = covered.sum(axis=2)
    n_spk = np.nansum(S, axis=2)
    like = next(iter(sp.values()))
    frame = lambda a: pd.DataFrame(a, index=like.index, columns=like.columns)  # noqa: E731
    two = n_cov >= 2                                           # needs a second source to compare with
    feats = {"sources_spiking": frame(np.where(two, n_spk, np.nan)),
             "multi_source_spike": frame(np.where(two, (n_spk >= 2).astype(float), np.nan))}
    if "benzinga" in keys:
        b = np.nan_to_num(S[:, :, keys.index("benzinga")])
        others = n_spk - b
        ok = two & covered[:, :, keys.index("benzinga")]
        feats["benzinga_only_spike"] = frame(np.where(ok, ((b > 0) & (others == 0)).astype(float), np.nan))
        feats["crowd_only_spike"] = frame(np.where(ok, ((b == 0) & (others > 0)).astype(float), np.nan))
    Z = np.stack([cs_zscore(ab[k]).to_numpy(dtype=float) for k in keys], axis=2)
    with np.errstate(invalid="ignore"):
        disp = np.nanstd(Z, axis=2)
    feats["attention_dispersion"] = frame(np.where(np.isfinite(Z).sum(axis=2) >= 2, disp, np.nan))
    return feats


# -----------------------------------------------------------------------------
# books
# -----------------------------------------------------------------------------
def _sharpe(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(252)) if len(x) > 60 and x.std() > 0 else np.nan


def books(feats: dict[str, pd.DataFrame], scan: pd.DataFrame, md, ctx, min_t: float = 2.0) -> tuple[pd.DataFrame, dict]:
    """A daily book for every feature whose 5-day direction is clear in A (|t| >= min_t), judged in B."""
    o = md.open
    r1 = (o.shift(-2) / o.shift(-1) - 1).clip(-0.5, 0.5)
    cost = cost_panel(ctx)
    mask = ctx.tradable
    tA = scan[scan["target"] == "next_5d"].set_index("feature")["t_A"]
    rows, daily = [], {}
    for name, F in feats.items():
        t = tA.get(name, np.nan)
        if not np.isfinite(t) or abs(t) < min_t:
            continue
        # dated by entry session d (trade at d's open) -> decided at the close of d-1
        z = cs_zscore(F).shift(-1) * np.sign(t)
        z = z.ewm(halflife=BOOK_HALFLIFE, ignore_na=True).mean()
        d = portfolio_stats(_weights(z, mask), r1, cost)
        live = _weights(z, mask).abs().sum(axis=1) > 0
        d = d[live & (d.index >= START_A)]
        A, B = d[d.index < SPLIT], d[d.index >= SPLIT]
        rows.append({"feature": name, "direction": "+" if t > 0 else "-", "t_A_5d": float(t),
                     "gross_sharpe_A": _sharpe(A["gross"]), "net_sharpe_A": _sharpe(A["net"]),
                     "gross_sharpe_B": _sharpe(B["gross"]), "net_sharpe_B": _sharpe(B["net"]),
                     "net_ret_B": float(B["net"].mean() * 252) if len(B) else np.nan,
                     "turnover_yr_B": float(B["turnover"].mean() * 252) if len(B) else np.nan,
                     "breakeven_bp_B": float(B["gross"].sum() / max(B["turnover"].sum(), 1e-12) * 1e4) if len(B) else np.nan})
        daily[name] = d
    return pd.DataFrame(rows), daily


# -----------------------------------------------------------------------------
def run(md, ctx, out: Path, cfg, news: pd.DataFrame | None = None, sets: dict | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    data_root = cfg.data.cache_dir
    if news is None:
        npath = Path(data_root) / "news"
        if any(npath.glob("news_*.parquet")):
            from ..data.news import load_news

            news = load_news(npath)
    if news is None or news.empty:
        (out / "news_links.md").write_text("## Connections in the news\n\nNo news data found.\n")
        return {"error": "no news data"}
    dates, tickers = md.dates, list(md.tickers)
    art = article_table(news, dates, tickers)
    LOG.info("newslinks: %d articles, %d naming 2-%d companies", len(art),
             int(((art["n_all"] >= MIN_TAGGED) & (art["n_all"] <= MAX_TAGGED)).sum()), MAX_TAGGED)
    link_feats, link_stats = link_features(md, ctx, art)
    link_stats.to_csv(out / "news_links_network.csv", index=False)

    if sets is None:
        sets = {}
        try:
            from ..data.media import company_names, media_root
            from .news_zoo import benzinga_feature_sets, media_feature_sets

            sets = media_feature_sets(md, media_root(), data_root, company_names(tickers, data_root))
            sets.update(benzinga_feature_sets(md, news))
        except Exception as exc:  # noqa: BLE001  the link study does not depend on the other sources
            LOG.warning("newslinks: source panels unavailable: %s", exc)
    ab, sp = attention_panels(sets)
    ll = lead_lag(ab) if len(ab) >= 2 else pd.DataFrame()
    ll.to_csv(out / "news_links_leadlag.csv", index=False)
    src_feats = source_features(ab, sp)

    tg = {k: v.to_numpy(dtype=float) for k, v in targets(md).items() if k in TARGETS}
    mask = ctx.tradable.reindex(index=dates, columns=tickers).fillna(False)
    scan = pd.DataFrame(scan_cross(link_feats, tg, mask, "links") + scan_cross(src_feats, tg, mask, "sources"))
    scan.to_csv(out / "news_links_scan.csv", index=False)
    all_feats = {**link_feats, **src_feats}
    bk, daily = books(all_feats, scan, md, ctx) if len(scan) else (pd.DataFrame(), {})
    bk.to_csv(out / "news_links_books.csv", index=False)

    lines = ["## Connections in the news", "",
             "Links between stocks from articles that name them together, and links between news sources from "
             "which one reacts first. A = 2016-2021 (fixes directions), B = 2022-2026 (judges). Features are dated "
             "by the first open after the information was public.", ""]
    summary = {"articles": len(art), "features": len(all_feats)}
    if len(link_stats):
        last = link_stats.iloc[-1]
        lines += [f"**Network:** in {last['month']}, {int(last['stocks_with_links'])} stocks had at least one link "
                  f"({int(last['links'])} links, median {last['median_links']:.0f} per stock); "
                  f"{100 * link_stats['share_cross_cluster'].mean():.0f}% of links join stocks in different price clusters.", ""]
    cols = ["feature", "target", "names_per_day", "ic_A", "t_A", "ic_B", "t_B", "spread_bp_A", "spread_bp_B"]
    for src, title in (("links", "Stock-to-stock links"), ("sources", "Source-to-source features")):
        part = scan[(scan["source"] == src) & scan["target"].isin(["next_1d", "next_5d", "next_20d"])] if len(scan) else scan
        if len(part):
            lines += [f"### {title}", "", part[cols].round(4).to_markdown(index=False), ""]
    if len(ll):
        piv = ll.pivot_table(index=["leader", "follower"], columns="lag_days", values="corr").round(3)
        best = ll.dropna(subset=["corr"])
        best = best.loc[best.groupby(["leader", "follower"])["corr"].idxmax()]
        lead = best[best["lag_days"] > 0]
        lines += ["### Which source moves first", "",
                  "Correlation of the leader's abnormal attention on day d with the follower's on day d+k "
                  "(columns are k). A row that peaks at k > 0 means the leader reacts first.", "",
                  piv.to_markdown(), ""]
        if len(lead):
            lines += ["Pairs that peak at a positive lag: " + "; ".join(
                f"{r.leader} leads {r.follower} by {int(r.lag_days)}d ({r['corr']:.3f})" for _, r in lead.iterrows()) + ".", ""]
        else:
            lines += ["No pair peaks at a positive lag: at daily resolution the sources move on the same day.", ""]
    if len(bk):
        bk = bk.sort_values("net_sharpe_A", ascending=False)
        top = bk.iloc[0]
        daily[top["feature"]].to_csv(out / "news_links_chosen_daily.csv")
        summary.update(chosen=top["feature"], net_sharpe_A=float(top["net_sharpe_A"]), net_sharpe_B=float(top["net_sharpe_B"]))
        lines += ["### Books after costs", "",
                  f"Daily dollar-neutral books on a {BOOK_HALFLIFE}-day-smoothed signal, only for features with |t| >= 2 "
                  "at 5 days in A, in the direction found in A.", "",
                  f"**Chosen on A alone:** `{top['feature']}` ({top['direction']}): net Sharpe {top['net_sharpe_A']:.2f} in "
                  f"2016-2021, **{top['net_sharpe_B']:.2f} in 2022-2026** (gross {top['gross_sharpe_B']:.2f}, "
                  f"break-even cost {top['breakeven_bp_B']:.1f} bp).", "",
                  bk.round(3).to_markdown(index=False), ""]
    else:
        lines += ["### Books after costs", "", "No feature had a clear 5-day direction in 2016-2021 (|t| >= 2), "
                  "so no book was formed.", ""]
    (out / "news_links.md").write_text("\n".join(lines) + "\n")
    return summary
