"""Scorecard for slow signals: are they worth anything after costs?

The price-signal bench (``qtrade.research.edge``) rebalances daily, which is
the wrong test for data that changes a few times a year. Here each signal is
judged the way it would be traded:

* **IC** (rank correlation with the next 5, 21 and 63 trading days' open-to-open
  return) in 2006-2014 and 2015-2026, with t-stats corrected for overlap;
* **monthly long-short book**: dollar-neutral, weights proportional to the
  z-score, set at each month's last close, traded at the next open and held a
  month, charged the same spread + slippage as everything else; reports gross
  and net Sharpe and annual turnover per period;
* **coverage**: share of tradable stock-days where the signal has a view;
* **overlap with price signals**: average daily cross-sectional correlation
  with momentum, short-term reversal, size and low volatility. A new edge is
  only useful if it is not one of those in disguise.

The same rules as the rest of the research apply: 2006-2014 chooses, 2015-2026
only checks.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..research.edge import SPLIT, START_1ST, cost_panel
from ..utils import LOG, rank_ic

HORIZONS = [5, 21, 63]
PRICE_SIGNALS = ["mom_12_1", "rev_5d", "size_proxy", "low_vol"]


def _periods(s: pd.Series):
    return (("1st", s[(s.index >= START_1ST) & (s.index < SPLIT)]), ("2nd", s[s.index >= SPLIT]))


def monthly_book(z: pd.DataFrame, r1: pd.DataFrame, cost: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    """Daily gross/net returns and turnover of a monthly-rebalanced, dollar-neutral book."""
    x = z.where(mask)
    x = x.sub(x.mean(axis=1), axis=0)
    w = x.div(x.abs().sum(axis=1), axis=0).fillna(0.0)
    last = pd.Series(w.index, index=w.index).groupby(w.index.to_period("M")).transform("max")
    month_end = (last == w.index).to_numpy()
    held = w[month_end].reindex(w.index).ffill().fillna(0.0)
    dw = held.diff().abs().fillna(held.abs())
    g = (held * r1).sum(axis=1)                       # decided at the close of t, earns open t+1 -> open t+2
    return pd.DataFrame({"gross": g, "net": g - (dw * cost).sum(axis=1), "turnover": dw.sum(axis=1)})


def score_signal(z: pd.DataFrame, fwd: dict, r1, cost, mask, coverage_raw: pd.DataFrame | None = None,
                 price_sigs: dict | None = None) -> dict:
    res = {}
    zz = z.where(mask)
    res["coverage"] = float(((zz != 0) & zz.notna()).sum().sum() / max(mask.sum().sum(), 1))
    for h in HORIZONS:
        ic = pd.Series(rank_ic(zz.to_numpy(), fwd[h]), index=z.index).dropna()
        for name, part in _periods(ic):
            res[f"ic{h}_{name}"] = part.mean() if len(part) else np.nan
            res[f"t{h}_{name}"] = (part.mean() / part.std() * np.sqrt(len(part) / h)
                                   if len(part) > 10 and part.std() > 0 else np.nan)
    book = monthly_book(z, r1, cost, mask)
    for name, part in _periods(book["gross"]):
        b = book.loc[part.index]
        for col in ("gross", "net"):
            sd = b[col].std()
            res[f"{col}_sharpe_{name}"] = b[col].mean() / sd * np.sqrt(252) if sd > 0 else np.nan
        res[f"turnover_yr_{name}"] = b["turnover"].mean() * 252
    for pname, p in (price_sigs or {}).items():
        a, b = zz.to_numpy(), p.where(mask).to_numpy()
        ok = np.isfinite(a) & np.isfinite(b) & (a != 0)
        cors = []
        for i in range(0, len(a), 5):                 # every 5th day is plenty for an average
            k = ok[i]
            if k.sum() > 30:
                cors.append(np.corrcoef(a[i, k], b[i, k])[0, 1])
        res[f"corr_{pname}"] = float(np.nanmean(cors)) if cors else np.nan
    return res


def run(md, ctx, sigs: dict, families: dict, out: Path) -> pd.DataFrame:
    from ..signals import REGISTRY, compute_signals

    out.mkdir(parents=True, exist_ok=True)
    o = md.open
    r1 = (o.shift(-2) / o.shift(-1) - 1).clip(-0.5, 0.5)
    mask = ctx.tradable
    fwd = {h: (o.shift(-(1 + h)) / o.shift(-1) - 1).where(mask).to_numpy() for h in HORIZONS}
    cost = cost_panel(ctx)
    price = compute_signals(ctx, [p for p in PRICE_SIGNALS if p in REGISTRY])
    rows = []
    for name, z in sigs.items():
        rows.append({"signal": name, "family": families.get(name, ""),
                     **score_signal(z, fwd, r1, cost, mask, price_sigs=price)})
        LOG.info("altdata score: %s done", name)
    tab = pd.DataFrame(rows)
    tab.to_csv(out / "altdata_scorecard.csv", index=False)
    write_report(tab, out)
    return tab


def write_report(tab: pd.DataFrame, out: Path) -> None:
    lines = ["# Alternative-data signals", "",
             "Monthly-rebalanced, dollar-neutral books, traded at the next open with spread + slippage. "
             "'1st' = 2006-2014 (chooses), '2nd' = 2015-2026 (checks). IC at 21 and 63 trading days; "
             "t-stats corrected for overlapping returns. Correlations are with existing price signals.", ""]
    if tab.empty:
        lines.append("No alternative data found. Run `python -m qtrade.altdata fetch` first.")
    else:
        cols = ["signal", "family", "coverage", "ic21_1st", "ic21_2nd", "t21_1st", "t21_2nd", "ic63_1st", "ic63_2nd",
                "gross_sharpe_1st", "gross_sharpe_2nd", "net_sharpe_1st", "net_sharpe_2nd", "turnover_yr_2nd"]
        cols += [c for c in tab.columns if c.startswith("corr_")]
        lines.append(tab[[c for c in cols if c in tab]].round(3).to_markdown(index=False))
    (out / "altdata.md").write_text("\n".join(lines) + "\n")
