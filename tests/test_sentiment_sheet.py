"""The $0 sentiment tracker's bookkeeping."""
import numpy as np
import pandas as pd

from qtrade.intraday import sentiment_sheet as S


def test_pick_rules_prefers_those_holding_up():
    spec = {"rules": [
        {"target": "intraday", "direction": 1, "t_test": 2.5, "sentiment": "positive", "past": "past_21d",
         "past_tercile": "loser"},
        {"target": "intraday", "direction": -1, "t_test": 1.0, "sentiment": "negative", "past": "past_1d",
         "past_tercile": "winner"},
        {"target": "hold_5d", "direction": 1, "t_test": 3.0, "sentiment": "positive", "past": "past_1d",
         "past_tercile": "loser"}]}
    rules, why = S.pick_rules(spec)
    assert len(rules) == 1 and rules[0]["past_tercile"] == "loser" and "held up" in why
    spec["rules"][0]["t_test"] = -1.0
    rules, why = S.pick_rules(spec)
    assert len(rules) == 2 and "none held up" in why


def test_day_sentiment_window():
    sc = pd.DataFrame({"created_at": pd.to_datetime(["2026-11-30 13:00", "2026-11-30 14:30", "2026-11-29 12:00"],
                                                    utc=True), "ticker": ["A", "A", "B"], "score": [1.0, 0.0, -1.0]})
    s = S.day_sentiment(sc, pd.Timestamp("2026-11-29 14:25", tz="UTC"), pd.Timestamp("2026-11-30 14:25", tz="UTC"))
    assert list(s.index) == ["A"] and s.loc["A", "score"] == 1.0 and s.loc["A", "articles"] == 1


def test_legs_and_settle():
    days = pd.bdate_range("2026-10-01", periods=30)
    close = pd.DataFrame({t: np.linspace(100, 100 * (1 + g), 30) for t, g in
                          [("A", -0.2), ("B", 0.0), ("C", 0.2), ("D", 0.01), ("E", -0.01), ("F", 0.1)]}, index=days)
    day = days[-1]
    past = S.past_terciles(close, day)
    assert past.loc["A", "past_21d_t"] == 0 and past.loc["C", "past_21d_t"] == 2
    sent = pd.DataFrame({"score": [1.0, -1.0], "articles": [2, 1]}, index=["A", "C"])
    rules = [{"sentiment": "positive", "past": "past_21d", "past_tercile": "loser", "direction": 1},
             {"sentiment": "negative", "past": "past_21d", "past_tercile": "winner", "direction": -1}]
    lg = S.legs(rules, sent, past)
    assert list(lg["Symbol"]) == ["A", "C"]
    open_ = pd.Series(100.0, index=close.columns)
    cl = pd.Series([102.0, 100, 97, 100, 100, 101], index=close.columns)   # average stock 0%
    out, pnl = S.settle(lg, open_, cl, 10_000.0)
    assert list(out["Side"]) == ["long", "short"]
    assert round(pnl, 2) == round(5000 * 0.02 + 5000 * 0.03, 2)
