# Alternative public data

`qtrade/altdata` is a small framework for testing edges from public,
non-price data. The price signals already in this repository have real IC
but decay after costs (see `research_data/HANDOFF.md`), so this framework
looks for **slow** edges: data that changes a few times a year, covers much
of the universe, and has a long point-in-time history. Every signal is scored
as a monthly-rebalanced book after costs, not as a daily one.

```bash
python -m qtrade.altdata list                                   # sources and signals
python -m qtrade.altdata fetch --sources sec_filings --budget-min 60
python -m qtrade.altdata fetch --sources filing_text --budget-min 300   # resumable
python -m qtrade.altdata score --out reports/altdata            # scorecard
```

In GitHub Actions: **Actions → altdata → Run workflow**. Each run continues
the download where the last one stopped, saves it to the encrypted `data`
release as `altdata`, and publishes the scorecard to
`research/altdata/latest/` on the `results` branch. Set the `SEC_USER_AGENT`
secret first (the SEC requires a name and email).

## How it fits together

| Piece | File | Job |
|---|---|---|
| `Source` | `base.py` | `fetch(root, tickers, budget_min, refresh)` downloads to `data/altdata/<name>/`; `load(root)` returns an event table with `ticker` and `available` (when it became public) |
| `@alt_signal` | `base.py` | `fn(md, ctx, data) -> panel`, positive = expected to outperform |
| `usable_day`, `event_panel`, `window_sum`, `covered` | `base.py` | point-in-time alignment, so a signal cannot see an event before its usable day |
| scorecard | `score.py` | IC at 5/21/63 days, monthly book gross/net Sharpe and turnover, coverage, and overlap with momentum, reversal, size and low volatility, for 2006-14 and 2015-26 |

**Timing rule.** An event with a time of day before 16:00 New York time on a
trading day is usable at that day's close; anything later, on a non-trading
day, or with no time at all, is usable at the next trading day's close. The
backtest decides at the close and trades at the next open, so this is the
earliest a real trader could act.

## Adding a dataset

1. Write `fetch` and `load` functions and call `register_source(Source(...))`.
   Cache per company or per period so a run can stop and resume.
2. Write one or more `@alt_signal("my_source", "family", "description")`
   functions using the panel helpers.
3. Add a test with a fake client (see `tests/test_altdata.py`) that checks
   the signal is empty before the first event is usable.
4. Run `python -m qtrade.altdata score`; judge it on 2015-2026 only after
   choosing it on 2006-2014.

## Sources and signals so far

| Source | Signals | Evidence |
|---|---|---|
| `sec_filings` (EDGAR submissions API) | `late_filing_notice`, `equity_issuance`, `activist_13d`, `exec_departure`, `accounting_red_flag`, `distress_8k`, `sec_comment_letters`, `abnormal_8k` | Late filers underperform (Bartov & Konchitchki 2017); new issues underperform (Loughran & Ritter 1995); 13D activism earns positive abnormal returns (Brav, Jiang, Partnoy & Thomas 2008); restatements and auditor changes are bad news |
| `filing_text` (10-K/10-Q documents) | `lazy_prices`, `lazy_prices_jaccard`, `risk_factor_stability`, `filing_bloat` | Cohen, Malloy & Nguyen (2020) "Lazy Prices": 34-58 bp/month value-weighted, no reversal for 18 months; Risk Factors changes strongest |
| `sec_insider` (Forms 3/4/5 data sets) | `insider_opportunistic`, `insider_routine_placebo` | Cohen, Malloy & Pomorski (2012) "Decoding Inside Information": opportunistic trades predict returns, routine trades do not |

The existing `sue`, `ear` (`qtrade/research/alt_signals.py`) and
`insider_net_buy` / `insider_cluster_buy` (`qtrade/research/ideas.py`)
are not duplicated here.

Expect every published number to shrink: anomalies lose about a quarter of
their return out of sample and over half after publication (McLean & Pontiff
2016).

## Idea backlog

Ranked by (likely edge after costs) x (history and coverage) / (effort).

**Cheap: reuses data the framework already downloads**

- [ ] **Tone change in 10-K/10-Q text.** Loughran-McDonald word lists (free)
  for negative, uncertain and litigious words; the *change* vs last year's
  filing. Same documents as `filing_text`, so it needs no new downloads.
- [ ] **Friday and after-hours 8-K timing.** Earnings (item 2.02) released on
  Fridays or late in the evening get less attention and drift more
  (DellaVigna & Pollet 2009). Interact with `sue`.
- [ ] **Customer-supplier links** from the "major customers" (10% of revenue)
  disclosure in 10-Ks: customer momentum (Cohen & Frazzini 2008). Weaker after
  2004, but it gives `peer_gap` peers that price correlation cannot.
- [ ] **Going-concern and material-weakness language** in 10-K text.

**New free sources with long history**

- [ ] **USPTO PatentsView** (1976 on): technology-linked momentum (Lee, Sun,
  Wang & Zhang 2019) and innovative efficiency (Hirshleifer, Hsu & Li 2013).
  Matching patent assignees to tickers is the main work.
- [ ] **Short interest** (exchange / FINRA, twice a month): days-to-cover is
  one of the strongest documented short-side predictors (Hong et al. 2016).
  Check how far back free history goes before building.
- [ ] **USAspending.gov contract awards** (2001 on): large new federal
  contracts for defence, IT and health-care contractors.
- [ ] **Lobbying disclosures** (Senate LDA, 1999 on): lobbying intensity
  (Chen, Parsley & Yang 2015). Needs name matching.
- [ ] **openFDA** (drug approvals, adverse events, device recalls, 2004 on) and
  **NHTSA** recalls/complaints: event signals for health-care and auto names.

**Low priority: short history, few tickers, or a sector call**

- Wikipedia pageviews (API from mid-2015) and Google Trends: attention effects
  are short-horizon, which is where costs win.
- IMF PortWatch AIS port calls (Dec 2018 on): macro, maps to few stocks.
- Congressional trading disclosures (2012 on): recent studies find no edge.
- EIA, USDA WASDE, NOAA weather: sector or regime inputs for the HMM, not
  stock selection in a factor-neutral book.
- Rare earths (China customs monthly magnet exports; MP, REMX): an event
  sleeve, not stat-arb; too few events and tickers to backtest.
