"""Pack daily prices into one compact JSON file for the terminal.

Each ticker is a base64 string of little-endian int16 daily log-price changes in basis points,
quantised cumulatively so rounding never drifts. Prices are split- and dividend-adjusted closes.

    python -m qtrade.terminal.data --out reports/terminal/prices.json
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..utils import LOG

UNIVERSE = Path("config/terminal_universe.csv")
START = "2012-01-01"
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


def build(universe: Path = UNIVERSE, start: str = START) -> dict:
    from ..data.loader import download_prices, last_completed_session

    u = pd.read_csv(universe)
    end = last_completed_session()
    md = download_prices(u["ticker"].tolist(), start=start)
    close = md.close.loc[:end]
    raw = md.raw_close.loc[:end] if md.raw_close is not None else None
    vol = (raw * md.raw_volume.loc[:end]).iloc[-63:].median() if raw is not None else None
    return pack(close, dict(zip(u["ticker"], u["sector"])), raw, vol)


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
