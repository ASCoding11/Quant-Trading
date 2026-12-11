## Connections in the news

Links between stocks from articles that name them together, and links between news sources from which one reacts first. A = 2016-2021 (fixes directions), B = 2022-2026 (judges). Features are dated by the first open after the information was public.

**Network:** in 2026-12, 831 stocks had at least one link (5734 links, median 6 per stock); 80% of links join stocks in different price clusters.

### Stock-to-stock links

| feature                | target   |   names_per_day |    ic_A |     t_A |    ic_B |     t_B |   spread_bp_A |   spread_bp_B |
|:-----------------------|:---------|----------------:|--------:|--------:|--------:|--------:|--------------:|--------------:|
| news_peer_ret_1d       | next_1d  |           311.6 | -0.0072 | -2.7817 | -0.0007 | -0.2268 |       -1.0858 |       -1.2375 |
| news_peer_ret_1d       | next_5d  |           311.6 | -0.0052 | -0.8968 | -0.0045 | -0.6915 |       -8.0982 |       -3.2108 |
| news_peer_ret_1d       | next_20d |           311.6 | -0.0031 | -0.2822 | -0.0024 | -0.1947 |       -6.1563 |        0.3542 |
| news_peer_ret_5d       | next_1d  |           311.6 | -0.0041 | -1.5495 | -0.003  | -0.9738 |       -2.2466 |       -1.0141 |
| news_peer_ret_5d       | next_5d  |           311.6 | -0.0035 | -0.5991 | -0.0045 | -0.6995 |       -5.2784 |        0.954  |
| news_peer_ret_5d       | next_20d |           311.6 | -0.0061 | -0.5624 | -0.0061 | -0.4956 |      -12.0365 |       -3.2362 |
| news_peer_ret_21d      | next_1d  |           311.6 | -0.0033 | -1.2018 | -0.0042 | -1.4259 |       -1.2722 |       -0.6121 |
| news_peer_ret_21d      | next_5d  |           311.6 | -0.006  | -1.0165 | -0.0073 | -1.1868 |       -6.8534 |       -1.5122 |
| news_peer_ret_21d      | next_20d |           311.6 | -0.0185 | -1.698  | -0.004  | -0.3498 |      -37.5786 |       -6.151  |
| xcluster_peer_ret_5d   | next_1d  |           290.9 | -0.0017 | -1.0822 | -0.0001 | -0.0489 |       -1.0778 |        0.5998 |
| xcluster_peer_ret_5d   | next_5d  |           290.9 |  0.0008 |  0.213  |  0      |  0.0095 |       -0.7603 |        3.8618 |
| xcluster_peer_ret_5d   | next_20d |           290.9 | -0.0021 | -0.3093 | -0.0027 | -0.3914 |       -4.6526 |        6.0678 |
| larger_peer_ret_5d     | next_1d  |           300.8 | -0.0033 | -1.3674 | -0.0018 | -0.623  |       -1.5337 |       -0.5846 |
| larger_peer_ret_5d     | next_5d  |           300.8 | -0.0028 | -0.5377 | -0.0045 | -0.7543 |       -4.4314 |       -0.814  |
| larger_peer_ret_5d     | next_20d |           300.8 | -0.0055 | -0.5603 | -0.0056 | -0.4951 |      -11.9316 |       -1.2164 |
| placebo_peer_ret_5d    | next_1d  |           311.6 | -0.0004 | -0.3176 | -0.0019 | -1.4058 |       -0.2042 |       -0.1829 |
| placebo_peer_ret_5d    | next_5d  |           311.6 |  0.0009 |  0.3308 | -0.0028 | -0.8978 |        2.2146 |       -0.8999 |
| placebo_peer_ret_5d    | next_20d |           311.6 |  0.0032 |  0.6179 | -0.0039 | -0.6503 |        7.0813 |       -4.4622 |
| cluster_peer_ret_5d    | next_1d  |           476.4 | -0.0036 | -1.059  | -0.0064 | -1.298  |       -2.3147 |       -3.1515 |
| cluster_peer_ret_5d    | next_5d  |           476.4 | -0.0031 | -0.414  | -0.0089 | -0.872  |       -4.3409 |       -7.5371 |
| cluster_peer_ret_5d    | next_20d |           476.4 | -0.0035 | -0.2411 | -0.0074 | -0.3594 |       -9.5571 |      -16.5331 |
| news_peer_tone_5d      | next_1d  |           247.3 |  0.001  |  0.6239 | -0.0006 | -0.2773 |       -0.0179 |       -0.7531 |
| news_peer_tone_5d      | next_5d  |           247.3 | -0.0014 | -0.4039 | -0.0025 | -0.5565 |       -2.2966 |        0.5607 |
| news_peer_tone_5d      | next_20d |           247.3 | -0.0009 | -0.1257 |  0.0003 |  0.0284 |       -4.6621 |        6.3705 |
| news_peer_attention_5d | next_1d  |           311.2 | -0.002  | -1.3826 |  0.0035 |  2.2099 |       -0.9892 |        2.625  |
| news_peer_attention_5d | next_5d  |           311.2 | -0.0037 | -1.1838 |  0.0087 |  2.4238 |       -5.4508 |       13.4311 |
| news_peer_attention_5d | next_20d |           311.2 |  0      |  0.003  |  0.0151 |  2.098  |       -3.658  |       41.9108 |
| news_degree            | next_1d  |           311.7 | -0.0023 | -1.0157 |  0.0017 |  0.6512 |        0.216  |        0.6317 |
| news_degree            | next_5d  |           311.7 | -0.0017 | -0.372  |  0.0021 |  0.3596 |        1.6283 |        3.4877 |
| news_degree            | next_20d |           311.7 | -0.0013 | -0.1508 |  0.0024 |  0.236  |        7.0245 |       10.6939 |
| own_ret_5d             | next_1d  |           760.4 | -0.0116 | -5.6839 | -0.0088 | -1.7694 |       -7.2109 |       -5.5616 |
| own_ret_5d             | next_5d  |           760.4 | -0.0196 | -4.3177 | -0.0134 | -1.3862 |      -25.8365 |      -14.2051 |
| own_ret_5d             | next_20d |           760.4 | -0.0164 | -1.9517 | -0.0075 | -0.4198 |      -43.0953 |      -18.1838 |
| news_peer_gap_5d       | next_1d  |           311.6 |  0.0085 |  3.1725 |  0.0079 |  2.2032 |        5.913  |        5.3941 |
| news_peer_gap_5d       | next_5d  |           311.6 |  0.015  |  2.4722 |  0.0121 |  1.7607 |       19.7172 |       14.4614 |
| news_peer_gap_5d       | next_20d |           311.6 |  0.0143 |  1.3167 |  0.0041 |  0.3255 |       38.1768 |       11.3697 |

### Books after costs

Daily dollar-neutral books on a 5-day-smoothed signal, only for features with |t| >= 2 at 5 days in A, in the direction found in A.

**Chosen on A alone:** `news_peer_gap_5d` (+): net Sharpe 0.24 in 2016-2021, **-0.12 in 2022-2026** (gross 0.45, break-even cost 4.8 bp).

| feature          | direction   |   t_A_5d |   gross_sharpe_A |   net_sharpe_A |   gross_sharpe_B |   net_sharpe_B |   net_ret_B |   turnover_yr_B |   breakeven_bp_B |
|:-----------------|:------------|---------:|-----------------:|---------------:|-----------------:|---------------:|------------:|----------------:|-----------------:|
| news_peer_gap_5d | +           |    2.472 |            0.856 |          0.238 |            0.451 |         -0.12  |      -0.006 |          47.022 |            4.849 |
| own_ret_5d       | -           |   -4.318 |            0.66  |          0.196 |            0.368 |         -0.083 |      -0.007 |          57.493 |            5.213 |

