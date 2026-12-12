"""Alternative-data signals. Positive values mean "expected to outperform".

Each signal names the sources it needs; ``compute_alt`` skips it when a source
has not been downloaded. The literature each one comes from is in
``docs/ALTDATA.md``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .base import Source, alt_signal, covered, event_panel, register_source, window_sum

ONE_YEAR = 252


# =============================================================================
# SEC insider transactions, split into routine and opportunistic traders
# =============================================================================
def _fetch_insider(root, tickers=None, budget_min: float = 90, refresh: bool = False, client=None) -> dict:
    from ..data.public import load_insider

    df = load_insider(root, budget_min=budget_min)
    return {"transactions": len(df)}


def _load_insider(root) -> pd.DataFrame:
    """Only what is cached (no downloading while computing signals)."""
    files = sorted((Path(root) / "public" / "insider").glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    return classify_insiders(df.assign(available=df["filed"]))


def classify_insiders(df: pd.DataFrame) -> pd.DataFrame:
    """Cohen, Malloy & Pomorski (2012): an insider whose trades fall in the same calendar
    month in each of the three previous years is *routine*; one who traded in each of
    those years but not on that pattern is *opportunistic*; anyone with less history is
    unclassified. Uses filing month as the trade month."""
    d = df.copy()
    d["year"] = d["filed"].dt.year
    d["month"] = d["filed"].dt.month
    years = set(zip(d["insider"], d["year"]))
    months = set(zip(d["insider"], d["year"], d["month"]))
    ins, y, m = d["insider"].to_numpy(), d["year"].to_numpy(), d["month"].to_numpy()
    hist = np.array([all((i, yy - k) in years for k in (1, 2, 3)) for i, yy in zip(ins, y)], dtype=bool)
    routine = np.array([all((i, yy - k, mm) in months for k in (1, 2, 3)) for i, yy, mm in zip(ins, y, m)],
                       dtype=bool)
    d["kind"] = np.where(~hist, "unclassified", np.where(routine, "routine", "opportunistic"))
    return d.drop(columns=["year", "month"])


register_source(Source(
    name="sec_insider",
    description="Open-market insider buys and sells (Forms 3/4/5 data sets), with each trade "
                "classified routine / opportunistic",
    history="2006 on", cost="free (SEC quarterly data sets; shared cache with qtrade.data.public)",
    fetch=_fetch_insider, load=_load_insider))


def _insider_net(md, ctx, data, kind: str, window: int = 63):
    e = data["sec_insider"]
    e = e[e["kind"] == kind]
    if e.empty:
        return None
    net = window_sum(e, md.dates, md.tickers, window, value="value")
    return (net / (ctx.adv * window)).where(covered(data["sec_insider"], md.dates, md.tickers))


@alt_signal("sec_insider", "insider", "Net open-market buying by opportunistic insiders over 3 months, "
                                      "scaled by dollar volume")
def insider_opportunistic(md, ctx, data):
    return _insider_net(md, ctx, data, "opportunistic")


@alt_signal("sec_insider", "insider", "Same, for routine insiders: a placebo that should show no edge")
def insider_routine_placebo(md, ctx, data):
    return _insider_net(md, ctx, data, "routine")


# =============================================================================
# SEC filing index: what kind of filings a company makes, and 8-K item codes
# =============================================================================
def _forms(data, forms: set[str]) -> pd.DataFrame:
    e = data["sec_filings"]
    return e[e["form"].isin(forms)]


def _items(data, codes: list[str]) -> pd.DataFrame:
    e = data["sec_filings"]
    e = e[e["form"].str.startswith("8-K")]
    pat = "|".join(rf"(?:^|,)\s*{c.replace('.', r'[.]')}\s*(?:,|$)" for c in codes)
    return e[e["items"].str.contains(pat, regex=True, na=False)]


def _count(md, data, events, window):
    cov = covered(data["sec_filings"], md.dates, md.tickers)
    return window_sum(events, md.dates, md.tickers, window).where(cov)


@alt_signal("sec_filings", "sec events", "Minus late-filing notices (NT 10-K / NT 10-Q) in the last 6 months")
def late_filing_notice(md, ctx, data):
    return -_count(md, data, _forms(data, {"NT 10-K", "NT 10-Q", "NT 10-K/A", "NT 10-Q/A"}), 126)


@alt_signal("sec_filings", "sec events", "Minus log(1 + equity registration/prospectus filings in the last year): "
                                         "issuers underperform")
def equity_issuance(md, ctx, data):
    ev = _forms(data, {"S-1", "S-1/A", "S-3", "S-3ASR", "S-3/A", "424B4"})
    return -np.log1p(_count(md, data, ev, ONE_YEAR))


@alt_signal("sec_filings", "sec events", "New activist stake (Schedule 13D, not amendments) in the last 6 months")
def activist_13d(md, ctx, data):
    ev = _forms(data, {"SC 13D", "SCHEDULE 13D"})
    return (_count(md, data, ev, 126) > 0).astype(float).where(covered(data["sec_filings"], md.dates, md.tickers))


@alt_signal("sec_filings", "sec events", "Minus 8-K item 5.02 (officer or director departures and appointments) in the last 3 months")
def exec_departure(md, ctx, data):
    return -_count(md, data, _items(data, ["5.02"]), 63)


@alt_signal("sec_filings", "sec events", "Minus 8-K item 4.02 (past financials can no longer be relied on) "
                                         "or 4.01 (auditor change) in the last year")
def accounting_red_flag(md, ctx, data):
    return -_count(md, data, _items(data, ["4.02", "4.01"]), ONE_YEAR)


@alt_signal("sec_filings", "sec events", "Minus 8-K items 3.01 (delisting notice) or 1.03 (bankruptcy) in the last year")
def distress_8k(md, ctx, data):
    return -_count(md, data, _items(data, ["3.01", "1.03"]), ONE_YEAR)


@alt_signal("sec_filings", "sec events", "Minus SEC staff comment letters (form UPLOAD) made public in the last year: "
                                         "the SEC questioned the company's disclosures")
def sec_comment_letters(md, ctx, data):
    return -_count(md, data, _forms(data, {"UPLOAD"}), ONE_YEAR)


@alt_signal("sec_filings", "sec events", "Minus abnormal 8-K count: last month vs the monthly average of the prior year")
def abnormal_8k(md, ctx, data):
    ev = data["sec_filings"]
    ev = ev[ev["form"] == "8-K"]
    c = window_sum(ev, md.dates, md.tickers, 21)
    base = window_sum(ev, md.dates, md.tickers, ONE_YEAR).shift(21) / 12
    return -(np.log1p(c) - np.log1p(base)).where(covered(data["sec_filings"], md.dates, md.tickers))


# =============================================================================
# filing text: "Lazy Prices"
# =============================================================================
def _vs_recent(e: pd.DataFrame, col: str) -> pd.Series:
    """Value minus the average of the same form type over the previous 365 days of filings
    (10-Qs are naturally more similar than 10-Ks; uses only filings already public)."""
    out = pd.Series(np.nan, index=e.index)
    for _, g in e.dropna(subset=[col, "available"]).groupby("form"):
        g = g.sort_values("available")
        s = pd.Series(g[col].to_numpy(), index=pd.DatetimeIndex(g["available"]))
        base = s.rolling("365D", closed="left", min_periods=20).mean()
        out.loc[g.index] = s.to_numpy() - base.to_numpy()
    return out


def _text_panel(md, data, col, sign=1.0):
    e = data["filing_text"].copy()
    if col not in e or e[col].notna().sum() == 0:
        return None
    e["adj"] = sign * _vs_recent(e, col)
    return event_panel(e.dropna(subset=["adj"]), md.dates, md.tickers, "adj", hold=ONE_YEAR)


@alt_signal("filing_text", "filing text", "Lazy Prices: similarity of the latest 10-K/10-Q to the same filing a "
                                          "year earlier (unchanged filings outperform)")
def lazy_prices(md, ctx, data):
    return _text_panel(md, data, "sim_cos")


@alt_signal("filing_text", "filing text", "Lazy Prices, Jaccard (word-set) similarity")
def lazy_prices_jaccard(md, ctx, data):
    return _text_panel(md, data, "sim_jac")


@alt_signal("filing_text", "filing text", "Similarity of the Risk Factors section to a year earlier")
def risk_factor_stability(md, ctx, data):
    return _text_panel(md, data, "risk_sim")


@alt_signal("filing_text", "filing text", "Minus the log change in filing length vs a year earlier")
def filing_bloat(md, ctx, data):
    return _text_panel(md, data, "log_len_change", sign=-1.0)
