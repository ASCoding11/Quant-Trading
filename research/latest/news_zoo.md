## News and media vs stock moves: correlation scan

Every collected news / media dataset turned into per-stock daily features (dated by the first open after the information was public) and correlated with the stocks' moves (relative to the average stock); market-wide news themes against ETF returns. A = 2016/17-2021, B = 2022-2026. 'weaker half t' = the smaller |t| of the two halves (same sign required).

### Data collected

| dataset                      |    rows |   columns | first      | last       |   megabytes |
|:-----------------------------|--------:|----------:|:-----------|:-----------|------------:|
| gdelt_company_timelinevolraw |    3585 |       347 | 2017-01-01 | 2026-12-13 |         1.7 |
| gdelt_theme_timelinetone     |    3585 |        92 | 2017-01-01 | 2026-12-13 |         2.3 |
| gdelt_theme_timelinevolraw   |    3585 |        92 | 2017-01-01 | 2026-12-13 |         1.1 |
| gdelt_total_articles         |    3583 |         1 | 2017-01-01 | 2026-12-10 |         0.1 |
| hn_stories                   |  545341 |         6 |            |            |        36.1 |
| sec_filings                  | 1745487 |         4 |            |            |        24   |
| sec_phrase_hits              |  496219 |         6 |            |            |         8.7 |
| tv_theme_timelinevol         |    2841 |        92 | 2017-01-01 | 2024-10-11 |         1.5 |
| wiki_extra_pageviews         |    4182 |       137 | 2015-07-01 | 2026-12-11 |         0.7 |

### Per-stock features

1224 feature-target pairs. |t| > 2 over the whole period: 358 (about 61 expected by luck). Same sign and |t| > 2 in both halves: 198 (about 1.6 expected by luck).

#### Predict the next move (tradable)

| source             | feature                          | target   |   names_per_day |    ic_A |     t_A |    ic_B |     t_B |   spread_bp_A |   spread_bp_B |   weaker_half_t |
|:-------------------|:---------------------------------|:---------|----------------:|--------:|--------:|--------:|--------:|--------------:|--------------:|----------------:|
| benzinga_headlines | headline:buyback                 | intraday |             0.7 |  0.006  |  5.1719 |  0.0045 |  3.4275 |       26.6868 |       24.9052 |          3.4275 |
| benzinga_headlines | headline:ceo_change              | next_1d  |             0.2 | -0.005  | -3.1124 | -0.0077 | -4.3417 |      -34.716  |      -37.4326 |          3.1124 |
| benzinga_headlines | headline:ceo_change              | intraday |             0.2 | -0.005  | -3.072  | -0.0075 | -4.1795 |      -26.7574 |      -35.7079 |          3.072  |
| sec_filings        | sec_8k_5.02                      | intraday |             4.3 | -0.0023 | -2.8822 | -0.0072 | -7.1971 |       -3.2926 |      -14.1626 |          2.8822 |
| benzinga_headlines | headline:buyback:last_5d         | intraday |             3.4 |  0.0025 |  2.8192 |  0.0031 |  2.9139 |        8.1978 |        9.8777 |          2.8192 |
| benzinga_headlines | headline:buyback                 | next_1d  |             0.7 |  0.005  |  4.397  |  0.0036 |  2.7944 |       23.8183 |       22.3626 |          2.7944 |
| sec_phrases        | 8k_says:tender offer:last_5d     | intraday |             3.7 | -0.0026 | -2.8716 | -0.0027 | -2.7691 |       -3.0301 |       -4.1172 |          2.7691 |
| sec_filings        | sec_10q                          | next_1d  |             5.3 | -0.0028 | -2.762  | -0.0035 | -2.6682 |       -4.0887 |      -10.8535 |          2.6682 |
| sec_filings        | sec_10q                          | intraday |             5.3 | -0.0026 | -2.5682 | -0.0035 | -2.5711 |       -4.4006 |       -6.6681 |          2.5682 |
| sec_filings        | sec_8k_5.02                      | next_1d  |             4.3 | -0.0019 | -2.4081 | -0.0063 | -6.3826 |       -3.3196 |      -13.6004 |          2.4081 |
| benzinga_headlines | headline:dividend_up             | next_1d  |             0.3 |  0.0037 |  2.3255 |  0.0031 |  2.2067 |       10.6635 |       17.9564 |          2.2067 |
| benzinga_headlines | headline:dividend_up             | intraday |             0.3 |  0.0035 |  2.1707 |  0.0041 |  2.9865 |       10.1267 |       18.0928 |          2.1707 |
| sec_filings        | sec_8k_5.02:last_5d              | intraday |            20.9 | -0.0017 | -2.1514 | -0.0045 | -4.7184 |       -0.5428 |       -3.1079 |          2.1514 |
| sec_filings        | sec_8k_5.02:last_5d              | next_1d  |            20.9 | -0.0017 | -2.1061 | -0.0033 | -3.5873 |       -0.6973 |       -2.4281 |          2.1061 |
| sec_filings        | sec_form144                      | next_1d  |             4.8 | -0.0032 | -1.951  | -0.0051 | -3.8546 |       -4.9    |       -7.6225 |          1.951  |
| benzinga_headlines | headline:deal:last_5d            | intraday |            17.5 | -0.0019 | -1.9112 | -0.0022 | -1.8769 |       -1.1114 |       -1.822  |          1.8769 |
| sec_phrases        | 8k_says:merger agreement:last_5d | intraday |             2.7 | -0.0017 | -1.8184 | -0.0035 | -3.6544 |       -2.1437 |       -7.1707 |          1.8184 |
| sec_phrases        | 8k_says:merger agreement:last_5d | next_5d  |             2.7 | -0.0038 | -1.8978 | -0.0038 | -1.805  |      -13.0096 |      -16.2993 |          1.805  |
| sec_phrases        | 8k_says:work stoppage:last_5d    | intraday |             0.9 | -0.0017 | -1.7388 | -0.0038 | -3.5126 |       -5.4695 |      -16.1479 |          1.7388 |
| sec_filings        | sec_13g:last_5d                  | next_1d  |            23.2 | -0.0016 | -1.7952 | -0.0025 | -1.7369 |       -1.9436 |       -3.5704 |          1.7369 |
| benzinga_headlines | headline:halt                    | next_1d  |             0.2 | -0.0035 | -1.8353 | -0.0035 | -1.7305 |      -30.3402 |      -22.0718 |          1.7305 |
| gdelt_news         | gdelt_news:abnormal_5d           | next_20d |           121   | -0.0113 | -1.6672 | -0.0104 | -1.6891 |      -10.3495 |       -9.6932 |          1.6672 |
| benzinga_headlines | headline:buyback:last_5d         | next_1d  |             3.4 |  0.0019 |  2.1348 |  0.0017 |  1.6398 |        7.7268 |        6.8723 |          1.6398 |
| gdelt_news         | gdelt_news:level                 | intraday |           107.1 |  0.005  |  1.6297 |  0.0059 |  2.0253 |      nan      |      nan      |          1.6297 |
| benzinga_headlines | headline:deal:last_5d            | next_1d  |            17.5 | -0.0017 | -1.6845 | -0.0019 | -1.6055 |       -0.942  |       -1.8834 |          1.6055 |

#### Predict the size of the next move (volatility)

| source             | feature                            | target      |   names_per_day |    ic_A |      t_A |    ic_B |      t_B |   spread_bp_A |   spread_bp_B |   weaker_half_t |
|:-------------------|:-----------------------------------|:------------|----------------:|--------:|---------:|--------:|---------:|--------------:|--------------:|----------------:|
| benzinga           | benzinga_articles:spike            | abs_next_1d |            40   |  0.0602 |  42.1419 |  0.0605 |  33.1146 |       44.5313 |       47.5629 |         33.1146 |
| benzinga           | benzinga_solo_articles:spike       | abs_next_1d |            35.2 |  0.0554 |  41.2694 |  0.0515 |  30.4309 |       42.599  |       40.5426 |         30.4309 |
| benzinga_headlines | headline:beat                      | abs_next_1d |             4.4 |  0.042  |  30.4216 |  0.0642 |  34.8118 |      100.819  |      146.162  |         30.4216 |
| benzinga           | benzinga_articles:level            | abs_next_1d |            77.7 |  0.0495 |  33.0723 |  0.057  |  28.9423 |      216.31   |      nan      |         28.9423 |
| benzinga_headlines | headline:miss                      | abs_next_1d |             2   |  0.0368 |  27.4681 |  0.0493 |  31.0338 |      123.254  |      159.81   |         27.4681 |
| benzinga           | benzinga_solo_articles:level       | abs_next_1d |            50.6 |  0.0526 |  38.388  |  0.0484 |  26.9328 |      nan      |      nan      |         26.9328 |
| sec_filings        | sec_8k_7.01                        | abs_next_1d |             5.6 |  0.0279 |  31.56   |  0.0297 |  26.2127 |       50.114  |       58.8812 |         26.2127 |
| benzinga_headlines | headline:beat:last_5d              | abs_next_1d |            20.9 |  0.0274 |  25.1355 |  0.0464 |  31.4237 |       32.1269 |       47.0333 |         25.1355 |
| benzinga_headlines | headline:miss:last_5d              | abs_next_1d |             9.6 |  0.0242 |  23.3357 |  0.0324 |  26.8498 |       41.4663 |       48.4185 |         23.3357 |
| benzinga           | benzinga_solo_articles:abnormal    | abs_next_1d |           384.7 |  0.0394 |  26.8234 |  0.0417 |  22.4736 |       23.4383 |       27.3955 |         22.4736 |
| benzinga           | benzinga_articles:abnormal         | abs_next_1d |           392.9 |  0.0352 |  24.6503 |  0.0402 |  21.2046 |       24.7286 |       30.4659 |         21.2046 |
| sec_filings        | sec_10q                            | abs_next_1d |             5.3 |  0.0198 |  20.0855 |  0.0302 |  21.7494 |       49.3106 |       77.7694 |         20.0855 |
| benzinga           | benzinga_articles:abnormal_5d      | abs_next_1d |           390   |  0.0341 |  28.534  |  0.0317 |  20.0578 |       19.257  |       20.186  |         20.0578 |
| gdelt_news         | gdelt_news:level                   | abs_next_1d |           107.1 | -0.0626 | -31.7824 | -0.0396 | -19.6597 |      nan      |      nan      |         19.6597 |
| benzinga           | benzinga_solo_articles:abnormal_5d | abs_next_1d |           382.7 |  0.0382 |  33.0996 |  0.0287 |  18.9874 |       18.6303 |       17.2834 |         18.9874 |
| benzinga_headlines | headline:guidance_up               | abs_next_1d |             0.6 |  0.0291 |  19.349  |  0.0337 |  18.7362 |      115.854  |      149.286  |         18.7362 |
| sec_filings        | sec_8k_7.01:last_5d                | abs_next_1d |            26.5 |  0.0218 |  25.8067 |  0.0193 |  18.4491 |       16.4835 |       15.3977 |         18.4491 |
| gdelt_news         | gdelt_news:abnormal                | abs_next_1d |           121.3 |  0.0281 |  18.5892 |  0.0272 |  17.9578 |        6.1671 |       10.736  |         17.9578 |
| wikipedia          | wiki_views:level                   | abs_next_1d |            35.4 |  0.0214 |  20.0801 |  0.0221 |  17.4265 |      nan      |      nan      |         17.4265 |
| sec_filings        | sec_424b:last_5d                   | abs_next_1d |            10.1 | -0.0167 | -17.3349 | -0.0227 | -18.9655 |      -16.1265 |      -25.3133 |         17.3349 |
| sec_phrases        | 8k_says:tariffs                    | abs_next_1d |             1.6 |  0.0198 |  16.5321 |  0.0255 |  20.3942 |       62.7433 |       72.1167 |         16.5321 |
| benzinga_headlines | headline:guidance_down             | abs_next_1d |             0.2 |  0.0306 |  16.3784 |  0.0328 |  18.046  |      181.734  |      204.651  |         16.3784 |
| sec_phrases        | 8k_says:share repurchase program   | abs_next_1d |             1.1 |  0.0181 |  15.7919 |  0.0212 |  17.4759 |       60.9511 |       72.7477 |         15.7919 |
| benzinga_headlines | headline:pt_cut                    | abs_next_1d |             6.1 |  0.0165 |  15.6241 |  0.0212 |  17.3865 |       42.5335 |       27.2929 |         15.6241 |
| sec_filings        | sec_8k_8.01                        | abs_next_1d |             5.1 |  0.0134 |  16.7292 |  0.0139 |  14.3864 |       28.2788 |       35.2592 |         14.3864 |

#### Move together with the news (same window: descriptive, not tradable)

| source             | feature                      | target   |   names_per_day |    ic_A |      t_A |    ic_B |      t_B |   spread_bp_A |   spread_bp_B |   weaker_half_t |
|:-------------------|:-----------------------------|:---------|----------------:|--------:|---------:|--------:|---------:|--------------:|--------------:|----------------:|
| benzinga           | benzinga:tone                | past_1d  |            29.9 |  0.1687 |  64.2218 |  0.1257 |  42.1496 |      164.085  |      129.592  |         42.1496 |
| benzinga_headlines | headline:upgrade             | past_1d  |             5.6 |  0.0345 |  31.2245 |  0.0369 |  31.3126 |       70.741  |      103.615  |         31.2245 |
| benzinga_headlines | headline:downgrade           | past_1d  |             5.4 | -0.0318 | -26.966  | -0.0316 | -25.2696 |      -71.3858 |     -106.68   |         25.2696 |
| benzinga           | benzinga:tone_change         | past_1d  |            33.1 |  0.094  |  25.3963 |  0.0771 |  21.8975 |       66.2519 |       66.4562 |         21.8975 |
| benzinga_headlines | headline:pt_raised           | past_1d  |             9   |  0.0313 |  26.6225 |  0.0307 |  20.5875 |       90.808  |       52.5695 |         20.5875 |
| benzinga_headlines | headline:pt_cut              | past_1d  |             6.1 | -0.0341 | -29.4986 | -0.0271 | -18.4373 |     -144.989  |      -55.9239 |         18.4373 |
| benzinga_headlines | headline:miss                | past_1d  |             2   | -0.0249 | -17.2016 | -0.0304 | -18.8851 |     -156.683  |     -179.276  |         17.2016 |
| benzinga_headlines | headline:deal                | past_1d  |             4   |  0.0245 |  24.7747 |  0.0168 |  14.601  |       56.3383 |       45.6514 |         14.601  |
| benzinga_headlines | headline:upgrade:last_5d     | past_1d  |            22.6 |  0.0171 |  16.0816 |  0.0162 |  13.9343 |       18.1037 |       21.4796 |         13.9343 |
| benzinga_headlines | headline:buyback             | past_1d  |             0.7 |  0.0155 |  12.8205 |  0.0209 |  15.8381 |       62.7663 |      103.422  |         12.8205 |
| benzinga_headlines | headline:downgrade:last_5d   | past_1d  |            21.9 | -0.0157 | -14.335  | -0.0147 | -12.1947 |      -16.2087 |      -23.5708 |         12.1947 |
| benzinga_headlines | headline:guidance_down       | past_1d  |             0.2 | -0.0298 | -13.7066 | -0.0274 | -12.0586 |     -336.643  |     -344.008  |         12.0586 |
| benzinga_headlines | headline:guidance_up         | past_1d  |             0.6 |  0.0227 |  13.5247 |  0.0225 |  11.2932 |      163.643  |      169.624  |         11.2932 |
| benzinga_headlines | headline:new_low             | past_1d  |             1.6 | -0.0255 | -11.3164 | -0.0362 | -11.1563 |      -96.0221 |     -134.856  |         11.1563 |
| benzinga_headlines | headline:beat                | past_1d  |             4.4 |  0.0161 |  12.0395 |  0.016  |  10.6017 |       66.2637 |       59.6127 |         10.6017 |
| benzinga_headlines | headline:miss:last_5d        | past_1d  |             9.6 | -0.0101 |  -9.1486 | -0.0122 |  -9.568  |      -32.4332 |      -38.5506 |          9.1486 |
| benzinga           | benzinga_solo_articles:spike | past_1d  |            35.2 |  0.0135 |  12.4594 |  0.0114 |   8.9154 |        9.3522 |        8.0304 |          8.9154 |
| benzinga           | benzinga_articles:spike      | past_1d  |            40   |  0.0162 |  13.6686 |  0.0107 |   8.3644 |       10.6573 |        9.1482 |          8.3644 |
| benzinga_headlines | headline:buyback:last_5d     | past_1d  |             3.4 |  0.0072 |   7.4532 |  0.0096 |   8.7367 |       18.9921 |       25.5088 |          7.4532 |
| benzinga           | benzinga_solo_articles:level | past_1d  |            50.6 |  0.014  |  11.9005 |  0.0125 |   7.4387 |      nan      |      nan      |          7.4387 |
| benzinga_headlines | headline:pt_raised:last_5d   | past_1d  |            36   |  0.0143 |  11.0559 |  0.0147 |   7.3613 |       23.01   |       11.6704 |          7.3613 |
| benzinga_headlines | headline:pt_cut:last_5d      | past_1d  |            24.5 | -0.0149 | -12.0152 | -0.013  |  -6.9512 |      -33.9837 |      -12.9218 |          6.9512 |
| benzinga           | benzinga_articles:level      | past_1d  |            77.7 |  0.0172 |  11.5714 |  0.0128 |   6.7309 |      -11.3654 |      nan      |          6.7309 |
| benzinga_headlines | headline:new_high            | past_1d  |             3.7 |  0.0302 |  15.4465 |  0.0127 |   6.4419 |       69.0984 |       69.7604 |          6.4419 |
| benzinga_headlines | headline:offering            | past_1d  |             0.6 | -0.0114 |  -8.9749 | -0.0082 |  -6.4105 |      -80.1728 |      -61.9453 |          6.4105 |

### Market-wide news themes vs ETFs

28684 theme-asset-horizon pairs; same sign and |t| > 2 in both halves: 13 (about 37.3 expected by luck).

#### Predictive (from the next close on)

| feature                                  | asset   | horizon   |   corr_A |     t_A |   corr_B |     t_B |   weaker_half_t |
|:-----------------------------------------|:--------|:----------|---------:|--------:|---------:|--------:|----------------:|
| news_share:layoffs                       | USO     | next_1d   |  -0.0907 | -3.1913 |  -0.0861 | -2.9989 |          2.9989 |
| 8k_says:FDA approval                     | HYG     | next_1d   |  -0.0599 | -2.3118 |  -0.065  | -2.2888 |          2.2888 |
| news_tone:volatility                     | ^VIX    | next_5d   |   0.143  |  2.2687 |   0.2218 |  3.4496 |          2.2687 |
| news_share:unemployment                  | USO     | next_1d   |  -0.0887 | -3.1212 |  -0.0602 | -2.0959 |          2.0959 |
| tv_airtime:sanctions                     | USO     | next_1d   |   0.0618 |  2.1748 |   0.0775 |  2.049  |          2.049  |
| news_share:stock rally                   | XLI     | next_1d   |   0.0567 |  1.9949 |   0.0706 |  2.4573 |          1.9949 |
| tv_airtime:acquisition                   | USO     | next_1d   |   0.0754 |  2.6533 |   0.0749 |  1.9789 |          1.9789 |
| news_tone_change:credit rating           | XLP     | next_1d   |   0.0634 |  2.2385 |   0.0563 |  1.9611 |          1.9611 |
| news_tone:jobs report                    | QQQ     | next_1d   |  -0.0628 | -2.2282 |  -0.0557 | -1.9416 |          1.9416 |
| news_tone_change:artificial intelligence | HYG     | next_1d   |  -0.0574 | -2.0289 |  -0.0557 | -1.9396 |          1.9396 |
| news_tone_change:consumer confidence     | XLI     | next_1d   |   0.0547 |  1.9318 |   0.0846 |  2.9454 |          1.9318 |
| news_tone:credit rating                  | XLP     | next_1d   |   0.0544 |  1.9279 |   0.0552 |  1.9242 |          1.9242 |
| news_share:semiconductor                 | ^VIX    | next_1d   |   0.0661 |  2.3262 |   0.0544 |  1.893  |          1.893  |
| 8k_says:tender offer                     | UUP     | next_1d   |   0.0691 |  2.6666 |   0.0537 |  1.8917 |          1.8917 |
| news_share:Federal Reserve               | USO     | next_1d   |  -0.0536 | -1.8849 |  -0.057  | -1.9855 |          1.8849 |
| news_tone_change:Iran                    | IWM     | next_1d   |   0.0531 |  1.8763 |   0.0601 |  2.0919 |          1.8763 |
| tv_airtime:stimulus                      | XLU     | next_1d   |  -0.0532 | -1.8729 |  -0.0753 | -1.9904 |          1.8729 |
| news_tone:jobs report                    | ^VIX    | next_5d   |   0.1175 |  1.863  |   0.1197 |  1.8608 |          1.8608 |
| news_share:jobs report                   | TLT     | next_1d   |  -0.0536 | -1.8873 |  -0.053  | -1.8443 |          1.8443 |
| news_share:stock rally                   | ^VIX    | next_1d   |  -0.0522 | -1.8369 |  -0.0822 | -2.8617 |          1.8369 |
| news_share:volatility                    | ^VIX    | next_5d   |  -0.1159 | -1.8236 |  -0.1397 | -2.1719 |          1.8236 |
| 8k_says:class action                     | HYG     | next_1d   |  -0.0598 | -2.3081 |  -0.0517 | -1.8223 |          1.8223 |
| news_share:bubble                        | XLB     | next_1d   |   0.0712 |  2.5064 |   0.0523 |  1.8209 |          1.8209 |
| 8k_says:complete response letter         | HYG     | next_1d   |  -0.0471 | -1.817  |  -0.0653 | -2.2982 |          1.817  |
| news_share:semiconductor                 | XLK     | next_1d   |  -0.0715 | -2.5141 |  -0.0522 | -1.8169 |          1.8169 |

#### Same day (descriptive)

| feature                        | asset   | horizon   |   corr_A |     t_A |   corr_B |     t_B |   weaker_half_t |
|:-------------------------------|:--------|:----------|---------:|--------:|---------:|--------:|----------------:|
| news_share:volatility          | ^VIX    | same_day  |  -0.0846 | -2.9765 |  -0.0971 | -3.3826 |          2.9765 |
| hacker_news:stories            | ^VIX    | same_day  |   0.1101 |  4.2532 |   0.0843 |  2.9701 |          2.9701 |
| news_share:acquisition         | HYG     | same_day  |   0.0824 |  2.898  |   0.0804 |  2.801  |          2.801  |
| news_share:acquisition         | ^VIX    | same_day  |  -0.1084 | -3.8149 |  -0.0681 | -2.3715 |          2.3715 |
| news_share:regulation          | ^VIX    | same_day  |  -0.0672 | -2.3655 |  -0.0636 | -2.2143 |          2.2143 |
| news_tone:bull market          | ^VIX    | same_day  |   0.059  |  2.0928 |   0.1276 |  4.4448 |          2.0928 |
| news_tone_change:downgrade     | XLU     | same_day  |   0.0592 |  2.0925 |   0.0786 |  2.7403 |          2.0925 |
| news_tone_change:acquisition   | HYG     | same_day  |   0.0574 |  2.0275 |   0.0699 |  2.4356 |          2.0275 |
| news_tone:volatility           | ^VIX    | same_day  |   0.0553 |  1.9621 |   0.0855 |  2.9792 |          1.9621 |
| tv_airtime:stock market crash  | XLU     | same_day  |  -0.0557 | -1.9608 |  -0.097  | -2.5659 |          1.9608 |
| news_share:short seller        | GLD     | same_day  |  -0.0557 | -1.9599 |  -0.0669 | -2.332  |          1.9599 |
| news_share:cryptocurrency      | UUP     | same_day  |  -0.0738 | -2.5983 |  -0.0562 | -1.9582 |          1.9582 |
| tv_airtime:drought             | IWM     | same_day  |   0.066  |  2.3236 |   0.0739 |  1.9536 |          1.9536 |
| news_tone:downgrade            | XLU     | same_day  |   0.0544 |  1.93   |   0.0667 |  2.324  |          1.93   |
| news_tone:rate hike            | ^VIX    | same_day  |   0.0652 |  2.3141 |   0.0554 |  1.9289 |          1.9289 |
| tv_airtime:tax cut             | IWM     | same_day  |  -0.0584 | -2.0569 |  -0.0718 | -1.8979 |          1.8979 |
| news_tone:Federal Reserve      | ^VIX    | same_day  |   0.0531 |  1.8849 |   0.0629 |  2.1913 |          1.8849 |
| news_tone:Taiwan               | XLI     | same_day  |   0.0609 |  2.1588 |   0.054  |  1.8818 |          1.8818 |
| news_share:bankruptcy          | ^VIX    | same_day  |  -0.0535 | -1.8817 |  -0.0618 | -2.1544 |          1.8817 |
| tv_airtime:cryptocurrency      | GLD     | same_day  |   0.058  |  2.0415 |   0.0711 |  1.8796 |          1.8796 |
| news_share:acquisition         | XLB     | same_day  |   0.0533 |  1.8766 |   0.0611 |  2.1289 |          1.8766 |
| news_share:merger              | ^VIX    | same_day  |  -0.0532 | -1.8732 |  -0.0661 | -2.3031 |          1.8732 |
| news_tone_change:credit rating | XLV     | same_day  |   0.0528 |  1.8666 |   0.0558 |  1.9428 |          1.8666 |
| 8k_says:class action           | HYG     | same_day  |  -0.0764 | -2.9497 |  -0.053  | -1.8659 |          1.8659 |
| news_tone:Taiwan               | IWM     | same_day  |   0.0603 |  2.1381 |   0.0536 |  1.8659 |          1.8659 |

