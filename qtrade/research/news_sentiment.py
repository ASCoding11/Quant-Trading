"""News sentiment vs the stock's past performance (research task "sentiment").

Does a stock's news tell us where it goes next, and does that depend on how the stock had been
doing? Every Benzinga article (headline + summary, Alpaca's news feed, 2015 on) tagging at most
three stocks gets a sentiment score: the word-list tone of ``alt_signals`` plus signed headline
events (beats / misses, upgrades / downgrades, guidance, buybacks, lawsuits, ...). Each stock and
trading day d gets the mean score of the articles published since the previous day's 9:25 and
before 9:25 New York on d - what a trader knows before the opening auction - and is traded from
d's official open:

* targets: open-to-close on d (``intraday``) and open on d to the close five sessions later
  (``hold_5d``), relative to the average stock;
* past performance, known at the open: yesterday's move (close d-2 -> d-1) and the past month's
  (close d-22 -> d-1), both relative to the average stock, split into terciles across the stocks;
* cells: sentiment (positive / negative) x past tercile (loser / middle / winner), for each of
  the two past windows. A cell's daily return is the mean over its names; t-stats are over days.

Directions are fixed on 2016-2021 (|t| >= 2) and judged on 2022-2026 at 0 bp and after
``COST_BP`` per round trip (official auctions). The cells that pass are written to
``sentiment_rules.json`` for the $0 sentiment tracker (``qtrade.intraday.sentiment_sheet``).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..utils import LOG

NY = "America/New_York"
TRAIN = ("2016-01-01", "2021-12-31")
TEST = ("2022-01-01", "2026-12-31")
CUTOFF = pd.Timedelta(minutes=5)          # news must be out by 9:25 to trade at the 9:30 open
MAX_TAGGED = 3
COST_BP = 5.0
MIN_T = 2.0
EVENT_SIGN = {
    "upgrade": 1, "pt_raised": 1, "beat": 1, "guidance_up": 1, "buyback": 1, "dividend_up": 1, "insider_buy": 1,
    "record": 1, "new_high": 1, "contract": 1, "partnership": 1,
    "downgrade": -1, "pt_cut": -1, "miss": -1, "guidance_down": -1, "lawsuit": -1, "investigation": -1,
    "offering": -1, "layoffs": -1, "ceo_change": -1, "short_report": -1, "recall": -1, "bankruptcy": -1,
    "new_low": -1,
}
PASTS = {"past_1d": 1, "past_21d": 21}
TERCILES = ["loser", "middle", "winner"]


# --- article scores ------------------------------------------------------------------------------
def _flags():
    from .news_zoo import HEADLINE_FLAGS

    return {k: re.compile(re.sub(r"\((?!\?)", "(?:", HEADLINE_FLAGS[k])) for k in EVENT_SIGN if k in HEADLINE_FLAGS}


def score_text(headline: str, summary: str = "", flags=None) -> float:
    """Tone of headline + summary (-1..1) plus the signed headline events, clipped to -2..2."""
    from .alt_signals import _tone

    flags = flags if flags is not None else _flags()
    h = (headline or "").lower()
    ev = sum(EVENT_SIGN[k] for k, rx in flags.items() if rx.search(h))
    return float(np.clip(_tone(f"{headline} {summary}") + ev, -2, 2))


def article_scores(news: pd.DataFrame) -> pd.DataFrame:
    """One row per (article, tagged ticker): created_at, ticker, score; roundups (> MAX_TAGGED tags) dropped."""
    flags = _flags()
    x = news[["created_at", "headline", "summary", "symbols"]].copy()
    x["ticker"] = x["symbols"].fillna("").str.split(",")
    x = x[x["ticker"].str.len().between(1, MAX_TAGGED)]
    from .alt_signals import _tone

    h = x["headline"].fillna("").astype(str)
    ev = sum(EVENT_SIGN[k] * h.str.lower().str.contains(rx, regex=True).astype(int) for k, rx in flags.items())
    tone = (h + " " + x["summary"].fillna("").astype(str)).map(_tone)
    x["score"] = (tone + ev).clip(-2, 2)
    x = x.explode("ticker")
    return x[x["ticker"] != ""][["created_at", "ticker", "score"]].reset_index(drop=True)


def entry_positions(created_at: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """Position in ``dates`` of the first session that an article out by 9:25 can be traded at."""
    from .news_zoo import entry_of_times

    return entry_of_times(pd.to_datetime(created_at, utc=True) + CUTOFF, dates)


def sentiment_panel(scores: pd.DataFrame, dates: pd.DatetimeIndex, tickers) -> pd.DataFrame:
    """Mean article score per (entry session, ticker); NaN where the stock had no news."""
    pos = entry_positions(scores["created_at"], dates)
    ok = (pos < len(dates)) & scores["ticker"].isin(set(tickers)).to_numpy()
    x = scores[ok].assign(day=dates[pos[ok]])
    m = x.groupby(["day", "ticker"])["score"].mean().unstack()
    return m.reindex(index=dates, columns=list(tickers))


# --- past performance and targets ----------------------------------------------------------------
def _rel(df: pd.DataFrame) -> pd.DataFrame:
    df = df.clip(-0.5, 0.5)
    return df.sub(df.mean(axis=1), axis=0)


def past_moves(close: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Known at day d's open: the move up to d-1's close, relative to the average stock."""
    return {k: _rel(close.shift(1) / close.shift(1 + n) - 1) for k, n in PASTS.items()}


def terciles(past: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    """0 / 1 / 2 = loser / middle / winner across the tradable stocks each day (NaN elsewhere)."""
    r = past.where(mask).rank(axis=1, pct=True)
    return np.floor(r.clip(upper=0.999999) * 3)


def targets(open_: pd.DataFrame, close: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {"intraday": _rel(close / open_ - 1), "hold_5d": _rel(close.shift(-4) / open_ - 1)}


# --- cells and the strategy ----------------------------------------------------------------------
def _t(x: pd.Series, horizon: int) -> float:
    x = x.dropna()
    if len(x) < 30 or x.std() == 0:
        return np.nan
    if horizon > 1:                                    # overlapping holds: thin to every horizon-th day
        x = x.iloc[::horizon]
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x)))


def _period(s: pd.Series, period) -> pd.Series:
    if s.empty:
        return s
    return s[(s.index >= pd.Timestamp(period[0])) & (s.index <= pd.Timestamp(period[1]))]


def cell_daily(sent, terc, target) -> dict[tuple[str, str], pd.Series]:
    """(sentiment, past tercile) -> the cell's mean relative return per day."""
    out = {}
    for sname, smask in (("positive", sent > 0), ("negative", sent < 0)):
        for k, tname in enumerate(TERCILES):
            m = smask & (terc == k)
            out[(sname, tname)] = target.where(m).mean(axis=1)
    return out


def scan(sent, pasts_t, tg, horizons) -> pd.DataFrame:
    rows = []
    for pname, terc in pasts_t.items():
        n_names = {}
        for tname, target in tg.items():
            for (sname, cname), d in cell_daily(sent, terc, target).items():
                key = (sname, cname)
                if key not in n_names:
                    m = ((sent > 0) if sname == "positive" else (sent < 0)) & (terc == TERCILES.index(cname))
                    n_names[key] = m.sum(axis=1)
                tr, te = _period(d, TRAIN), _period(d, TEST)
                h = horizons[tname]
                rows.append({"past": pname, "past_tercile": cname, "sentiment": sname, "target": tname,
                             "names_per_day": round(float(_period(n_names[key], TEST).mean()), 2),
                             "days_train": int(tr.notna().sum()), "days_test": int(te.notna().sum()),
                             "bp_train": 1e4 * tr.mean(), "t_train": _t(tr, h),
                             "bp_test": 1e4 * te.mean(), "t_test": _t(te, h)})
    return pd.DataFrame(rows)


def rules_from(cells: pd.DataFrame) -> list[dict]:
    """Cells with |t_train| >= MIN_T; direction = the training sign (the test years don't choose)."""
    out = []
    for _, r in cells.iterrows():
        if np.isfinite(r["t_train"]) and abs(r["t_train"]) >= MIN_T:
            out.append({"past": r["past"], "past_tercile": r["past_tercile"], "sentiment": r["sentiment"],
                        "target": r["target"], "direction": int(np.sign(r["bp_train"])),
                        "bp_train": round(float(r["bp_train"]), 2), "t_train": round(float(r["t_train"]), 2),
                        "bp_test": round(float(r["bp_test"]), 2),
                        "t_test": None if not np.isfinite(r["t_test"]) else round(float(r["t_test"]), 2)})
    return out


def strategy(rules: list[dict], sent, pasts_t, tg, target: str) -> pd.Series:
    """Daily return of the book trading every rule for ``target``: equal weight per (name, rule) leg."""
    num, den = None, None
    for r in (r for r in rules if r["target"] == target):
        smask = (sent > 0) if r["sentiment"] == "positive" else (sent < 0)
        m = smask & (pasts_t[r["past"]] == TERCILES.index(r["past_tercile"]))
        x = (r["direction"] * tg[target]).where(m)
        num = x.fillna(0).sum(axis=1) if num is None else num + x.fillna(0).sum(axis=1)
        den = m.sum(axis=1) if den is None else den + m.sum(axis=1)
    if num is None:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    return (num / den.replace(0, np.nan)).dropna()


def perf(d: pd.Series, horizon: int, cost_bp: float = 0.0) -> dict:
    d = d - cost_bp / 1e4 / horizon            # a 5-day hold pays one round trip per five days
    if len(d) < 30:
        return {"days": len(d), "bp_day": np.nan, "sharpe": np.nan}
    return {"days": len(d), "bp_day": round(1e4 * d.mean(), 2),
            "sharpe": round(float(d.mean() / d.std(ddof=1) * np.sqrt(252 / horizon)), 2)}


# --- the task ------------------------------------------------------------------------------------
def run(md, ctx, out: Path, cfg) -> dict:
    from ..data.news import load_news

    npath = Path(cfg.data.cache_dir) / "news"
    if not any(npath.glob("news_*.parquet")):
        LOG.warning("sentiment: no news data")
        return {"skipped": "no news data"}
    news = load_news(npath)
    LOG.info("sentiment: %d articles", len(news))
    dates, tickers = md.dates, list(md.tickers)
    sc = article_scores(news)
    sent = sentiment_panel(sc, dates, tickers)
    mask = ctx.tradable.reindex(index=dates, columns=tickers).fillna(False).astype(bool)
    sent = sent.where(mask)
    LOG.info("sentiment: %d stock-days with news (%.1f per day)", int(sent.notna().sum().sum()),
             float(sent.notna().sum(axis=1).mean()))
    pasts_t = {k: terciles(v, mask) for k, v in past_moves(md.close).items()}
    tg = targets(md.open, md.close)
    horizons = {"intraday": 1, "hold_5d": 5}
    cells = scan(sent, pasts_t, tg, horizons)
    cells.to_csv(out / "sentiment_cells.csv", index=False)
    rules = rules_from(cells)
    books = []
    for target, h in horizons.items():
        d = strategy(rules, sent, pasts_t, tg, target)
        for label, period in (("train", TRAIN), ("test", TEST)):
            x = _period(d, period)
            books.append({"target": target, "period": label, "rules": sum(r["target"] == target for r in rules),
                          **{f"{k}_0bp": v for k, v in perf(x, h).items()},
                          **{f"{k}_{COST_BP:g}bp": v for k, v in perf(x, h, COST_BP).items() if k != "days"}})
        # the plain baseline: every stock with news, long positive / short negative, no past split
        base = (np.sign(sent) * tg[target]).where(sent != 0).mean(axis=1).dropna()
        for label, period in (("train", TRAIN), ("test", TEST)):
            books.append({"target": target, "period": f"{label} (sentiment only)", "rules": 0,
                          **{f"{k}_0bp": v for k, v in perf(_period(base, period), h).items()},
                          **{f"{k}_{COST_BP:g}bp": v for k, v in perf(_period(base, period), h, COST_BP).items()
                             if k != "days"}})
    books = pd.DataFrame(books)
    books.to_csv(out / "sentiment_books.csv", index=False)
    live = [r for r in rules if r["t_test"] is not None and np.sign(r["t_test"]) == r["direction"]]
    (out / "sentiment_rules.json").write_text(json.dumps(
        {"made": f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d}", "train": TRAIN, "test": TEST, "cutoff": "09:25 New York",
         "max_tagged": MAX_TAGGED, "rules": rules, "rules_holding_up_in_test": len(live)}, indent=1))
    return report(cells, books, rules, out)


def report(cells: pd.DataFrame, books: pd.DataFrame, rules: list[dict], out: Path) -> dict:
    show = cells.copy()
    for c in ("bp_train", "t_train", "bp_test", "t_test"):
        show[c] = show[c].round(2)
    lines = ["## News sentiment vs the stock's past performance", "",
             "Benzinga articles (headline + summary, at most 3 tagged stocks) scored by word-list tone plus signed "
             "headline events; each stock-day's score uses only news out by 9:25 New York, traded from the official "
             "open. Returns are relative to the average stock. Directions fixed on 2016-2021 (|t| >= 2), judged "
             f"on 2022-2026; book costs {COST_BP:g} bp per round trip.", "",
             "### The books", "", books.to_markdown(index=False), "",
             "### Cells: sentiment x past performance", "",
             show.sort_values(["target", "past", "sentiment", "past_tercile"]).to_markdown(index=False), "",
             f"{len(rules)} cells pass on the training years; "
             f"{sum(1 for r in rules if r['t_test'] is not None and np.sign(r['t_test']) == r['direction'])} keep "
             "their sign on the test years."]
    (out / "sentiment.md").write_text("\n".join(lines))
    return {"rules": len(rules), "books": books.to_dict("records")}
