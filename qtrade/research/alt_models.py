"""Slow models on fundamentals, insiders and SEC filing events, backtested after costs.

Run on real data with a commit tagged ``[research: altmodels]`` (or the
research workflow's ``tasks`` input). The price signals in this repository
lose to costs because they trade daily; these models rebalance once a month.

Inputs (each used only from the day after it became public):

* fundamentals   sue, ear, earnings yield, book-to-market, gross profitability,
                 asset growth, accruals (``alt_signals``); earnings/revenue growth,
                 ROE, leverage, buybacks, R&D intensity, cash, SUE revision,
                 filing delay (``ideas``)
* insiders       net and cluster buying (``ideas``); opportunistic vs routine (``altdata``)
* SEC events     late-filing notices, issuance, 13D stakes, 8-K items, comment
                 letters (``altdata``; downloaded here if missing)
* filing text    "Lazy Prices" similarity, when at least half the universe has it

Models, all forecasting the next 21 trading days' return across stocks, all
using only the past at every month-end:

    equal_<family>   average z-score of one family, signs from the literature (nothing fitted)
    equal_all        average of the family composites
    ic_weighted      each signal weighted by its past IC t-stat (expanding window)
    ridge_<alpha>    ridge regression, refit every 12 months on the past 60
    gbm              gradient-boosted trees, same schedule

Each forecast becomes a dollar-neutral book set at the month's last close and
traded at the next open: over all tradable stocks or the 300 most liquid,
weights proportional to the forecast or top/bottom 20%, with or without
removing market beta from the forecast. Costs: half-spread by liquidity tier
plus 1 bp slippage (the same as every other study).

The rules of the repository apply. 2006-2014 chooses; 2015-2026 only checks.
The reported model is the one with the best *first-period* net Sharpe; its
second-period Sharpe is the honest number. With many variants tried, the best
first-period Sharpe is partly luck, so the table also shows the median variant.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

from ..utils import LOG, rank_ic
from .edge import SPLIT, START_1ST, cost_panel

HORIZON = 21
MIN_LIVE_DAYS = 500          # a variant needs two years of trading in 2006-2014 to be chosen
REFIT_MONTHS = 12
TRAIN_MONTHS = 60
MIN_TRAIN_MONTHS = 24
RIDGE_ALPHAS = (0.1, 1.0, 10.0)   # as a fraction of the number of training rows
IDEA_NAMES = {
    "fundamental": ["earnings_growth", "revenue_growth", "roe", "low_leverage", "net_buyback", "rd_intensity",
                    "cash_ratio", "sue_revision", "filing_delay"],
    "insider": ["insider_net_buy", "insider_cluster_buy"],
}
ALT_FAMILY = {"alt:insider": "insider", "alt:sec events": "sec_events", "alt:filing text": "filing_text"}
SKIP = {"insider_routine_placebo"}          # a placebo, not a predictor


# -----------------------------------------------------------------------------
# inputs
# -----------------------------------------------------------------------------
def fetch_inputs(root: str, tickers: list[str]) -> dict:
    """Download the SEC sources that are missing (set ALT_FETCH=0 to skip, e.g. offline)."""
    if os.environ.get("ALT_FETCH", "1") == "0":
        return {"skipped": True}
    from ..altdata import SOURCES

    budgets = {"sec_filings": float(os.environ.get("ALT_FILINGS_BUDGET_MIN", 40)),
               "sec_insider": float(os.environ.get("ALT_INSIDER_BUDGET_MIN", 60)),
               "filing_text": float(os.environ.get("ALT_TEXT_BUDGET_MIN", 0))}
    rep = {}
    for name, budget in budgets.items():
        if budget <= 0:
            continue
        try:
            rep[name] = SOURCES[name].fetch(root, tickers, budget_min=budget)
        except BaseException as exc:  # noqa: BLE001  SecClient raises SystemExit on a refused request
            if isinstance(exc, KeyboardInterrupt):
                raise
            LOG.warning("altmodels: fetching %s failed: %s", name, exc)
            rep[name] = {"error": str(exc)}
    return rep


def gather_signals(md, ctx, root: str, data: dict | None = None) -> tuple[dict, dict]:
    """Every slow signal available, normalised, with its family."""
    from ..altdata import compute_alt
    from ..signals import normalize_signal
    from . import ideas
    from .alt_signals import fundamental_signals

    sigs, fam = {}, {}
    facts = None
    fpath = Path(root) / "fundamentals" / "fundamentals.parquet"
    if fpath.exists():
        from ..data.fundamentals import load_fundamentals

        facts = load_fundamentals(fpath.parent)
        for k, v in fundamental_signals(md, ctx, facts).items():
            sigs[k], fam[k] = normalize_signal(v, ctx.tradable), "fundamental"
    have_insider = any((Path(root) / "public" / "insider").glob("*.parquet"))
    for family, names in IDEA_NAMES.items():
        if family == "insider" and not have_insider:      # the idea would start a long download
            continue
        for n in names:
            try:
                raw = ideas.IDEAS[n][2](md, ctx, facts)
            except Exception as exc:  # noqa: BLE001  missing data for one idea should not stop the rest
                LOG.warning("altmodels: idea %s failed: %s", n, exc)
                continue
            if raw is not None and raw.notna().sum().sum() > 0:
                sigs[n], fam[n] = normalize_signal(raw, ctx.tradable), family
    alt, afam = compute_alt(md, ctx, root, data=data)
    for k, v in alt.items():
        if k in SKIP:
            continue
        f = ALT_FAMILY.get(afam[k], afam[k])
        if f == "filing_text":
            has = (v != 0) & v.notna()
            if has.any(axis=0).mean() < 0.5:      # partly downloaded: not yet a fair cross-section
                LOG.info("altmodels: %s left out (covers %.0f%% of stocks)", k, 100 * has.any(axis=0).mean())
                continue
        sigs[k], fam[k] = v, f
    return sigs, fam


# -----------------------------------------------------------------------------
# monthly panel
# -----------------------------------------------------------------------------
def month_ends(dates: pd.DatetimeIndex) -> np.ndarray:
    """Positions of each month's last trading day (the final, possibly partial, month included)."""
    s = pd.Series(np.arange(len(dates)), index=dates)
    return s.groupby(dates.to_period("M")).max().to_numpy()


def monthly_panel(md, ctx, sigs: dict) -> dict:
    o = md.open
    pos = month_ends(md.dates)
    fwd = (o.shift(-(1 + HORIZON)) / o.shift(-1) - 1).where(ctx.tradable).to_numpy()[pos]
    names = list(sigs)
    X = np.stack([sigs[n].to_numpy(dtype="float64")[pos] for n in names], axis=2)      # (months, stocks, signals)
    mask = ctx.tradable.to_numpy()[pos]
    X = np.where(mask[:, :, None], np.nan_to_num(X), np.nan)
    return {"pos": pos, "dates": md.dates[pos], "X": X, "fwd": fwd, "mask": mask, "names": names}


def _rank_target(y: np.ndarray) -> np.ndarray:
    """Forward return as a cross-sectional rank in [-0.5, 0.5] (NaN kept)."""
    r = pd.DataFrame(y).rank(axis=1, pct=True).to_numpy()
    return r - 0.5


def known_by(panel: dict, m: int) -> np.ndarray:
    """Months whose 21-day forward return is fully known at month-end ``m``."""
    return np.nonzero(panel["pos"][:m] + 1 + HORIZON <= panel["pos"][m])[0]


# -----------------------------------------------------------------------------
# models: each returns a (months, stocks) forecast, NaN where it has none
# -----------------------------------------------------------------------------
def equal_models(panel: dict, fam: dict) -> dict[str, np.ndarray]:
    X, names = panel["X"], panel["names"]
    out, comps = {}, []
    for family in sorted(set(fam.values())):
        cols = [i for i, n in enumerate(names) if fam[n] == family]
        Z = X[:, :, cols]
        live = (np.nan_to_num(Z) != 0).any(axis=1)                    # (months, signals): does it say anything yet
        n_live = live.sum(axis=1)
        f = np.where(n_live[:, None] > 0, np.nansum(Z, axis=2) / np.maximum(n_live, 1)[:, None], np.nan)
        f = np.where(panel["mask"], f, np.nan)
        out[f"equal_{family}"] = f
        sd = np.nanstd(f, axis=1, keepdims=True)
        comps.append(np.where(sd > 0, f / np.where(sd > 0, sd, 1), np.nan))
    if len(comps) > 1:
        stack = np.stack(comps, axis=2)
        with np.errstate(invalid="ignore"):
            allf = np.nanmean(stack, axis=2)
        out["equal_all"] = np.where(np.isfinite(stack).any(axis=2), allf, np.nan)
    return out


def monthly_ic(panel: dict) -> np.ndarray:
    """(months, signals) rank IC of each signal with the next 21 days."""
    X, y = panel["X"], panel["fwd"]
    ic = np.full(X.shape[::2], np.nan)
    for j in range(X.shape[2]):
        x = np.where(np.nan_to_num(X[:, :, j]) != 0, X[:, :, j], np.nan)      # 0 = no view
        ic[:, j] = rank_ic(x, y)
    return ic


def ic_weighted_model(panel: dict, ic: np.ndarray, min_months: int = 12) -> np.ndarray:
    X = panel["X"]
    f = np.full(X.shape[:2], np.nan)
    for m in range(X.shape[0]):
        past = ic[known_by(panel, m)]
        n = np.isfinite(past).sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            t = np.nanmean(past, axis=0) / np.nanstd(past, axis=0) * np.sqrt(n)
        w = np.where((n >= min_months) & np.isfinite(t), t, 0.0)
        if np.abs(w).sum() > 0:
            f[m] = np.where(panel["mask"][m], np.nan_to_num(X[m]) @ (w / np.abs(w).sum()), np.nan)
    return f


def _train_rows(panel: dict, months: np.ndarray, target: np.ndarray):
    X = panel["X"][months].reshape(-1, panel["X"].shape[2])
    y = target[months].reshape(-1)
    ok = np.isfinite(y) & np.isfinite(X).all(axis=1)
    return X[ok], y[ok]


def fitted_models(panel: dict, with_gbm: bool = True) -> dict[str, np.ndarray]:
    """Ridge (three penalties) and boosted trees, refit every REFIT_MONTHS on the past TRAIN_MONTHS."""
    X = panel["X"]
    M = X.shape[0]
    target = _rank_target(panel["fwd"])
    out = {f"ridge_{a:g}": np.full(X.shape[:2], np.nan) for a in RIDGE_ALPHAS}
    if with_gbm:
        out["gbm"] = np.full(X.shape[:2], np.nan)
    fits, last_fit = None, -10**9
    for m in range(M):
        if m - last_fit >= REFIT_MONTHS:
            train = known_by(panel, m)[-TRAIN_MONTHS:]
            if len(train) >= MIN_TRAIN_MONTHS:
                Xt, yt = _train_rows(panel, train, target)
                keep = Xt.std(axis=0) > 0                       # signals with no data yet get no weight
                if len(yt) > 1000 and keep.any():
                    A = Xt[:, keep]
                    G = A.T @ A
                    fits = {"keep": keep}
                    for a in RIDGE_ALPHAS:
                        fits[f"ridge_{a:g}"] = np.linalg.solve(G + a * len(yt) * np.eye(keep.sum()), A.T @ yt)
                    if with_gbm:
                        from sklearn.ensemble import HistGradientBoostingRegressor

                        fits["gbm"] = HistGradientBoostingRegressor(
                            max_iter=150, learning_rate=0.05, max_depth=3, min_samples_leaf=200,
                            l2_regularization=1.0, random_state=0).fit(A, yt)
                    last_fit = m
        if fits is None:
            continue
        ok = panel["mask"][m]
        A = np.nan_to_num(X[m][:, fits["keep"]])
        for name in out:
            pred = fits[name].predict(A) if name == "gbm" else A @ fits[name]
            out[name][m] = np.where(ok, pred, np.nan)
    return out


# -----------------------------------------------------------------------------
# books
# -----------------------------------------------------------------------------
def _shape(f: np.ndarray, kind: str) -> np.ndarray:
    """Forecast -> raw position scores per month (dollar-neutral, unscaled)."""
    r = pd.DataFrame(f).rank(axis=1, pct=True).to_numpy()
    if kind == "quintile":
        return np.where(r > 0.8, 1.0, np.where(r <= 0.2, -1.0, np.where(np.isfinite(r), 0.0, np.nan)))
    mu, sd = np.nanmean(f, axis=1, keepdims=True), np.nanstd(f, axis=1, keepdims=True)
    return np.clip((f - mu) / np.where(sd > 0, sd, np.nan), -3, 3)


def _remove_beta(f: np.ndarray, beta: np.ndarray) -> np.ndarray:
    out = np.full_like(f, np.nan)
    for m in range(f.shape[0]):
        ok = np.isfinite(f[m]) & np.isfinite(beta[m])
        if ok.sum() < 20:
            continue
        b = beta[m, ok] - beta[m, ok].mean()
        y = f[m, ok] - f[m, ok].mean()
        out[m, ok] = y - b * (b @ y) / max(b @ b, 1e-12)
    return out


def book_returns(score: np.ndarray, panel: dict, r1: np.ndarray, cost: np.ndarray, n_days: int) -> pd.DataFrame:
    """Daily gross/net return, turnover and gross exposure of a book whose weights are set at
    each month-end close (decision), trade at the next open, and are held until the next one."""
    s = score - np.nanmean(score, axis=1, keepdims=True)
    tot = np.nansum(np.abs(s), axis=1, keepdims=True)
    w_m = np.nan_to_num(np.where(tot > 0, s / np.where(tot > 0, tot, 1), 0.0))
    idx = np.searchsorted(panel["pos"], np.arange(n_days), side="right") - 1     # month-end in force on day t
    w = np.where(idx[:, None] >= 0, w_m[np.maximum(idx, 0)], 0.0)
    dw = np.abs(np.diff(w, axis=0, prepend=np.zeros((1, w.shape[1]))))
    gross = np.nansum(w * r1, axis=1)                    # decided at close t, earns open t+1 -> open t+2
    return pd.DataFrame({"gross": gross, "net": gross - np.nansum(dw * cost, axis=1),
                         "turnover": dw.sum(axis=1), "exposure": np.abs(w).sum(axis=1)})


def period_stats(daily: pd.DataFrame, market: pd.Series) -> dict:
    res = {}
    live = daily["exposure"] > 0
    for name, sel in (("1st", (daily.index >= START_1ST) & (daily.index < SPLIT)), ("2nd", daily.index >= SPLIT)):
        d = daily[sel & live]
        res[f"days_{name}"] = len(d)
        if len(d) < 60:
            continue
        for col in ("gross", "net"):
            sd = d[col].std()
            res[f"{col}_sharpe_{name}"] = d[col].mean() / sd * np.sqrt(252) if sd > 0 else np.nan
        res[f"net_ret_{name}"] = d["net"].mean() * 252
        res[f"vol_{name}"] = d["net"].std() * np.sqrt(252)
        res[f"turnover_yr_{name}"] = d["turnover"].mean() * 252
        eq = (1 + d["net"]).cumprod()
        res[f"max_dd_{name}"] = float((eq / eq.cummax() - 1).min())
        mk = market.shift(-1).reindex(d.index)            # day t+1's market return: most of the open-to-open day
        ok = mk.notna()
        if ok.sum() > 60 and mk[ok].var() > 0:
            res[f"beta_{name}"] = float(np.cov(d["net"][ok], mk[ok])[0, 1] / mk[ok].var())
    return res


def choose(tab: pd.DataFrame) -> pd.Series | None:
    """The variant with the best first-period net Sharpe (never looks at the second period)."""
    ok = tab[(tab["days_1st"] >= MIN_LIVE_DAYS) & tab["net_sharpe_1st"].notna()]
    return None if ok.empty else ok.sort_values("net_sharpe_1st", ascending=False).iloc[0]


# -----------------------------------------------------------------------------
def run(md, ctx, out: Path, cfg, data: dict | None = None, with_gbm: bool = True) -> dict:
    root = cfg.data.cache_dir
    out.mkdir(parents=True, exist_ok=True)
    fetched = fetch_inputs(root, list(md.tickers)) if data is None else {"skipped": True}
    sigs, fam = gather_signals(md, ctx, root, data)
    if len(sigs) < 2:
        (out / "altmodels.md").write_text("## Slow models on public data\n\nNo fundamentals, insider or SEC data found.\n")
        return {"error": "no slow signals available", "fetched": fetched}
    LOG.info("altmodels: %d signals in %d families", len(sigs), len(set(fam.values())))

    # per-signal scorecard (monthly books)
    from ..altdata.score import run as scorecard

    score_tab = scorecard(md, ctx, sigs, fam, out)

    panel = monthly_panel(md, ctx, sigs)
    models = equal_models(panel, fam)
    ic = monthly_ic(panel)
    models["ic_weighted"] = ic_weighted_model(panel, ic)
    models.update(fitted_models(panel, with_gbm))

    o = md.open
    r1 = (o.shift(-2) / o.shift(-1) - 1).clip(-0.5, 0.5).to_numpy()
    cost = cost_panel(ctx).to_numpy()
    adv_rank = ctx.adv.where(ctx.tradable).rank(axis=1, ascending=False).to_numpy()[panel["pos"]]
    beta = ctx.beta_252.to_numpy()[panel["pos"]]
    market = ctx.market_ret
    rows, dailies = [], {}
    for mname, f in models.items():
        fic = pd.Series(rank_ic(f, panel["fwd"]), index=panel["dates"])
        for neutral in (False, True):
            fb = _remove_beta(f, beta) if neutral else f
            for uni in ("all", "top300"):
                fu = np.where(adv_rank <= 300, fb, np.nan) if uni == "top300" else fb
                for shape in ("zscore", "quintile"):
                    key = f"{mname}|{uni}|{shape}|{'beta-neutral' if neutral else 'dollar-neutral'}"
                    daily = book_returns(_shape(fu, shape), panel, r1, cost, len(md.dates))
                    daily.index = md.dates
                    dailies[key] = daily
                    rows.append({"variant": key, "model": mname, "universe": uni, "weights": shape,
                                 "neutral": "beta" if neutral else "dollar",
                                 "ic_1st": fic[(fic.index >= START_1ST) & (fic.index < SPLIT)].mean(),
                                 "ic_2nd": fic[fic.index >= SPLIT].mean(), **period_stats(daily, market)})
        LOG.info("altmodels: %s done", mname)
    tab = pd.DataFrame(rows)
    for c in ("net_sharpe_1st", "net_sharpe_2nd", "gross_sharpe_2nd", "net_ret_2nd", "vol_2nd", "max_dd_2nd",
              "turnover_yr_2nd", "beta_2nd"):
        if c not in tab:
            tab[c] = np.nan
    tab.to_csv(out / "altmodels.csv", index=False)

    best = choose(tab)
    summary = {"signals": len(sigs), "variants": len(tab), "fetched": fetched}
    lines = ["## Slow models on public data (fundamentals, insiders, SEC filings)", "",
             f"{len(sigs)} signals in {len(set(fam.values()))} families ({', '.join(sorted(set(fam.values())))}); "
             f"{len(models)} models x 8 portfolio shapes = {len(tab)} variants. Monthly rebalance, next-open fills, "
             "spread + slippage charged. '1st' = 2006-2014 (chooses), '2nd' = 2015-2026 (checks). "
             "Sharpe is measured only over days a variant holds positions.", ""]
    cols = ["variant", "days_1st", "net_sharpe_1st", "net_sharpe_2nd", "gross_sharpe_2nd", "net_ret_2nd", "vol_2nd",
            "max_dd_2nd", "turnover_yr_2nd", "beta_2nd", "ic_1st", "ic_2nd"]
    cols = [c for c in cols if c in tab]
    if best is not None:
        key = best["variant"]
        dailies[key].to_csv(out / "altmodels_chosen_daily.csv")
        summary.update(chosen=key, net_sharpe_1st=float(best["net_sharpe_1st"]),
                       net_sharpe_2nd=float(best.get("net_sharpe_2nd", np.nan)))
        elig = tab[(tab["days_1st"] >= MIN_LIVE_DAYS) & tab["net_sharpe_1st"].notna()]
        top5 = elig.sort_values("net_sharpe_1st", ascending=False).head(5)
        lines += [f"**Chosen on 2006-2014 alone:** `{key}`: net Sharpe {best['net_sharpe_1st']:.2f} in the first period "
                  f"({int(best['days_1st'])} trading days), **{best.get('net_sharpe_2nd', np.nan):.2f} in 2015-2026**.", "",
                  f"For scale: the median variant's net Sharpe is {elig['net_sharpe_1st'].median():.2f} / "
                  f"{elig['net_sharpe_2nd'].median():.2f}, and the top five by first-period Sharpe average "
                  f"{top5['net_sharpe_1st'].mean():.2f} / {top5['net_sharpe_2nd'].mean():.2f}. "
                  f"The best second-period Sharpe of any variant is {tab['net_sharpe_2nd'].max():.2f}, but picking it "
                  "would be choosing after seeing the answer.", "",
                  "Top ten by first-period net Sharpe:", "",
                  elig.sort_values("net_sharpe_1st", ascending=False).head(10)[cols].round(3).to_markdown(index=False), ""]
        rpath = Path(root) / "reversal_daily.csv"
        if rpath.exists():
            rev = pd.read_csv(rpath, index_col=0, parse_dates=True)["ret"]
            d = dailies[key]
            both = pd.concat([d.loc[d["exposure"] > 0, "net"].rename("alt"), rev.rename("rev")], axis=1).dropna()
            both = both[both.index >= SPLIT]
            if len(both) > 250:
                s = both / both.std()
                blend = s.mean(axis=1)
                sh = lambda x: x.mean() / x.std() * np.sqrt(252)  # noqa: E731
                lines += [f"With the reversal book in 2015-2026 ({len(both)} days): correlation "
                          f"{both.corr().iloc[0, 1]:.2f}; Sharpe {sh(both['alt']):.2f} (this model), "
                          f"{sh(both['rev']):.2f} (reversal), {sh(blend):.2f} (equal-risk blend; volatilities "
                          "measured in-sample).", ""]
                summary["blend_sharpe_2nd"] = float(sh(blend))
    else:
        lines += ["No variant traded for two years in 2006-2014, so nothing could be chosen honestly.", ""]
    by_model = tab[(tab["universe"] == "all") & (tab["weights"] == "zscore") & (tab["neutral"] == "dollar")]
    lines += ["Every model, plain version (all stocks, z-score weights, dollar-neutral):", "",
              by_model[cols].round(3).to_markdown(index=False), "",
              "Per-signal scorecard: `altdata.md`. All variants: `altmodels.csv`.", ""]
    (out / "altmodels.md").write_text("\n".join(lines) + "\n")
    pd.DataFrame(ic, index=panel["dates"], columns=panel["names"]).to_csv(out / "altmodels_signal_ic.csv")
    summary["scorecard_signals"] = len(score_tab)
    return summary
