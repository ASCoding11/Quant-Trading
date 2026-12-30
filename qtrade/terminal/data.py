"""Pack daily prices and point-in-time fundamental signals into one JSON file for the terminal.

Each ticker is a base64 string of little-endian int16 daily log-price changes in basis points,
quantised cumulatively so rounding never drifts. Prices are split- and dividend-adjusted closes.

Each fundamental signal is a base64 int8 matrix (snapshots x stocks) of percentile
ranks from -100 (worst) to 100 (best), with -128 for "no data". They come from SEC filings and are
used from the trading day after filing. Higher always means the literature expects a higher return.
Slow signals are stored every 4th grid day (counted back from the last), events on every one.
``liq`` ranks stocks by dollar volume as known on each day, so the page can trade only names that
were liquid *then* instead of names that are liquid now.

    python -m qtrade.terminal.data --out reports/terminal/prices.json
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..utils import LOG

UNIVERSE = Path("config/terminal_universe.csv")
START = "2012-01-01"
GRID = 5            # trading days between fundamental snapshots, counted back from the last day
SLOW = 4            # grid steps between snapshots of slow signals
EVENTS = {"sue", "ear"}
FACTS_URL = "https://github.com/ASCoding11/Quant-Trading/releases/download/public-data/fundamentals.parquet"
SCALE = 1e4


def encode(close: pd.Series) -> dict | None:
    """One ticker -> {s: index of the first price, d: base64 int16 changes}. Gaps are forward-filled."""
    x = close.to_numpy(dtype=float)
    ok = np.isfinite(x) & (x > 0)
    if ok.sum() < 300:
        return None
    first = int(np.argmax(ok))
    lp = np.log(pd.Series(np.where(ok, x, np.nan)).ffill().to_numpy()[first:])
    q = np.round((lp - lp[0]) * SCALE).astype(np.int64)
    d = np.diff(q)
    if len(d) and np.abs(d).max() > 32767:
        return None
    return {"s": first, "d": base64.b64encode(d.astype("<i2").tobytes()).decode()}


def decode(rec: dict) -> np.ndarray:
    """Inverse of :func:`encode`: log price relative to the first day."""
    d = np.frombuffer(base64.b64decode(rec["d"]), dtype="<i2")
    return np.concatenate([[0], np.cumsum(d.astype(np.int64))]) / SCALE


def pack(close: pd.DataFrame, sectors: dict[str, str], raw_close: pd.DataFrame | None = None,
         dollar_volume: pd.Series | None = None, source: str = "Yahoo Finance") -> dict:
    # a ticker whose last price is over a week old is delisted or broken: a live screen must not offer it
    recent = close.iloc[-5:].notna().any()
    out = {}
    for t in close.columns:
        rec = encode(close[t]) if recent[t] else None
        if rec is None:
            LOG.warning("terminal: %s dropped (short, stale or broken history)", t)
            continue
        last = (raw_close if raw_close is not None else close)[t].dropna()
        rec.update(g=sectors.get(t, "Other"), p=round(float(last.iloc[-1]), 4))
        if dollar_volume is not None and np.isfinite(dollar_volume.get(t, np.nan)):
            rec["v"] = round(float(dollar_volume[t]) / 1e6, 1)
        out[t] = rec
    return {"source": source, "asof": str(close.index[-1].date()),
            "dates": [d.strftime("%Y%m%d") for d in close.index], "t": out}


def rank_matrix(x: pd.DataFrame) -> str:
    r = x.rank(axis=1, pct=True)
    n = x.notna().sum(axis=1).clip(lower=1)
    r = ((r - 0.5 / n.to_numpy()[:, None]) * 200 - 100).where(n >= 30, axis=0)   # too few names: no cross-section
    return base64.b64encode(r.round().fillna(-128).astype("int8").to_numpy().tobytes()).decode()


def fundamental_ranks(md, stocks: list[str], facts: pd.DataFrame, dollar_volume: pd.DataFrame) -> dict:
    """Ranks of every fundamental signal on the weekly grid, reusing the research definitions."""
    from ..research.alt_signals import fundamental_signals
    from ..research.ideas import net_buyback, rd_intensity

    ret = md.close.pct_change(fill_method=None)
    ctx = SimpleNamespace(ret=ret, market_ret=ret[stocks].mean(axis=1))
    sig = fundamental_signals(md, ctx, facts)
    sig["net_buyback"], sig["rd_intensity"] = net_buyback(md, ctx, facts), rd_intensity(md, ctx, facts)
    sig["liq"] = dollar_volume.rolling(63, min_periods=40).median()
    n = len(md.dates)
    days = list(range((n - 1) % GRID, n, GRID))
    out = {}
    for k, v in sig.items():
        every = 1 if k in EVENTS else SLOW
        rows = [d for i, d in enumerate(days) if (len(days) - 1 - i) % every == 0]
        out[k] = {"e": every, "d": rank_matrix(v[stocks].iloc[rows].replace([np.inf, -np.inf], np.nan))}
    return {"stocks": stocks, "days": days, "sig": out}


def build(universe: Path = UNIVERSE, start: str = START, facts_path: str | None = None) -> dict:
    from ..data.loader import download_prices, last_completed_session
    from ..data.market import FIELDS, MarketData

    u = pd.read_csv(universe)
    end = last_completed_session()
    md = download_prices(u["ticker"].tolist(), start=start)
    close = md.close.loc[:end]
    raw = md.raw_close.loc[:end] if md.raw_close is not None else None
    vol = (raw * md.raw_volume.loc[:end]).iloc[-63:].median() if raw is not None else None
    sectors = dict(zip(u["ticker"], u["sector"]))
    out = pack(close, sectors, raw, vol)
    stocks = [t for t in out["t"] if sectors.get(t) != "ETF"]
    fields = {f: getattr(md, f).loc[:end] for f in FIELDS}
    md = MarketData(**fields, raw_close=raw, raw_volume=md.raw_volume.loc[:end] if raw is not None else None)
    facts = pd.read_parquet(facts_path or FACTS_URL)
    out["f"] = fundamental_ranks(md, stocks, facts[facts["ticker"].isin(stocks)],
                                 md.dollar_volume[stocks])
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="reports/terminal/prices.json")
    ap.add_argument("--encrypt", metavar="PUBLIC_KEY",
                    help="seal the file for a public repository: price data must not be republished")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    out.write_text(json.dumps(data, separators=(",", ":")))
    print(f"{len(data['t'])} tickers, {len(data['dates'])} days to {data['asof']}, {out.stat().st_size / 1e6:.1f} MB")
    if a.encrypt:
        from ..live.ledger import encrypt
        encrypt(out, a.encrypt)


if __name__ == "__main__":
    main()
