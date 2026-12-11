"""Alternative-data framework: point-in-time alignment, the SEC sources (with a fake
client, no network), the signals, and the slow-signal scorecard."""
import numpy as np
import pandas as pd
import pytest

from qtrade.altdata import ALT_SIGNALS, compute_alt, covered, event_panel, usable_day, window_sum
from qtrade.altdata import sec
from qtrade.altdata.signals import classify_insiders
from qtrade.features.context import FeatureContext


# ----------------------------------------------------------------------------- alignment
def test_usable_day_rules():
    dates = pd.bdate_range("2020-01-06", periods=10)            # Mon 6 Jan .. Fri 17 Jan
    ts = pd.Series(pd.to_datetime(format="mixed", arg=[
        "2020-01-07 10:00",   # during the session -> that day's close
        "2020-01-07 16:00",   # at the close -> next day
        "2020-01-07",         # date only -> conservatively next day
        "2020-01-11 09:00",   # Saturday -> Monday
        "2020-01-31 10:00",   # after the data -> NaT
    ]))
    got = usable_day(dates, ts)
    assert list(got[:4]) == list(pd.to_datetime(["2020-01-07", "2020-01-08", "2020-01-08", "2020-01-13"]))
    assert pd.isna(got.iloc[4])


def test_panels_never_lead_the_event():
    dates = pd.bdate_range("2020-01-01", periods=40)
    ev = pd.DataFrame({"ticker": ["A", "A", "B"], "available": pd.to_datetime(["2020-01-10", "2020-01-20", "2020-01-15"]),
                       "v": [1.0, 2.0, 5.0]})
    p = event_panel(ev, dates, ["A", "B", "C"], "v", hold=5)
    assert p.loc[:"2020-01-10", "A"].isna().all()               # date-only -> usable the next trading day
    assert p.loc["2020-01-13", "A"] == 1.0
    assert p.loc["2020-01-17", "A"] == 1.0 and pd.isna(p.loc["2020-01-20", "A"])   # 5-day hold, then nothing
    assert p.loc["2020-01-21", "A"] == 2.0
    w = window_sum(ev, dates, ["A", "B", "C"], window=10)
    assert w.loc["2020-01-10", "A"] == 0 and w.loc["2020-01-21", "A"] == 2
    cov = covered(ev, dates, ["A", "B", "C"])
    assert not cov.loc["2020-01-10", "A"] and cov.loc["2020-01-13", "A"] and not cov["C"].any()


# ----------------------------------------------------------------------------- SEC filing index
def _block(rows):
    keys = sec.FILING_COLS
    return {k: [r.get(k) for r in rows] for k in keys}


def test_parse_submissions_timing():
    b = _block([
        {"accessionNumber": "1", "filingDate": "2020-02-03", "acceptanceDateTime": "2020-02-03T10:15:00.000Z",
         "form": "8-K", "items": "5.02,9.01", "primaryDocument": "a.htm"},
        {"accessionNumber": "2", "filingDate": "2020-02-04", "acceptanceDateTime": "2020-02-03T17:45:00.000Z",
         "form": "10-K", "items": "", "primaryDocument": "k.htm"},
    ])
    df = sec.parse_submissions(b, "AAA", 1)
    assert df.loc[0, "available"] == pd.Timestamp("2020-02-03 10:15")
    assert df.loc[1, "available"] == pd.Timestamp("2020-02-04")     # filed next day: later of the two


class FakeSec:
    def __init__(self, docs=None, sub=None):
        self.docs, self.sub, self.calls = docs or {}, sub, 0

    def get_json(self, url):
        self.calls += 1
        if url.endswith("company_tickers.json"):
            return {"0": {"ticker": "AAA", "cik_str": 1}}
        return self.sub

    def get_text(self, url):
        self.calls += 1
        return self.docs.get(url.rsplit("/", 1)[-1])


RISK = "<p>Item 1A. Risk Factors</p><p>{}</p><p>Item 1B. Unresolved staff comments</p>"
TOC = "<p>Item 1A. Risk Factors 12</p><p>Item 1B. Unresolved 20</p>"


def _doc(body_words, risk_words):
    return f"<html>{TOC}<p>{body_words}</p>{RISK.format(risk_words)}<ix:header>hidden facts</ix:header></html>"


def test_filing_index_and_text_end_to_end(tmp_path):
    base = " ".join(f"word{chr(97 + i % 26)}{chr(97 + i // 26 % 26)}" for i in range(400))
    risk = " ".join(["competition", "regulation", "supply", "chain", "risk"] * 150)
    docs = {"k1.htm": _doc(base, risk), "k2.htm": _doc(base, risk),
            "k3.htm": _doc(base + " litigation lawsuit impairment" * 50, risk + " pandemic" * 300)}
    sub = {"filings": {"recent": _block([
        {"accessionNumber": f"000-{i}", "filingDate": f"{2018 + i}-02-15", "reportDate": f"{2017 + i}-12-31",
         "acceptanceDateTime": f"{2018 + i}-02-15T08:00:00.000Z", "form": "10-K", "items": "",
         "primaryDocument": f"k{i}.htm"} for i in (1, 2, 3)]), "files": []}}
    fake = FakeSec(docs, sub)
    r = sec.fetch_filings(tmp_path, ["AAA", "ZZZ"], client=fake)
    assert r["downloaded"] == 1 and r["no_cik"] == 1
    assert len(sec.load_filings(tmp_path)) == 3
    sec.fetch_text(tmp_path, ["AAA"], client=fake, start="2000-01-01")
    t = sec.load_text(tmp_path).sort_values("available").reset_index(drop=True)
    assert len(t) == 3 and pd.isna(t.loc[0, "sim_cos"])            # first 10-K has nothing to compare to
    assert t.loc[1, "sim_cos"] == pytest.approx(1.0) and t.loc[1, "risk_sim"] == pytest.approx(1.0)
    assert t.loc[2, "sim_cos"] < 0.99 and t.loc[2, "risk_sim"] < t.loc[1, "risk_sim"]
    assert t.loc[2, "log_len_change"] > 0
    calls = fake.calls
    sec.fetch_text(tmp_path, ["AAA"], client=fake, start="2000-01-01")    # resumes: nothing new to fetch
    assert fake.calls == calls


def test_risk_section_skips_table_of_contents():
    text = sec.plain_text(_doc("body", "real risk text " * 100))
    assert sec.risk_section(text).strip().startswith("real risk")
    assert "hidden" not in text


# ----------------------------------------------------------------------------- insiders
def test_classify_insiders():
    rows = []
    for y in (2010, 2011, 2012, 2013):
        rows.append({"insider": "routine", "filed": pd.Timestamp(f"{y}-03-10")})
        rows.append({"insider": "opp", "filed": pd.Timestamp(f"{y}-{3 + (y % 2) * 5:02d}-10")})
    rows.append({"insider": "new", "filed": pd.Timestamp("2013-03-10")})
    df = pd.DataFrame(rows).assign(ticker="A", value=1.0)
    k = classify_insiders(df).set_index(["insider", "filed"])["kind"]
    assert k[("routine", pd.Timestamp("2013-03-10"))] == "routine"
    assert k[("opp", pd.Timestamp("2013-08-10"))] == "opportunistic"
    assert k[("new", pd.Timestamp("2013-03-10"))] == "unclassified"
    assert k[("routine", pd.Timestamp("2010-03-10"))] == "unclassified"


# ----------------------------------------------------------------------------- signals + scorecard
def _fake_data(md, seed=0):
    rng = np.random.default_rng(seed)
    t = md.tickers
    filings, text = [], []
    for i, tk in enumerate(t):
        for d in md.dates[::40]:
            filings.append({"ticker": tk, "form": "8-K", "available": d + pd.Timedelta(hours=9),
                            "items": "5.02" if rng.random() < .2 else "2.02"})
        if i % 7 == 0:
            filings.append({"ticker": tk, "form": "NT 10-K", "available": md.dates[500], "items": ""})
        for j, d in enumerate(md.dates[60::63]):
            text.append({"ticker": tk, "form": "10-Q" if j % 4 else "10-K", "available": d,
                         "sim_cos": rng.uniform(.7, 1), "sim_jac": rng.uniform(.4, .9),
                         "risk_sim": rng.uniform(.5, 1), "log_len_change": rng.normal(0, .1)})
    ins = pd.DataFrame({"ticker": rng.choice(t, 400), "filed": rng.choice(md.dates[:-5], 400),
                        "insider": rng.choice(list("abcdef"), 400), "value": rng.normal(0, 1e5, 400)})
    return {"sec_filings": pd.DataFrame(filings), "filing_text": pd.DataFrame(text),
            "sec_insider": classify_insiders(ins.assign(available=ins["filed"]))}


def test_alt_signals_compute_and_respect_timing(market):
    md, _ = market
    ctx = FeatureContext(md)
    data = _fake_data(md)
    raw, fam = compute_alt(md, ctx, data=data, normalize=False)
    assert {"lazy_prices", "late_filing_notice", "exec_departure", "risk_factor_stability"} <= set(raw)
    nt = raw["late_filing_notice"][md.tickers[0]]
    assert (nt.loc[:md.dates[500]].fillna(0) == 0).all()          # date-only notice: usable the next day
    assert nt.loc[md.dates[501]] == -1
    lp = raw["lazy_prices"]
    first = data["filing_text"]["available"].min()
    assert lp.loc[:first].isna().all().all()


def test_scorecard_runs(market, tmp_path):
    from qtrade.altdata.score import run

    md, _ = market
    ctx = FeatureContext(md)
    sigs, fam = compute_alt(md, ctx, data=_fake_data(md), names=["lazy_prices", "exec_departure"])
    tab = run(md, ctx, sigs, fam, tmp_path)
    assert set(tab["signal"]) == {"lazy_prices", "exec_departure"}
    assert {"ic21_1st", "net_sharpe_1st", "turnover_yr_1st", "coverage"} <= set(tab.columns)
    assert (tmp_path / "altdata.md").exists()
    # a monthly book should trade far less than a daily one
    assert tab["turnover_yr_1st"].max() < 40


def test_every_signal_has_its_sources_registered():
    from qtrade.altdata import SOURCES

    for s in ALT_SIGNALS.values():
        assert set(s.sources) <= set(SOURCES), s.name


# ----------------------------------------------------------------------------- models
def test_alt_models_walk_forward_and_choice(market, cfg, tmp_path):
    from qtrade.research import alt_models as am

    md, _ = market
    ctx = FeatureContext(md, cfg)
    cfg.data.cache_dir = str(tmp_path)                 # no fundamentals, no insider cache: SEC signals only
    res = am.run(md, ctx, tmp_path / "out", cfg, data=_fake_data(md), with_gbm=False)
    tab = pd.read_csv(tmp_path / "out" / "altmodels.csv")
    assert res["variants"] == len(tab) and {"equal_all", "ic_weighted", "ridge_1"} <= set(tab["model"])
    assert (tmp_path / "out" / "altmodels.md").exists()
    best = am.choose(tab)
    assert best is None or best["days_1st"] >= am.MIN_LIVE_DAYS


def test_models_only_train_on_finished_months(market):
    from qtrade.research import alt_models as am

    md, _ = market
    ctx = FeatureContext(md)
    rng = np.random.default_rng(3)
    sig = {f"s{i}": pd.DataFrame(rng.normal(size=md.close.shape), index=md.dates, columns=md.tickers).where(ctx.tradable)
           for i in range(3)}
    panel = am.monthly_panel(md, ctx, sig)
    m = len(panel["pos"]) - 5
    known = am.known_by(panel, m)
    assert (panel["pos"][known] + 1 + am.HORIZON <= panel["pos"][m]).all() and m - 1 not in known
    # changing every return after month m must leave the forecasts up to m unchanged
    before = am.fitted_models(panel, with_gbm=False)["ridge_1"][: m + 1].copy()
    ic_before = am.ic_weighted_model(panel, am.monthly_ic(panel))[: m + 1].copy()
    panel2 = dict(panel, fwd=panel["fwd"].copy())
    future = panel2["pos"] + 1 + am.HORIZON > panel2["pos"][m]
    panel2["fwd"][future] = rng.normal(size=panel2["fwd"][future].shape)
    after = am.fitted_models(panel2, with_gbm=False)["ridge_1"][: m + 1]
    np.testing.assert_allclose(before, after, equal_nan=True)
    np.testing.assert_allclose(ic_before, am.ic_weighted_model(panel2, am.monthly_ic(panel2))[: m + 1], equal_nan=True)


def test_book_trades_only_at_month_ends(market):
    from qtrade.research import alt_models as am

    md, _ = market
    ctx = FeatureContext(md)
    sig = {"a": md.close.pct_change(20).where(ctx.tradable), "b": md.close.pct_change(60).where(ctx.tradable)}
    panel = am.monthly_panel(md, ctx, sig)
    score = am._shape(panel["X"][:, :, 0], "quintile")
    r1 = (md.open.shift(-2) / md.open.shift(-1) - 1).to_numpy()
    d = am.book_returns(score, panel, r1, np.full(r1.shape, 1e-4), len(md.dates))
    traded = np.nonzero(d["turnover"].to_numpy() > 0)[0]
    assert set(traded) <= set(panel["pos"])
    assert d["exposure"].max() <= 1 + 1e-9
