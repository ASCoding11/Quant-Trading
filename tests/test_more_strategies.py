"""Calendar dates, FOMC page parsing and look-ahead safety of the extra strategies."""
import numpy as np
import pandas as pd

from qtrade.research import more_strategies as M


def test_pre_holiday_and_opex_week():
    idx = pd.bdate_range("2026-11-20", "2026-12-31").drop(pd.Timestamp("2026-11-26"))   # Thanksgiving closed
    ph = M.pre_holiday(idx)
    assert ph[pd.Timestamp("2026-11-25")] and not ph[pd.Timestamp("2026-11-24")]
    assert not ph[pd.Timestamp("2026-11-20")]                     # Friday before a normal weekend
    ox = M.opex_week(pd.bdate_range("2026-12-01", "2026-12-31"))
    assert list(ox[ox].index.day) == [14, 15, 16, 17, 18]        # third Friday is Dec 18


def test_fomc_parsers():
    hist = "<h5>January 30-31 Meeting - 2007</h5> <h5>March 21 Meeting - 2007</h5> " \
           "<h5>October 30-November 1 Meeting - 2007</h5> <h5>Conference Call - 2007</h5>"
    assert M.parse_fomc_historical(hist) == [pd.Timestamp("2007-01-31"), pd.Timestamp("2007-03-21"),
                                             pd.Timestamp("2007-11-01")]
    cal = ('<h4><a>2024 FOMC Meetings</a></h4>'
           '<div class="fomc-meeting__month col-xs-5"><strong>January</strong></div>'
           '<div class="fomc-meeting__date col-xs-4">30-31</div>'
           '<div class="fomc-meeting__month col-xs-5"><strong>Apr/May</strong></div>'
           '<div class="fomc-meeting__date col-xs-4">30-1</div>'
           '<div class="fomc-meeting__month col-xs-5"><strong>June</strong></div>'
           '<div class="fomc-meeting__date col-xs-4">11-12*</div>')
    assert M.parse_fomc_calendar(cal) == [pd.Timestamp("2024-01-31"), pd.Timestamp("2024-05-01"),
                                          pd.Timestamp("2024-06-12")]


def test_month_end_rebalance_uses_no_future_data():
    idx = pd.bdate_range("2020-01-01", "2020-12-31")
    rng = np.random.default_rng(0)
    spy = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx)))), index=idx)
    tlt = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.005, len(idx)))), index=idx)
    base = M.month_end_rebalance(spy, tlt)
    # changing prices on the last day of June must not change any P&L before that day
    spy2 = spy.copy()
    spy2.loc["2020-06-30":] *= 1.5
    alt = M.month_end_rebalance(spy2, tlt)
    assert np.allclose(base.loc[:"2020-06-29"], alt.loc[:"2020-06-29"])
    held = base[base.abs() > 2 * M.ETF_COST]                    # days with market P&L, not just the exit cost
    assert len(held) > 0 and (held.index.to_series().groupby(held.index.month).size() <= 5).all()


def test_crypto_trend_is_lagged():
    idx = pd.date_range("2020-01-01", periods=200, freq="D")
    px = pd.Series(np.r_[np.linspace(100, 50, 100), np.linspace(50, 150, 100)], index=idx)
    s = M.crypto_strategies(pd.DataFrame({"BTC-USD": px}))
    pos_day = s["btc_trend_20"].ne(0).idxmax()
    assert pos_day > idx[100]                                    # enters only after the turn, a day late
    assert "btc_weekend" in s and "btc_buy_hold" in s
