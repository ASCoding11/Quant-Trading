"""The plumbing every alternative-data source shares.

A **source** downloads one public dataset into ``data/altdata/<name>/`` and
loads it back as an *event table*: one row per thing that became public, with
at least

    ticker      the stock it is about (Yahoo-style, e.g. BRK-B)
    available   when it became public (a timestamp; date-only means "some time that day")

plus whatever columns the source needs (form type, value, text features...).

A **signal** is a function ``(md, ctx, data) -> panel`` that turns one or more
event tables into a (dates x tickers) panel. ``data`` maps source name to its
event table. The panel helpers below do the point-in-time alignment, so a
signal never has to think about look-ahead:

* an event is first usable on the trading day whose close comes after it
  (``usable_day``), the same rule the backtest uses for prices (decide at the
  close, trade at the next open);
* ``event_panel`` holds an event's value for a number of trading days;
* ``window_sum`` adds event values up over a trailing window.

Adding a dataset means writing one ``Source`` and a few ``@alt_signal``
functions; scoring, normalisation and the backtest hook-up come for free (see
``docs/ALTDATA.md``).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from ..utils import LOG

CLOSE_HOUR = 16  # US equities close at 16:00 New York time


@dataclass
class Source:
    name: str
    description: str
    history: str                                  # e.g. "2001 on"
    cost: str                                     # e.g. "free (SEC EDGAR)"
    fetch: Callable[..., dict]                    # fetch(root, tickers, budget_min=..., refresh=...) -> summary
    load: Callable[[Path], pd.DataFrame]          # load(root) -> event table (empty if not downloaded)
    needs: tuple[str, ...] = ()                   # sources that must be fetched first


@dataclass
class AltSignal:
    name: str
    sources: tuple[str, ...]
    family: str
    description: str
    fn: Callable = field(repr=False)


SOURCES: dict[str, Source] = {}
ALT_SIGNALS: dict[str, AltSignal] = {}


def register_source(src: Source) -> Source:
    SOURCES[src.name] = src
    return src


def alt_signal(sources: str | tuple[str, ...], family: str, description: str):
    """Register ``fn(md, ctx, data) -> panel``. Positive should mean "expected to outperform"."""
    srcs = (sources,) if isinstance(sources, str) else tuple(sources)

    def wrap(fn):
        ALT_SIGNALS[fn.__name__] = AltSignal(fn.__name__, srcs, family, description, fn)
        return fn
    return wrap


def source_dir(root: str | Path, name: str) -> Path:
    p = Path(root) / "altdata" / name
    p.mkdir(parents=True, exist_ok=True)
    return p


# -----------------------------------------------------------------------------
# point-in-time alignment
# -----------------------------------------------------------------------------
def usable_day(dates: pd.DatetimeIndex, available: pd.Series) -> pd.Series:
    """Trading day on whose close each event is first known.

    A timestamp with a time of day before 16:00 counts on that day (if it is a
    trading day); at or after 16:00, or on a non-trading day, it counts on the
    next trading day. A bare date (midnight) is treated conservatively as
    "after the close", because the time it came out is unknown.
    """
    ts = pd.to_datetime(available)
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_convert("America/New_York").dt.tz_localize(None)
    day = ts.dt.normalize()
    secs = (ts - day).dt.total_seconds()
    same_day = (secs > 0) & (secs < CLOSE_HOUR * 3600)
    left = dates.searchsorted(day.to_numpy(), side="left")
    right = dates.searchsorted(day.to_numpy(), side="right")
    on_trading_day = (left < len(dates)) & (dates[np.minimum(left, len(dates) - 1)] == day.to_numpy())
    pos = np.where(same_day.to_numpy() & on_trading_day, left, right)
    out = pd.Series(pd.NaT, index=available.index, dtype="datetime64[ns]")
    ok = pos < len(dates)
    out[ok] = dates[pos[ok]]
    return out


def _daily(events: pd.DataFrame, dates, tickers, value: str | None, agg: str) -> pd.DataFrame:
    e = events[events["ticker"].isin(set(tickers))].copy()
    e["_day"] = usable_day(dates, e["available"])
    e = e.dropna(subset=["_day"])
    e["_v"] = 1.0 if value is None else pd.to_numeric(e[value], errors="coerce")
    e = e.dropna(subset=["_v"])
    g = e.groupby(["_day", "ticker"])["_v"]
    d = (g.sum() if agg == "sum" else g.last()).unstack()
    return d.reindex(index=dates, columns=tickers)


def event_panel(events: pd.DataFrame, dates: pd.DatetimeIndex, tickers: list[str], value: str,
                hold: int) -> pd.DataFrame:
    """Each event's ``value`` from its usable day, held ``hold`` trading days or until the next event."""
    d = _daily(events, dates, tickers, value, "last")
    return d.ffill(limit=max(hold - 1, 0))


def window_sum(events: pd.DataFrame, dates: pd.DatetimeIndex, tickers: list[str], window: int,
               value: str | None = None) -> pd.DataFrame:
    """Sum of event values (or event count) over the trailing ``window`` trading days, usable day included."""
    d = _daily(events, dates, tickers, value, "sum").fillna(0.0)
    return d.rolling(window, min_periods=1).sum()


def covered(events: pd.DataFrame, dates: pd.DatetimeIndex, tickers: list[str]) -> pd.DataFrame:
    """True from each stock's first event onward: separates "no event" (a view: nothing happened)
    from "not in the data yet" (no view)."""
    d = _daily(events, dates, tickers, None, "sum")
    return d.notna().cummax()


# -----------------------------------------------------------------------------
# computing signals
# -----------------------------------------------------------------------------
def load_sources(root: str | Path, names) -> dict[str, pd.DataFrame]:
    data = {}
    for n in names:
        try:
            df = SOURCES[n].load(Path(root))
        except Exception as exc:                       # a broken cache should not stop the others
            LOG.warning("altdata: loading %s failed: %s", n, exc)
            df = pd.DataFrame()
        data[n] = df
        LOG.info("altdata: %s has %d events", n, len(df))
    return data


def compute_alt(md, ctx, root: str | Path = "data", names: list[str] | None = None,
                data: dict | None = None, normalize: bool = True) -> tuple[dict, dict]:
    """Every alternative-data signal whose sources are present, as normalised panels
    (z-scored across tradable stocks each day), plus each signal's family."""
    from ..signals import normalize_signal

    names = names or list(ALT_SIGNALS)
    need = sorted({s for n in names for s in ALT_SIGNALS[n].sources})
    data = data if data is not None else load_sources(root, need)
    out, fam = {}, {}
    for n in names:
        spec = ALT_SIGNALS[n]
        if any(data.get(s) is None or data[s].empty for s in spec.sources):
            continue
        try:
            raw = spec.fn(md, ctx, data)
        except Exception as exc:
            LOG.warning("altdata signal %s failed: %s", n, exc)
            continue
        if raw is None:
            continue
        out[n] = normalize_signal(raw, ctx.tradable) if normalize else raw
        fam[n] = f"alt:{spec.family}"
    LOG.info("altdata: computed %d signals", len(out))
    return out, fam


def catalog() -> tuple[pd.DataFrame, pd.DataFrame]:
    src = pd.DataFrame([{"source": s.name, "history": s.history, "cost": s.cost, "needs": ",".join(s.needs),
                         "description": s.description} for s in SOURCES.values()])
    sig = pd.DataFrame([{"signal": s.name, "sources": ",".join(s.sources), "family": s.family,
                         "description": s.description} for s in ALT_SIGNALS.values()])
    return src, sig
