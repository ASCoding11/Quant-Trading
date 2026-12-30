# Signal search, 2026-12-26: 560,235 candidates, no survivors

**Conclusion.** Combining the price, volume and filing data we already have, in pairs, gave
no signal that holds up after costs.

- The best candidate's t-stat on 2006-14 (4.0) is below what luck alone typically gives across
  this many tries (median 4.7, 95th percentile 5.8).
- The 50 finalists went from a median net Sharpe of 1.29 (2006-14) to -0.06 (2015-26). 20 of 50
  made money after 2015; none passes the significance test.
- Being good in 2006-14 did carry over a little: the top 1% of candidates averaged a net Sharpe
  of 0.15 after 2015, against -0.93 for the bottom half. The bottom half mostly loses to trading costs.

**Limits.**

- With 50 finalists and 12 years, only a net Sharpe of about 0.9 or more could pass, so this does not
  rule out weaker real edges.
- The placebo is a single scramble. The luck bar treats every candidate as breaking even after costs,
  which is strict because most lose to costs.
- 2015-26 had been looked at in earlier studies.
- Costs use one set of spread tiers for all years.

Not to do next: pick the finalists with the best 2015-26 numbers. That choice would use the check period.

Code and rules: `qtrade/research/signal_search.py`. Data: `signal_search/` beside this file.

## Machine search over candidate signals

560,235 formulas (1,630,574 counting holding periods) on 1000 stocks. Chosen on 2006-01-03 to 2014-12-26, checked once on 2014-12-24 to 2026-12-23. All figures are after costs. The rules are at the top of `qtrade/research/signal_search.py`.

| | Real data | Placebo |
|---|---|---|
| Best t-stat, 2006-14 | 4.01 | 3.36 |
| t-stat that luck alone would reach (95%) | 5.76 | 5.78 |
| Variants above that bar | 0 | 0 |
| Finalists that made money after 2015 | 20 of 50 | 7 of 50 |
| Finalists that survive (Holm, 5%) | 0 of 50 | 0 of 50 |
| Median finalist net Sharpe | 1.29 -> -0.06 | 1.34 -> -0.31 |

All finalists in one book: net Sharpe 3.92 in 2006-14, 0.28 since (t 0.97).

### Do good candidates stay good?

| group       |   candidates |   t_2006_14 |   t_2015_on |   share_positive |   net_sharpe_2006_14 |   net_sharpe_2015_on |
|:------------|-------------:|------------:|------------:|-----------------:|---------------------:|---------------------:|
| bottom half |        29132 |       -2.91 |       -3.23 |             0.06 |                -0.97 |                -0.93 |
| 50-90%      |        23305 |       -0.11 |       -0.45 |             0.37 |                -0.04 |                -0.13 |
| 90-99%      |         5244 |        0.99 |        0.27 |             0.56 |                 0.33 |                 0.08 |
| top 1%      |          583 |        1.94 |        0.53 |             0.64 |                 0.65 |                 0.15 |

### Finalists

| signal                                                                                                           |   hold_weeks |   net_sharpe_2006_14 |   net_sharpe_2015_on |   t_2015_on | survives   |   net_sharpe_with_delisted |
|:-----------------------------------------------------------------------------------------------------------------|-------------:|---------------------:|---------------------:|------------:|:-----------|---------------------------:|
| retvol.min42|down.min63 low                                                                                      |           12 |                 1.34 |                 0.69 |        2.37 | False      |                      -0.17 |
| absret.skew63.lag21*retvol.min42                                                                                 |           12 |                 1.14 |                 0.3  |        1.03 | False      |                      -0.06 |
| filing.EntityCommonStockSharesOutstanding.latest.growth|filing.PaymentsOfDividendsCommonStock.year.to_assets low |            4 |                 1.65 |                 0.23 |        0.8  | False      |                     nan    |
| impact.std252|down.ir252.lag21 low                                                                               |           12 |                 1.14 |                -0.07 |       -0.24 | False      |                     nan    |
| filing.LongTermDebt.latest.to_cap|filing.SalesRevenueNet.latest.change low                                       |           12 |                 1.84 |                -0.08 |       -0.29 | False      |                     nan    |
| impact.std21|idea.earnings_growth low                                                                            |           12 |                 1.65 |                -0.46 |       -1.58 | False      |                     nan    |
| idea.earnings_growth|retvol.skew252.lag21 high                                                                   |           12 |                 1.65 |                -0.3  |       -1.04 | False      |                     nan    |
| closeloc.std42.lag21|filing.Liabilities.latest.to_assets high                                                    |           12 |                 1.38 |                 0.01 |        0.04 | False      |                     nan    |
| intraday.mean504*closeloc.max252                                                                                 |            4 |                 1.05 |                -0.13 |       -0.46 | False      |                     nan    |
| absret.ir252|filing.Revenues.year.to_cap low                                                                     |           12 |                 1.42 |                -0.06 |       -0.2  | False      |                     nan    |
| down.min63.lag21-retvol.min63                                                                                    |           12 |                 1.03 |                -0.2  |       -0.7  | False      |                       0.37 |
| impact.ir252*down.min5.lag21                                                                                     |           12 |                 1.02 |                 0.57 |        1.99 | False      |                     nan    |
| range.min21*idea.earnings_growth                                                                                 |           12 |                 1.55 |                -0.29 |       -1    | False      |                     nan    |
| resid.ir10|filing.Goodwill.latest.to_cap high                                                                    |            4 |                 1.29 |                 0.26 |        0.9  | False      |                     nan    |
| absret.min63|filing.ResearchAndDevelopmentExpense.year.to_cap high                                               |            4 |                 1.52 |                -0.09 |       -0.32 | False      |                     nan    |
| dvol.ir63.lag21|retvol.max63.lag21 high                                                                          |           12 |                 0.99 |                 0.58 |        1.99 | False      |                      -0.05 |
| impact.ir252-closeloc.mean126                                                                                    |           12 |                 0.98 |                 0.26 |        0.88 | False      |                     nan    |
| closeloc.mean126|filing.LongTermDebtNoncurrent.latest.to_cap low                                                 |           12 |                 1.25 |                 0.03 |        0.1  | False      |                     nan    |
| down.max10*up.z42                                                                                                |           12 |                 0.96 |                -0.47 |       -1.63 | False      |                      -0.11 |
| lib.ou_sscore|intraday.min252.lag21 high                                                                         |           12 |                 0.95 |                -0.27 |       -0.93 | False      |                     nan    |
| overnight.z5.lag21|filing.Goodwill.year.change high                                                              |           12 |                 1.36 |                -0.76 |       -2.64 | False      |                     nan    |
| filing.OperatingIncomeLoss.latest.change|filing.NetIncomeLoss.year.to_cap high                                   |           12 |                 1.35 |                 0.07 |        0.25 | False      |                     nan    |
| overnight.z63.lag21|filing.PaymentsToAcquirePropertyPlantAndEquipment.year.change high                           |           12 |                 1.44 |                -0.61 |       -2.1  | False      |                     nan    |
| lib.weekday_seasonality*closeloc.max252                                                                          |            4 |                 0.94 |                -0.64 |       -2.21 | False      |                     nan    |
| closeloc.std126.lag21*filing.NetIncomeLoss.year.to_cap                                                           |           12 |                 1.28 |                 0.12 |        0.42 | False      |                     nan    |
| impact.std21+idea.earnings_growth                                                                                |           12 |                 1.43 |                -0.23 |       -0.79 | False      |                     nan    |
| filing.ResearchAndDevelopmentExpense.year.to_cap|absret.min63 high                                               |            4 |                 1.43 |                 0.56 |        1.95 | False      |                     nan    |
| filing.SalesRevenueNet.latest.change+filing.LongTermDebtNoncurrent.latest.to_cap                                 |           12 |                 1.5  |                 0.06 |        0.21 | False      |                     nan    |
| filing.OperatingIncomeLoss.latest.change-idea.earnings_growth                                                    |           12 |                 1.41 |                -0.04 |       -0.15 | False      |                     nan    |
| filing.OperatingIncomeLoss.latest.change-closeloc.mean126                                                        |           12 |                 1.31 |                 0.2  |        0.71 | False      |                     nan    |
| filing.LongTermDebtNoncurrent.latest.to_cap|idea.sue_revision low                                                |            1 |                 1.45 |                -0.57 |       -1.97 | False      |                     nan    |
| dvol.ir21|filing.LongTermDebtNoncurrent.latest.to_cap low                                                        |           12 |                 1.17 |                -0    |       -0.01 | False      |                     nan    |
| idea.earnings_growth|filing.GrossProfit.year.to_cap low                                                          |           12 |                 1.53 |                -0.57 |       -1.95 | False      |                     nan    |
| closeloc.std252.lag21*filing.LongTermDebt.latest.to_cap                                                          |           12 |                 1.32 |                -0.04 |       -0.15 | False      |                     nan    |
| retvol.skew63.lag21|retvol.ir126 low                                                                             |            4 |                 0.9  |                -0.1  |       -0.33 | False      |                      -0.26 |
| resid.skew252.lag21|filing.Revenues.year.to_cap high                                                             |            4 |                 1.22 |                -0.08 |       -0.28 | False      |                     nan    |
| dvol.std252.lag21|filing.LongTermDebtNoncurrent.year.change high                                                 |           12 |                 1.29 |                 0.5  |        1.75 | False      |                     nan    |
| intraday.mean504-idea.earnings_growth                                                                            |           12 |                 1.36 |                -0.05 |       -0.19 | False      |                     nan    |
| filing.ResearchAndDevelopmentExpense.year.to_cap*absret.min63                                                    |           12 |                 1.36 |                 0.06 |        0.21 | False      |                     nan    |
| filing.EntityCommonStockSharesOutstanding.latest.growth+filing.NetIncomeLoss.year.to_cap                         |           12 |                 1.27 |                 0.35 |        1.2  | False      |                     nan    |
| closeloc.mean21.lag21*closeloc.max252                                                                            |            4 |                 0.89 |                -0.73 |       -2.53 | False      |                     nan    |
| idea.earnings_growth|filing.Revenues.year.to_cap low                                                             |            4 |                 1.35 |                -0    |       -0.01 | False      |                     nan    |
| up.ir252|filing.AssetsCurrent.latest.to_cap low                                                                  |            4 |                 1.13 |                -0.82 |       -2.84 | False      |                     nan    |
| impact.ir252|dvol.max63 high                                                                                     |           12 |                 0.87 |                 0.14 |        0.48 | False      |                     nan    |
| up.ir126|filing.LongTermDebtNoncurrent.latest.to_cap low                                                         |           12 |                 1.14 |                -0.47 |       -1.64 | False      |                     nan    |
| overnight.min252*dvol.ir63.lag21                                                                                 |           12 |                 0.87 |                 0.69 |        2.39 | False      |                     nan    |
| filing.NetIncomeLoss.year.to_cap*closeloc.max63                                                                  |           12 |                 1.19 |                -0.3  |       -1.03 | False      |                     nan    |
| up.ir252|filing.LongTermDebtNoncurrent.year.change high                                                          |            1 |                 1.25 |                -0.51 |       -1.78 | False      |                     nan    |
| ret.skew252|filing.AssetsCurrent.latest.to_cap low                                                               |            4 |                 1.12 |                -0.68 |       -2.37 | False      |                     nan    |
| filing.CostOfRevenue.latest.change                                                                               |            4 |                 1.48 |                 0.25 |        0.87 | False      |                     nan    |

The stock list is today's large companies, so failed companies are missing except in the `net_sharpe_with_delisted` column (close and volume signals only, since 2016).
