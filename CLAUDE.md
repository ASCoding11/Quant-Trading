# Quant-Trading: subprojects

This repo holds several subprojects. Match the request to one row, then open only that row's files. `README.md` is long: search it for the section you need.

| Subproject | Covers | Code | Tests (`tests/`) | Notes |
|---|---|---|---|---|
| Daily stock book | Universe, signals, regimes, models, optimizer, daily backtest | `qtrade/pipeline.py`, `qtrade/{features,signals,models,portfolio,backtest}/`, `qtrade/data/{universe,loader,market,synthetic}.py` | `test_models`, `test_no_lookahead`, `test_invariants`, `test_portfolio_and_trading`, `test_sleeves`, `test_universe_wiki` | README "How it works", `docs/MATH.md` |
| Paper trading and ledger | Alpaca paper account, status, fills, job clock | `qtrade/live/`, `qtrade/clock.py` | `test_portfolio_and_trading`, `test_ledger`, `test_clock*` | README "Paper trading" |
| Intraday and auction trading | 5-minute strategy, auction trader, IBKR simulations | `qtrade/intraday/{bars,features,strategy,runner,live,zoo_model,synthetic,auction_live,earnings_live,adr_book,ibkr_sim,slice_sim}.py` | `test_intraday*`, `test_auction_live`, `test_earnings_live`, `test_adr_book`, `test_ibkr_sim`, `test_slice_sim` | README "Intraday trading" |
| $10,000 sheet book | Simulated Google Sheet sleeves, $0 trackers, weekly review | `qtrade/intraday/*_sheet.py`, `flip_sleeve.py`, `weekly_review.py` in the same folder, `config/sheet_book.json`, `config/review.json` | `test_*_sheet`, `test_flip_sleeve`, `test_weekly_review`, `test_crm_so2_tracker` | Top of each file |
| High-frequency | Shadow trader, tick studies, replay | `qtrade/intraday/hft_shadow.py`, `qtrade/research/{hft,hft_replay}.py`, `config/hft_rules.json` | `test_hft*` | Top of each file |
| Research studies | One-off studies and model zoos | `qtrade/research/<study>.py` | `test_<study>` where there is one | `qtrade/research/BACKLOG.md`, `docs/overnight_log.md` |
| Signal stack terminal | Browser terminal: 21 stacked signals, weighting methods, today's lists | `qtrade/terminal/` (`web/engine.js` does all the maths), `config/terminal_*` | `test_terminal` | README "Signal stack terminal" |
| Data collection | Prices, news, fundamentals, satellite, the hoard | `qtrade/data/`, `scripts/datastore.sh` | `test_hoard`, `test_news_and_fundamentals` | README "Research data" |
| Published results | Outputs only, no code | `research_data/` | none | `research_data/README.md` |

## Keeping reads small

- Each job's workflow is `.github/workflows/<job>.yml`. Open the one you need, not all 35.
- In `research_data/studies/`, read the one study's `.md`. `ALL_STUDIES.md` repeats them all (about 177 KB): search it, don't read it whole.
- Read CSV, HTML and XLSX results with a script or `head`, never whole.
- `docs/overnight_log.md` is newest first.

## Before moving or editing files

- Don't move or rename modules, configs or data: workflows and `python -m` commands use these paths.
- Pushing a change to some files on a `claude/**` branch starts a workflow. Check `on: push: paths` in the matching workflow first.
- When a subproject is added or its files move, update its row here.
