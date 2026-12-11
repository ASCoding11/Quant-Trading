## Slow models on public data (fundamentals, insiders, SEC filings)

27 signals in 3 families (fundamental, insider, sec_events); 9 models x 8 portfolio shapes = 72 variants. Monthly rebalance, next-open fills, spread + slippage charged. '1st' = 2006-2014 (chooses), '2nd' = 2015-2026 (checks). Sharpe is measured only over days a variant holds positions.

**Chosen on 2006-2014 alone:** `equal_fundamental|all|zscore|beta-neutral`: net Sharpe 0.71 in the first period (1429 trading days), **0.22 in 2015-2026**.

For scale: the median variant's net Sharpe is 0.12 / 0.14, and the top five by first-period Sharpe average 0.60 / 0.04. The best second-period Sharpe of any variant is 0.36, but picking it would be choosing after seeing the answer.

Top ten by first-period net Sharpe:

| variant                                          |   days_1st |   net_sharpe_1st |   net_sharpe_2nd |   gross_sharpe_2nd |   net_ret_2nd |   vol_2nd |   max_dd_2nd |   turnover_yr_2nd |   beta_2nd |   ic_1st |   ic_2nd |
|:-------------------------------------------------|-----------:|-----------------:|-----------------:|-------------------:|--------------:|----------:|-------------:|------------------:|-----------:|---------:|---------:|
| equal_fundamental|all|zscore|beta-neutral        |       1429 |            0.711 |            0.222 |              0.349 |         0.006 |     0.025 |       -0.067 |             4.475 |     -0.011 |    0.022 |    0.009 |
| equal_all|all|zscore|dollar-neutral              |       2265 |            0.605 |           -0.039 |              0.195 |        -0.001 |     0.024 |       -0.109 |             8.109 |      0.018 |    0.019 |    0.005 |
| equal_fundamental|top300|zscore|beta-neutral     |       1429 |            0.569 |            0.205 |              0.267 |         0.007 |     0.035 |       -0.109 |             5.697 |     -0.016 |    0.022 |    0.009 |
| equal_all|all|zscore|beta-neutral                |       2265 |            0.553 |           -0.286 |             -0.004 |        -0.006 |     0.02  |       -0.111 |             8.142 |      0.001 |    0.019 |    0.005 |
| equal_all|all|quintile|dollar-neutral            |       2265 |            0.548 |            0.1   |              0.328 |         0.003 |     0.027 |       -0.099 |             8.954 |      0.02  |    0.019 |    0.005 |
| equal_all|all|quintile|beta-neutral              |       2265 |            0.427 |           -0.112 |              0.162 |        -0.003 |     0.023 |       -0.093 |             9.016 |      0.001 |    0.019 |    0.005 |
| equal_all|top300|quintile|dollar-neutral         |       2265 |            0.397 |            0.187 |              0.291 |         0.007 |     0.036 |       -0.096 |             9.921 |      0.018 |    0.019 |    0.005 |
| equal_fundamental|top300|quintile|dollar-neutral |       1429 |            0.387 |            0.344 |              0.402 |         0.014 |     0.04  |       -0.074 |             6.061 |      0.005 |    0.022 |    0.009 |
| equal_fundamental|top300|zscore|dollar-neutral   |       1429 |            0.369 |            0.212 |              0.27  |         0.008 |     0.037 |       -0.089 |             5.639 |     -0.001 |    0.022 |    0.009 |
| equal_fundamental|all|zscore|dollar-neutral      |       1429 |            0.36  |            0.191 |              0.301 |         0.005 |     0.029 |       -0.069 |             4.416 |      0.002 |    0.022 |    0.009 |

With the reversal book in 2015-2026 (2966 days): correlation -0.01; Sharpe 0.26 (this model), 0.16 (reversal), 0.30 (equal-risk blend; volatilities measured in-sample).

Every model, plain version (all stocks, z-score weights, dollar-neutral):

| variant                                     |   days_1st |   net_sharpe_1st |   net_sharpe_2nd |   gross_sharpe_2nd |   net_ret_2nd |   vol_2nd |   max_dd_2nd |   turnover_yr_2nd |   beta_2nd |   ic_1st |   ic_2nd |
|:--------------------------------------------|-----------:|-----------------:|-----------------:|-------------------:|--------------:|----------:|-------------:|------------------:|-----------:|---------:|---------:|
| equal_fundamental|all|zscore|dollar-neutral |       1429 |            0.36  |            0.191 |              0.301 |         0.005 |     0.029 |       -0.069 |             4.416 |      0.002 |    0.022 |    0.009 |
| equal_insider|all|zscore|dollar-neutral     |       2246 |            0.292 |           -0.211 |             -0.107 |        -0.01  |     0.047 |       -0.194 |             6.552 |      0.038 |    0.003 |    0.003 |
| equal_sec_events|all|zscore|dollar-neutral  |       2265 |           -0.053 |           -0.187 |              0.261 |        -0.003 |     0.016 |       -0.081 |            10.252 |      0.003 |    0.012 |    0.003 |
| equal_all|all|zscore|dollar-neutral         |       2265 |            0.605 |           -0.039 |              0.195 |        -0.001 |     0.024 |       -0.109 |             8.109 |      0.018 |    0.019 |    0.005 |
| ic_weighted|all|zscore|dollar-neutral       |       2265 |            0.058 |            0.073 |              0.235 |         0.003 |     0.039 |       -0.107 |             9.227 |     -0.018 |    0.011 |    0.002 |
| ridge_0.1|all|zscore|dollar-neutral         |       2265 |            0.166 |            0.222 |              0.32  |         0.008 |     0.038 |       -0.103 |             5.265 |      0.008 |    0.009 |    0.004 |
| ridge_1|all|zscore|dollar-neutral           |       2265 |            0.142 |            0.14  |              0.225 |         0.006 |     0.044 |       -0.128 |             5.3   |     -0     |    0.011 |    0.003 |
| ridge_10|all|zscore|dollar-neutral          |       2265 |            0.142 |            0.117 |              0.192 |         0.006 |     0.048 |       -0.147 |             5.111 |     -0.008 |    0.012 |    0.003 |
| gbm|all|zscore|dollar-neutral               |       2265 |            0.157 |            0.116 |              0.24  |         0.005 |     0.043 |       -0.134 |             7.519 |      0.009 |    0.006 |    0.001 |

Per-signal scorecard: `altdata.md`. All variants: `altmodels.csv`.

