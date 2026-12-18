"""More strategies not covered by strategies.py: calendar and flow effects on the S&P 500, crypto
trend, and the stock-level "lottery" (MAX) effect.

Every rule has fixed parameters taken from the literature (nothing is fitted here), and each is
judged on two periods separately, 2006-2014 and 2015-2026 (crypto: 2016-2020 and 2021-2026), net of
costs (ETFs 1 bp per unit traded, crypto 10 bp, stocks the usual per-stock cost panel). These books
trade rarely, so costs barely move them (the sheet book itself trades at 0 bp).

S&P 500 (SPY), positions known in advance unless noted:

  spy_pre_fomc          long on FOMC announcement days (Lucca-Moench 2015 pre-FOMC drift);
                        dates read from federalreserve.gov
  spy_pre_holiday       long on the last trading day before an exchange holiday
  spy_opex_week         long in the week of the monthly options expiry (third Friday)
  spy_halloween         long November-April, flat May-October ("sell in May")
  stock_bond_month_end  pension rebalancing (Harvey-Mazzoleni-Melone 2025): when stocks beat bonds
                        month-to-date by the close 6 trading days before month end, short SPY / long
                        TLT for the last 5 trading days (and the reverse when bonds beat stocks)

Crypto (7-day calendar, Sharpe annualised with 365 days):

  btc_buy_hold, btc_trend_20, btc_trend_50, eth_trend_20   long when yesterday's close is above its
                        N-day average, else flat
  btc_weekend           long over Saturday and Sunday only

Stocks (the research universe):

  max_effect            Bali-Cakici-Whitelaw 2011: long the quintile with the lowest maximum daily
                        return over the past month, short the highest; rebalanced monthly
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..utils import LOG
from .strategies import ETF_COST, SPLIT, _month_ends, _quintile_ls

CRYPTO_COST = 10e-4
CRYPTO_SPLIT = "2021-01-01"
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}


# --- dates -----------------------------------------------------------------------------------------
def _get(url: str) -> str:
    import requests

    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (qtrade research)"})
    r.raise_for_status()
    return r.text


def parse_fomc_historical(html: str) -> list[pd.Timestamp]:
    """Statement days from a federalreserve.gov fomchistoricalYYYY page ("January 30-31 Meeting - 2007");
    conference calls and unscheduled meetings are left out."""
    out = []
    pat = r"([A-Z][a-z]+)\s+(\d{1,2})(?:\s*-\s*(?:([A-Z][a-z]+)\s+)?(\d{1,2}))?\s+Meeting\s*-\s*(\d{4})"
    for m1, d1, m2, d2, y in re.findall(pat, html):
        month = MONTHS.get((m2 or m1).lower())
        if month:
            out.append(pd.Timestamp(int(y), month, int(d2 or d1)))
    return sorted(set(out))


def parse_fomc_calendar(html: str) -> list[pd.Timestamp]:
    """Statement days from the current calendar page (one panel per year; months like "Jan/Feb")."""
    out = []
    parts = re.split(r"(\d{4}) FOMC Meetings", html)
    for year, body in zip(parts[1::2], parts[2::2]):
        for mon, day in re.findall(r"fomc-meeting__month[^>]*>\s*<strong>([A-Za-z/]+)</strong>.*?"
                                   r"fomc-meeting__date[^>]*>\s*([^<]+)<", body, re.S):
            if "unscheduled" in day.lower():
                continue
            nums = re.findall(r"\d{1,2}", day)
            key = mon.split("/")[-1].lower()
            month = next((v for k, v in MONTHS.items() if k.startswith(key[:3])), None)
            if month and nums:
                out.append(pd.Timestamp(int(year), month, int(nums[-1])))
    return sorted(set(out))


def fomc_dates(first_year: int = 2005) -> list[pd.Timestamp]:
    dates = set()
    try:
        dates |= set(parse_fomc_calendar(_get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")))
    except Exception as exc:
        LOG.warning("FOMC calendar page unavailable: %s", exc)
    for y in range(first_year, pd.Timestamp.today().year):
        if sum(d.year == y for d in dates) >= 8:
            continue
        try:
            dates |= set(parse_fomc_historical(_get(
                f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm")))
        except Exception as exc:
            LOG.warning("FOMC %d unavailable: %s", y, exc)
    return sorted(d for d in dates if d <= pd.Timestamp.today())


def pre_holiday(idx: pd.DatetimeIndex) -> pd.Series:
    """Trading days followed by a weekday with no trading (the next session is more than one business day away)."""
    d = idx.values.astype("datetime64[D]")
    gap = np.busday_count(d[:-1], d[1:])
    flag = np.append(gap > 1, False)
    return pd.Series(flag, index=idx)


def opex_week(idx: pd.DatetimeIndex) -> pd.Series:
    """Days in the Monday-Friday week holding the month's third Friday."""
    first = idx.to_period("M").to_timestamp()
    third_fri = first + pd.to_timedelta((4 - first.weekday) % 7 + 14, unit="D")
    monday = third_fri - pd.Timedelta(days=4)
    return pd.Series((idx >= monday) & (idx <= third_fri), index=idx)


# --- strategies ------------------------------------------------------------------------------------
def _hold(pos: pd.Series, r: pd.Series, cost: float) -> pd.Series:
    """``pos`` is the position held over day t (known by the close of t-1)."""
    pos = pos.astype(float).reindex(r.index).fillna(0.0)
    return (pos * r.fillna(0) - pos.diff().abs().fillna(0) * cost).fillna(0.0)


def spy_strategies(close: pd.DataFrame, fomc: list[pd.Timestamp]) -> dict[str, pd.Series]:
    spy = close["SPY"].dropna()
    r = spy.pct_change(fill_method=None)
    idx = r.index
    out = {"spy_buy_hold": r.fillna(0)}
    if fomc:
        out["spy_pre_fomc"] = _hold(pd.Series(idx.isin(pd.DatetimeIndex(fomc)), index=idx), r, ETF_COST)
    out["spy_pre_holiday"] = _hold(pre_holiday(idx), r, ETF_COST)
    out["spy_opex_week"] = _hold(opex_week(idx), r, ETF_COST)
    out["spy_halloween"] = _hold(pd.Series(idx.month.isin([11, 12, 1, 2, 3, 4]), index=idx), r, ETF_COST)
    if "TLT" in close:
        out["stock_bond_month_end"] = month_end_rebalance(close["SPY"], close["TLT"])
    return out


def month_end_rebalance(spy: pd.Series, tlt: pd.Series, last: int = 5) -> pd.Series:
    px = pd.concat([spy, tlt], axis=1, keys=["s", "b"]).dropna()
    r = px.pct_change(fill_method=None)
    idx = px.index
    ym = pd.Series(idx.year * 12 + idx.month, index=idx)
    from_end = ym.groupby(ym).cumcount(ascending=False)            # 0 on the month's last day
    month_start = px.groupby(ym).transform("first")
    mtd = px / month_start - 1
    spread = (mtd["s"] - mtd["b"]).where(from_end == last)          # measured at the close, 6 days before month end
    sign = -np.sign(spread).groupby(ym).transform("max").fillna(0)  # one decision per month
    pos = sign.where(from_end < last, 0.0)                          # held over the last 5 days
    pnl = pos * (r["s"] - r["b"]).fillna(0) / 2
    trade = pos.diff().abs().fillna(0)
    return (pnl - trade * ETF_COST).reindex(spy.index).fillna(0.0)


def crypto_strategies(close: pd.DataFrame) -> dict[str, pd.Series]:
    out = {}
    for sym, tag in (("BTC-USD", "btc"), ("ETH-USD", "eth")):
        if sym not in close:
            continue
        px = close[sym].dropna()
        r = px.pct_change(fill_method=None)
        if tag == "btc":
            out["btc_buy_hold"] = r.fillna(0)
            out["btc_weekend"] = _hold(pd.Series(px.index.dayofweek >= 5, index=px.index), r, CRYPTO_COST)
        for n in ((20, 50) if tag == "btc" else (20,)):
            above = (px > px.rolling(n).mean()).astype(float).shift(1).fillna(0.0)
            out[f"{tag}_trend_{n}"] = _hold(above, r, CRYPTO_COST)
    return out


def max_effect(md, ctx) -> pd.Series:
    from .edge import cost_panel

    ret = md.close.pct_change(fill_method=None)
    sig = -ret.rolling(21, min_periods=15).max()                    # low lottery-ness = long
    w = _quintile_ls(sig, ctx.tradable, _month_ends(md.dates))
    o = md.open
    r1 = (o.shift(-2) / o.shift(-1) - 1).clip(-0.5, 0.5).fillna(0)
    cost = cost_panel(ctx)
    return ((w * r1).sum(axis=1) - (w.diff().abs() * cost).sum(axis=1)).shift(1).fillna(0)


# --- statistics ------------------------------------------------------------------------------------
def stats(r: pd.Series, split: str, start: str, days: int) -> dict:
    out = {}
    for tag, m in (("1st", (r.index >= start) & (r.index < split)), ("2nd", r.index >= split)):
        x = r[m]
        out[f"sharpe_{tag}"] = x.mean() / x.std() * np.sqrt(days) if x.std() > 0 else np.nan
        out[f"ret_{tag}"] = x.mean() * days
        eq = (1 + x).cumprod()
        out[f"max_dd_{tag}"] = (eq / eq.cummax() - 1).min() if len(x) else np.nan
        out[f"days_in_{tag}"] = int((x != 0).sum())
    return out


def run(md, ctx, out: Path, cfg) -> dict:
    from ..data.loader import download_prices

    strat, crypto = {}, {}
    try:
        etf = download_prices(["SPY", "TLT"], start="2003-01-01").close
        fomc = fomc_dates()
        LOG.info("FOMC statement days: %d (%s to %s)", len(fomc), fomc[0] if fomc else "-", fomc[-1] if fomc else "-")
        strat |= spy_strategies(etf, fomc)
    except Exception as exc:
        LOG.exception("SPY strategies failed: %s", exc)
        fomc = []
    try:
        cx = download_prices(["BTC-USD", "ETH-USD"], start="2014-09-01").close
        crypto = crypto_strategies(cx)
    except Exception as exc:
        LOG.exception("crypto strategies failed: %s", exc)
    try:
        strat["max_effect"] = max_effect(md, ctx)
    except Exception as exc:
        LOG.exception("MAX effect failed: %s", exc)

    rows = []
    for k, v in strat.items():
        rows.append({"strategy": k, **stats(v.loc["2006-01-01":], SPLIT, "2006-01-01", 252),
                     "corr_with_spy": v.corr(strat["spy_buy_hold"]) if "spy_buy_hold" in strat else np.nan})
    for k, v in crypto.items():
        rows.append({"strategy": k, **stats(v.loc["2016-01-01":], CRYPTO_SPLIT, "2016-01-01", 365),
                     "corr_with_spy": np.nan})
    tab = pd.DataFrame(rows).set_index("strategy")
    tab.to_csv(out / "more_strategies.csv")

    # a calendar sleeve: the SPY calendar/flow books that cleared Sharpe 0.3 on 2006-2014, equal risk
    cal = [k for k in ("spy_pre_fomc", "spy_pre_holiday", "spy_opex_week", "spy_halloween", "stock_bond_month_end")
           if k in strat and tab.loc[k, "sharpe_1st"] > 0.3]
    sleeve = None
    if cal:
        R = pd.DataFrame({k: strat[k] for k in cal}).loc["2006-01-01":]
        vol1 = R.loc[:SPLIT].std()
        sleeve = (R / vol1).mean(axis=1)
        sleeve = sleeve * (0.10 / (sleeve.loc[:SPLIT].std() * np.sqrt(252)))
        tab_sleeve = pd.DataFrame([{"portfolio": f"calendar sleeve ({', '.join(cal)})",
                                    **stats(sleeve, SPLIT, "2006-01-01", 252),
                                    "corr_with_spy": sleeve.corr(strat["spy_buy_hold"])}])
    else:
        tab_sleeve = pd.DataFrame()

    lines = ["## More strategies: calendar and flow effects, crypto trend, the MAX effect", "",
             "Fixed rules from the literature, nothing fitted. Net of costs (SPY 1 bp, crypto 10 bp per unit traded, "
             "stocks the per-stock cost panel). Periods: 2006-2014 / 2015-2026; crypto 2016-2020 / 2021-2026. "
             "`days_in` = days with a position.", "",
             f"FOMC statement days found: {len(fomc)}.", "",
             tab.round(3).to_markdown(), ""]
    if not tab_sleeve.empty:
        lines += ["### A calendar sleeve (books chosen on 2006-2014, equal risk, 10% vol)", "",
                  tab_sleeve.round(3).to_markdown(index=False), ""]
    (out / "more_strategies.md").write_text("\n".join(lines) + "\n")
    return {"strategies": list(tab.index), "sleeve": cal}
