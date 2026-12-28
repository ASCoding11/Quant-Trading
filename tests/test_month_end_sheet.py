from datetime import date

import numpy as np
import pandas as pd

from qtrade.intraday import month_end_sheet as M
from qtrade.research import more_strategies as R


def test_nyse_holidays_2026_and_2027():
    assert M.nyse_holidays(2026) == {date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
                                     date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
                                     date(2026, 11, 26), date(2026, 12, 25)}
    h27 = M.nyse_holidays(2027)
    assert date(2027, 3, 26) in h27 and date(2027, 12, 24) in h27 and date(2027, 7, 5) in h27
    assert date(2026, 12, 31) not in M.nyse_holidays(2026)      # Sat Jan 1 2028 is not made up ...
    assert date(2027, 12, 31) not in M.nyse_holidays(2027)      # ... on Fri Dec 31 2027


def test_december_2026_entry_and_next_entry():
    s = M.sessions(date(2026, 12, 1), date(2026, 12, 31))
    assert s[-6:] == [date(2026, 12, 23), date(2026, 12, 24), date(2026, 12, 28), date(2026, 12, 29),
                      date(2026, 12, 30), date(2026, 12, 31)]
    assert M.next_entry(date(2026, 12, 24)) == date(2027, 1, 22)   # Jan 29 2027 is January's last session


def _prices(start="2024-01-01", end="2026-12-31", seed=0):
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in M.sessions(date.fromisoformat(start), date.fromisoformat(end))])
    rng = np.random.default_rng(seed)
    r = rng.normal(0, 0.01, (len(idx), 2))
    return pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=[M.STOCK, M.BOND])


def test_matches_the_study_on_full_months():
    px = _prices()
    old = R.ETF_COST
    try:
        R.ETF_COST = 0.0
        study = R.month_end_rebalance(px[M.STOCK], px[M.BOND], last=M.LAST)
    finally:
        R.ETF_COST = old
    log = M.book(px, px.index[-1].date(), start="2024-01-02")
    mine = pd.Series(log["Day %"].values / 100, index=pd.to_datetime(log["Date"]))
    np.testing.assert_allclose(mine.values, study.reindex(mine.index).values, atol=1e-6)
    assert (mine != 0).sum() > 30 * 4


def test_late_start_and_no_lookahead():
    px = _prices(end="2026-12-24")
    log = M.book(px, date(2026, 12, 24))
    assert list(log["Date"]) == ["2026-12-24"]
    row = log.iloc[0]
    assert row["Day P&L $"] == 0 and row["Position"] != "flat" and row["Note"].startswith("entered")
    # the side is the one measured at the Dec 23 close: long the laggard month to date
    dec = px[px.index.month == 12]
    mtd = dec.loc[:"2026-12-23"].iloc[-1] / dec.iloc[0] - 1
    laggard = M.STOCK if mtd[M.STOCK] < mtd[M.BOND] else M.BOND
    assert row["Position"].startswith(f"long {laggard}")
    # later closes do not change the past rows
    more = _prices(end="2026-12-31")
    log2 = M.book(more, date(2026, 12, 31))
    assert log2.iloc[0]["Position"] == row["Position"]
    assert log2.iloc[-1]["Position"] == "flat" and log2.iloc[-1]["Note"].startswith("closed")
    assert (log2["Day %"].iloc[1:] != 0).all()        # Dec 28-31 earn
    held = (more[M.STOCK].pct_change() - more[M.BOND].pct_change()).loc["2026-12-28":] / 2
    sign = 1 if laggard == M.STOCK else -1
    np.testing.assert_allclose(log2["Day %"].iloc[1:].values / 100, sign * held.values, atol=1e-6)


def test_closes_retries_when_a_leg_is_missing(monkeypatch):
    import types

    import pandas as pd

    from qtrade.data import loader
    from qtrade.intraday import month_end_sheet as me

    idx = pd.bdate_range("2026-12-01", periods=3)
    calls = []

    def fake(tickers, start):
        calls.append(1)
        cols = ["SPY"] if len(calls) == 1 else ["SPY", "TLT"]
        return types.SimpleNamespace(close=pd.DataFrame(1.0, index=idx, columns=cols))

    monkeypatch.setattr(loader, "download_prices", fake)
    assert list(me.closes(wait_s=0).columns) == ["SPY", "TLT"]
    assert len(calls) == 2

    monkeypatch.setattr(loader, "download_prices",
                        lambda tickers, start: types.SimpleNamespace(close=pd.DataFrame(1.0, index=idx, columns=["SPY"])))
    import pytest
    with pytest.raises(RuntimeError, match="TLT"):
        me.closes(wait_s=0)
