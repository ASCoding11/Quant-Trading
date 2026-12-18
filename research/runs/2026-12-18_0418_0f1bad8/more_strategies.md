## More strategies: calendar and flow effects, crypto trend, the MAX effect

Fixed rules from the literature, nothing fitted. Net of costs (SPY 1 bp, crypto 10 bp per unit traded, stocks the per-stock cost panel). Periods: 2006-2014 / 2015-2026; crypto 2016-2020 / 2021-2026. `days_in` = days with a position.

FOMC statement days found: 173.

| strategy             |   sharpe_1st |   ret_1st |   max_dd_1st |   days_in_1st |   sharpe_2nd |   ret_2nd |   max_dd_2nd |   days_in_2nd |   corr_with_spy |
|:---------------------|-------------:|----------:|-------------:|--------------:|-------------:|----------:|-------------:|--------------:|----------------:|
| spy_buy_hold         |        0.466 |     0.099 |       -0.552 |          2258 |        0.775 |     0.137 |       -0.337 |          3002 |           1     |
| spy_pre_fomc         |        0.937 |     0.04  |       -0.035 |           144 |        0.148 |     0.005 |       -0.078 |           186 |           0.182 |
| spy_pre_holiday      |        0.301 |     0.01  |       -0.051 |           162 |        0.398 |     0.01  |       -0.074 |           225 |           0.144 |
| spy_opex_week        |        0.279 |     0.031 |       -0.288 |           638 |       -0.054 |    -0.004 |       -0.324 |           844 |           0.49  |
| spy_halloween        |        0.546 |     0.077 |       -0.366 |          1117 |        0.457 |     0.065 |       -0.337 |          1482 |           0.737 |
| stock_bond_month_end |        0.53  |     0.038 |       -0.09  |           648 |        0.71  |     0.039 |       -0.068 |           864 |           0.121 |
| max_effect           |       -0.484 |    -0.046 |       -0.398 |          2265 |       -0.692 |    -0.059 |       -0.575 |          3007 |          -0.387 |
| btc_buy_hold         |        1.504 |     1.125 |       -0.834 |          1826 |        0.413 |     0.236 |       -0.766 |          2177 |         nan     |
| btc_weekend          |        0.475 |     0.155 |       -0.48  |           783 |       -0.065 |    -0.013 |       -0.386 |           933 |         nan     |
| btc_trend_20         |        1.997 |     1.038 |       -0.4   |          1171 |        0.392 |     0.147 |       -0.646 |          1201 |         nan     |
| btc_trend_50         |        1.775 |     0.994 |       -0.585 |          1167 |        0.955 |     0.368 |       -0.572 |          1195 |         nan     |
| eth_trend_20         |        1.375 |     0.918 |       -0.615 |           619 |        0.684 |     0.362 |       -0.504 |          1157 |         nan     |

### A calendar sleeve (books chosen on 2006-2014, equal risk, 10% vol)

| portfolio                                                                            |   sharpe_1st |   ret_1st |   max_dd_1st |   days_in_1st |   sharpe_2nd |   ret_2nd |   max_dd_2nd |   days_in_2nd |   corr_with_spy |
|:-------------------------------------------------------------------------------------|-------------:|----------:|-------------:|--------------:|-------------:|----------:|-------------:|--------------:|----------------:|
| calendar sleeve (spy_pre_fomc, spy_pre_holiday, spy_halloween, stock_bond_month_end) |        1.035 |     0.104 |       -0.107 |          1500 |        0.799 |     0.063 |       -0.153 |          2002 |           0.568 |

