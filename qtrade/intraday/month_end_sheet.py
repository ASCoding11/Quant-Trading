"""Stock / bond month-end tracker: the month-end rebalancing trade, run live in the sheet with $0
allocated - not part of the $10,000 book.

``qtrade.research.more_strategies`` (``stock_bond_month_end``) found that pension and balanced funds
rebalancing at month end push the asset that outperformed during the month down over its last days:
Sharpe 0.53 (2006-14) and 0.71 (2015-26) after costs, max drawdown -6.8%, correlation 0.12 with SPY.
The rule, fixed on that study:

* at the close six trading days before the month's last session, measure SPY's and TLT's returns
  since the month's first close;
* go long the laggard and short the leader, $5,000 each on a hypothetical $10,000 (half the equity
  per leg), filled at that close;
* hold over the month's last five sessions and close at the last session's close.

Each weekday after the close the whole record since the start is rebuilt from Yahoo's daily closes
(dividend-adjusted, so TLT's monthly payouts count) and written to the "Month-end tracker" tab, so a
missed run heals itself on the next one. 0 bp fees, as in the rest of the sheet; nothing is sent to
a broker. The tracker went live mid-month (2026-12-24, five sessions before the year end), so
December is entered late, at the first close it was live for, and holds four sessions.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

from ..utils import LOG

TAB = "Month-end tracker"
BOOK_USD = 10_000.0
START = "2026-12-24"               # first close the tracker was live for
STOCK, BOND = "SPY", "TLT"
LAST = 5                           # sessions held at the month end (entry at the close before them)
CLOSE_AFTER_MIN = 16 * 60 + 30     # before 16:30 New York a bar for today is still forming
LOG_HEADER = ["Date", "Day P&L $", "Day %", "Equity $", "Position", "SPY close", "TLT close", "Note"]


# --- the NYSE calendar (full-day closures; enough to count the sessions left in a month) ----------
def _observed(d: date) -> date:
    return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d


def _nth_weekday(y: int, m: int, wd: int, n: int) -> date:
    d = date(y, m, 1)
    d += timedelta(days=(wd - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(y: int, m: int, wd: int) -> date:
    d = date(y, m + 1, 1) - timedelta(days=1) if m < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return date(y, month, (h + l - 7 * m + 33 * month + 19) % 32)


def nyse_holidays(y: int) -> set[date]:
    out = {_nth_weekday(y, 1, 0, 3), _nth_weekday(y, 2, 0, 3), _easter(y) - timedelta(days=2),
           _last_weekday(y, 5, 0), _observed(date(y, 7, 4)), _nth_weekday(y, 9, 0, 1),
           _nth_weekday(y, 11, 3, 4), _observed(date(y, 12, 25))}
    ny = date(y, 1, 1)
    if ny.weekday() != 5:                      # a Saturday New Year's Day is not made up on the Friday
        out.add(_observed(ny))
    if y >= 2022:
        out.add(_observed(date(y, 6, 19)))
    return out


def sessions(start: date, end: date) -> list[date]:
    hol = nyse_holidays(start.year) | nyse_holidays(end.year)
    out, d = [], start
    while d <= end:
        if d.weekday() < 5 and d not in hol:
            out.append(d)
        d += timedelta(days=1)
    return out


# --- the rule ---------------------------------------------------------------------------------------
def positions(close: pd.DataFrame, today: date, start: str = START) -> pd.Series:
    """+1 = long SPY / short TLT, -1 = long TLT / short SPY, 0 = flat; ``pos[t]`` earns the return from
    the close before ``t`` to the close of ``t``. ``close`` holds SPY and TLT closes up to ``today``; the
    rest of the current month's sessions come from the calendar (so the series runs past ``today``, and
    the entry day is known in advance)."""
    px = close[[STOCK, BOND]].dropna()
    idx = px.index
    month_end = date(today.year + today.month // 12, today.month % 12 + 1, 1) - timedelta(days=1)
    future = [pd.Timestamp(d) for d in sessions(today + timedelta(days=1), month_end)]
    full = idx.append(pd.DatetimeIndex(future))
    ym = pd.Series(full.year * 12 + full.month, index=full)
    from_end = ym.groupby(ym).cumcount(ascending=False)
    mtd = (px / px.groupby(ym.reindex(idx)).transform("first") - 1).reindex(full)
    spread = (mtd[STOCK] - mtd[BOND]).where(from_end == LAST)
    side = -np.sign(spread).groupby(ym).transform("max").fillna(0.0)
    pos = side.where(from_end < LAST, 0.0)
    # entered late: in the start's month nothing is earned up to the start's close (the side still comes
    # from the regular entry close, whose decision only used closes up to then)
    s = pd.Timestamp(start)
    after = full[full > s]
    if len(after):
        pos = pos.where(~((ym == ym[after[0]]) & (full <= s)), 0.0)
    return pos[full >= s]


def book(close: pd.DataFrame, today: date, start: str = START) -> pd.DataFrame:
    """The daily record from ``start``: P&L on half the equity per leg, compounding."""
    px = close[[STOCK, BOND]].dropna()
    full = positions(px, today, start)
    pos = full[full.index.isin(px.index)]
    r = px.pct_change(fill_method=None).reindex(pos.index).fillna(0.0)
    ret = pos * (r[STOCK] - r[BOND]) / 2
    equity = BOOK_USD * (1 + ret).cumprod()
    prev = equity.shift(1).fillna(BOOK_USD)
    rows = []
    for i, t in enumerate(pos.index):
        later = full[full.index > t]
        hold = float(later.iloc[0]) if len(later) else 0.0        # the next session (flat across a month end)
        now = float(pos.iloc[i])
        note = ("entered at this close: " + _label(hold) if hold and not now
                else "closed at the month's last close" if now and not hold else "")
        rows.append({"Date": f"{t:%Y-%m-%d}", "Day P&L $": round(float(equity.iloc[i] - prev.iloc[i]), 2),
                     "Day %": round(100 * float(ret.iloc[i]), 4), "Equity $": round(float(equity.iloc[i]), 2),
                     "Position": _label(hold), "SPY close": round(float(px.loc[t, STOCK]), 2),
                     "TLT close": round(float(px.loc[t, BOND]), 2), "Note": note})
    return pd.DataFrame(rows, columns=LOG_HEADER)


def _label(p: float) -> str:
    return "flat" if not p else f"long {STOCK} / short {BOND}" if p > 0 else f"long {BOND} / short {STOCK}"


def next_entry(today: date) -> date:
    """The close the next month-end trade is entered at (six sessions before a month's last one)."""
    y, m = today.year, today.month
    for _ in range(3):
        end = date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
        s = sessions(date(y, m, 1), end)
        if s[-1 - LAST] > today:
            return s[-1 - LAST]
        y, m = y + m // 12, m % 12 + 1
    raise RuntimeError("no entry day found")


# --- the sheet --------------------------------------------------------------------------------------
class MonthEndSheet:
    def __init__(self, sheet_id: str, creds_json: str):
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_info(
            json.loads(creds_json), scopes=["https://www.googleapis.com/auth/spreadsheets"])
        self.s = AuthorizedSession(creds)
        self.base = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}"
        meta = self.s.get(self.base, params={"fields": "sheets.properties.title"}, timeout=30).json()
        if TAB not in [x["properties"]["title"] for x in meta.get("sheets", [])]:
            self.s.post(f"{self.base}:batchUpdate", json={"requests": [{"addSheet": {"properties": {"title": TAB}}}]},
                        timeout=30).raise_for_status()

    def write(self, status: str, log: pd.DataFrame) -> None:
        title = ("Stock / bond month-end tracker - $0 allocated, NOT part of the $10,000 book. Six sessions before "
                 "each month's end: long the laggard of SPY and TLT month to date, short the leader, $5,000 each on a "
                 "hypothetical $10,000; held to the month's last close. From the more_strategies study "
                 "(stock_bond_month_end: Sharpe 0.53 in 2006-14, 0.71 in 2015-26). Yahoo daily closes, 0 bp fees.")
        self.s.post(f"{self.base}/values:batchClear", json={"ranges": [f"'{TAB}'!A5:H100000"]},
                    timeout=30).raise_for_status()
        data = [{"range": f"'{TAB}'!A1", "values": [[title]]}, {"range": f"'{TAB}'!A3", "values": [[status]]},
                {"range": f"'{TAB}'!A5:H{5 + len(log)}", "values": [LOG_HEADER] + log.astype(object).values.tolist()}]
        self.s.post(f"{self.base}/values:batchUpdate", json={"valueInputOption": "RAW", "data": data},
                    timeout=30).raise_for_status()


def closes(days: int = 70, tries: int = 3, wait_s: float = 20.0) -> pd.DataFrame:
    """Daily closes of both legs. Yahoo sometimes returns one ticker empty, so retry until both are there."""
    import time

    from ..data.loader import download_prices

    start = f"{pd.Timestamp.now() - pd.Timedelta(days=days):%Y-%m-%d}"
    for attempt in range(tries):
        close = download_prices([STOCK, BOND], start=start).close
        missing = [t for t in (STOCK, BOND) if t not in close.columns]
        if not missing:
            return close
        LOG.warning("no closes for %s (attempt %d of %d)", ", ".join(missing), attempt + 1, tries)
        if attempt + 1 < tries:
            time.sleep(wait_s)
    raise RuntimeError(f"no closes for {', '.join(missing)} after {tries} tries")


def status_line(now: pd.Timestamp, log: pd.DataFrame, today: date) -> str:
    last = log.iloc[-1]
    since = float(last["Equity $"]) - BOOK_USD
    pos = last["Position"]
    plan = (f"holding {pos} into the next session" if pos != "flat"
            else f"flat; next entry at the {next_entry(today):%Y-%m-%d} close")
    return (f"Updated {now:%Y-%m-%d %H:%M} New York - {last['Date']}: ${float(last['Day P&L $']):+,.2f}, equity "
            f"${float(last['Equity $']):,.2f} on the hypothetical $10,000 (${since:+,.2f} since the start); {plan}.")


def run(dry_run: bool = False) -> dict:
    now = pd.Timestamp.now(tz="America/New_York")
    today = now.date()
    px = closes()
    px = px[px.index.date <= today]
    if len(px) and px.index[-1].date() == today and now.hour * 60 + now.minute < CLOSE_AFTER_MIN:
        px = px.iloc[:-1]                                      # today's bar is still forming
    if px.empty or px.index[-1] < pd.Timestamp(START):
        return {"skipped": f"no closes since the {START} start yet"}
    log = book(px, px.index[-1].date())
    status = status_line(now, log, px.index[-1].date())
    if not dry_run:
        MonthEndSheet(os.environ["HFT_SHEET_ID"], os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]).write(status, log)
    LOG.info("Month-end tracker: %s", status)
    return {"day": log.iloc[-1]["Date"], "pnl": float(log.iloc[-1]["Day P&L $"]),
            "equity": float(log.iloc[-1]["Equity $"]), "position": log.iloc[-1]["Position"]}


def main(argv=None):
    import argparse

    from ..utils import setup_logging

    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    setup_logging()
    if pd.Timestamp.now(tz="America/New_York").weekday() >= 5:
        print({"skipped": "weekend"})
        return
    print(run(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
