"""News sentiment study: scoring, the 9:25 cutoff, past terciles, and finding a planted effect."""
import json

import numpy as np
import pandas as pd

from qtrade.research import news_sentiment as N


def test_score_text():
    assert N.score_text("Acme beats estimates, raises guidance") > 1
    assert N.score_text("Acme misses, cuts outlook; downgraded") < -1
    assert N.score_text("Acme to present at a conference") == 0


def test_cutoff_and_panel():
    dates = pd.bdate_range("2024-01-01", periods=5)
    sc = pd.DataFrame({"created_at": pd.to_datetime(["2024-01-02 09:20", "2024-01-02 09:27", "2024-01-02 20:00"])
                       .tz_localize("America/New_York").tz_convert("UTC"),
                       "ticker": ["A", "B", "A"], "score": [1.0, -1.0, 0.5]})
    p = N.sentiment_panel(sc, dates, ["A", "B"])
    assert p.loc["2024-01-02", "A"] == 1.0                    # out by 9:25: traded that open
    assert p.loc["2024-01-03", "B"] == -1.0                   # 9:27: too late, next open
    assert p.loc["2024-01-03", "A"] == 0.5


def test_terciles():
    past = pd.DataFrame([[0.1, 0.0, -0.1, 0.05, -0.05, 0.2]], columns=list("abcdef"))
    t = N.terciles(past, pd.DataFrame(True, index=past.index, columns=past.columns))
    assert t.loc[0, "c"] == 0 and t.loc[0, "f"] == 2 and t.loc[0, "b"] == 1


def test_finds_a_planted_effect(tmp_path):
    rng = np.random.default_rng(1)
    dates = pd.bdate_range("2016-01-04", "2026-06-30")
    tickers = [f"S{i}" for i in range(60)]
    close = pd.DataFrame(np.exp(np.cumsum(rng.normal(0, 0.01, (len(dates), 60)), axis=0)) * 50, dates, tickers)
    open_ = close.shift(1).fillna(close) * np.exp(rng.normal(0, 0.003, close.shape))
    # every day 6 stocks have news; good news on a past-month loser rises 50 bp open -> close
    rows, ret = [], close / open_ - 1
    past21 = close.shift(1) / close.shift(22) - 1
    for i, d in enumerate(dates[30:], 30):
        for t in rng.choice(tickers, 6, replace=False):
            s = rng.choice(["beats estimates", "misses estimates"])
            rows.append({"created_at": (d + pd.Timedelta(hours=8)).tz_localize("America/New_York").tz_convert("UTC"),
                         "headline": f"{t} {s}", "summary": "", "symbols": t})
            loser = past21.loc[d, t] < past21.loc[d].quantile(1 / 3)
            if s.startswith("beats") and loser:
                close.loc[d, t] = open_.loc[d, t] * (1 + ret.loc[d, t] + 0.005)
    news = pd.DataFrame(rows)

    class MD:
        pass

    md = MD()
    md.dates, md.tickers, md.close, md.open = dates, tickers, close, open_

    class Ctx:
        tradable = pd.DataFrame(True, index=dates, columns=tickers)

    class Cfg:
        class data:
            cache_dir = str(tmp_path)

    (tmp_path / "news").mkdir()
    news.assign(id=range(len(news)), updated_at=news["created_at"], author="", source="", url="") \
        .to_parquet(tmp_path / "news" / "news_2016-01.parquet")
    out = tmp_path / "out"
    out.mkdir()
    N.run(md, Ctx, out, Cfg)
    rules = json.loads((out / "sentiment_rules.json").read_text())["rules"]
    hit = [r for r in rules if r["past"] == "past_21d" and r["past_tercile"] == "loser"
           and r["sentiment"] == "positive" and r["target"] == "intraday"]
    assert hit and hit[0]["direction"] == 1 and hit[0]["t_test"] > 2


def test_strategy_without_rules_is_empty():
    s = N.strategy([], None, {}, {}, "intraday")
    assert s.empty and N._period(s, N.TRAIN).empty and N.perf(s, 1)["days"] == 0
