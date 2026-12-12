## News and media vs stock moves: correlation scan

Every collected news / media dataset turned into per-stock daily features (dated by the first open after the information was public) and correlated with the stocks' moves (relative to the average stock); market-wide news themes against ETF returns. A = 2016/17-2021, B = 2022-2026. 'weaker half t' = the smaller |t| of the two halves (same sign required).

### Data collected

| dataset                    |    rows |   columns | first      | last       |   megabytes |
|:---------------------------|--------:|----------:|:-----------|:-----------|------------:|
| gdelt_theme_timelinetone   |    3583 |         3 | 2017-01-01 | 2026-12-10 |         0.1 |
| gdelt_theme_timelinevolraw |    3583 |        32 | 2017-01-01 | 2026-12-10 |         0.5 |
| gdelt_total_articles       |    3583 |         1 | 2017-01-01 | 2026-12-10 |         0.1 |
| hn_stories                 |  544959 |         6 |            |            |        33.6 |
| sec_filings                | 1736455 |         4 |            |            |        23.9 |
| sec_phrase_hits            |  496092 |         6 |            |            |         8.7 |
| wiki_extra_pageviews       |    4181 |       134 | 2015-07-01 | 2026-12-10 |         0.7 |

### Per-stock features

1200 feature-target pairs. |t| > 2 over the whole period: 342 (about 60 expected by luck). Same sign and |t| > 2 in both halves: 193 (about 1.6 expected by luck).

#### Predict the next move (tradable)

| source             | feature                          | target   |   names_per_day |    ic_A |     t_A |    ic_B |     t_B |   spread_bp_A |   spread_bp_B |   weaker_half_t |
|:-------------------|:---------------------------------|:---------|----------------:|--------:|--------:|--------:|--------:|--------------:|--------------:|----------------:|
| benzinga_headlines | headline:buyback                 | intraday |             0.7 |  0.006  |  5.172  |  0.0045 |  3.4275 |       26.6867 |       24.9052 |          3.4275 |
| benzinga_headlines | headline:ceo_change              | next_1d  |             0.2 | -0.005  | -3.1121 | -0.0077 | -4.3412 |      -34.716  |      -37.4326 |          3.1121 |
| benzinga_headlines | headline:ceo_change              | intraday |             0.2 | -0.005  | -3.0719 | -0.0075 | -4.1795 |      -26.7574 |      -35.7079 |          3.0719 |
| sec_filings        | sec_8k_5.02                      | intraday |             4.2 | -0.0023 | -2.9418 | -0.0071 | -7.1924 |       -3.549  |      -14.4956 |          2.9418 |
| benzinga_headlines | headline:buyback:last_5d         | intraday |             3.4 |  0.0025 |  2.8191 |  0.0031 |  2.9139 |        8.1978 |        9.8777 |          2.8191 |
| benzinga_headlines | headline:buyback                 | next_1d  |             0.7 |  0.005  |  4.3972 |  0.0036 |  2.7943 |       23.8183 |       22.3626 |          2.7943 |
| sec_phrases        | 8k_says:tender offer:last_5d     | intraday |             3.7 | -0.0026 | -2.8714 | -0.0027 | -2.7691 |       -3.0301 |       -4.1172 |          2.7691 |
| sec_filings        | sec_10q                          | next_1d  |             5.2 | -0.0028 | -2.7854 | -0.0036 | -2.7029 |       -4.1242 |      -11.189  |          2.7029 |
| sec_filings        | sec_10q                          | intraday |             5.2 | -0.0027 | -2.6283 | -0.0035 | -2.62   |       -4.4272 |       -7.0763 |          2.62   |
| sec_filings        | sec_8k_5.02                      | next_1d  |             4.2 | -0.0019 | -2.4277 | -0.0062 | -6.3139 |       -3.5342 |      -13.781  |          2.4277 |
| benzinga_headlines | headline:dividend_up             | next_1d  |             0.3 |  0.0037 |  2.3257 |  0.0031 |  2.2068 |       10.6635 |       17.9564 |          2.2068 |
| benzinga_headlines | headline:dividend_up             | intraday |             0.3 |  0.0035 |  2.1707 |  0.0041 |  2.9865 |       10.1267 |       18.0928 |          2.1707 |
| sec_filings        | sec_8k_5.02:last_5d              | intraday |            20.8 | -0.0016 | -2.1187 | -0.0045 | -4.7251 |       -0.5618 |       -3.2341 |          2.1187 |
| sec_filings        | sec_8k_5.02:last_5d              | next_1d  |            20.8 | -0.0016 | -2.0219 | -0.0034 | -3.5861 |       -0.6917 |       -2.5458 |          2.0219 |
| sec_filings        | sec_form144                      | next_1d  |             4.8 | -0.0034 | -2.0125 | -0.005  | -3.7295 |       -5.2339 |       -7.5519 |          2.0125 |
| benzinga_headlines | headline:deal:last_5d            | intraday |            17.5 | -0.0019 | -1.9113 | -0.0022 | -1.8769 |       -1.1114 |       -1.822  |          1.8769 |
| sec_phrases        | 8k_says:merger agreement:last_5d | intraday |             2.7 | -0.0017 | -1.8184 | -0.0035 | -3.6545 |       -2.1437 |       -7.1707 |          1.8184 |
| sec_phrases        | 8k_says:merger agreement:last_5d | next_5d  |             2.7 | -0.0038 | -1.8977 | -0.0038 | -1.805  |      -13.0096 |      -16.2993 |          1.805  |
| sec_phrases        | 8k_says:work stoppage:last_5d    | intraday |             0.9 | -0.0017 | -1.7387 | -0.0038 | -3.5126 |       -5.4695 |      -16.1479 |          1.7387 |
| benzinga_headlines | headline:halt                    | next_1d  |             0.2 | -0.0035 | -1.8354 | -0.0035 | -1.7303 |      -30.3401 |      -22.0718 |          1.7303 |
| sec_filings        | sec_13g:last_5d                  | next_1d  |            23   | -0.0016 | -1.8198 | -0.0025 | -1.7292 |       -1.8725 |       -3.647  |          1.7292 |
| sec_filings        | sec_10k                          | intraday |             1.7 |  0.0021 |  1.8166 |  0.0025 |  1.7185 |        5.4028 |       16.4605 |          1.7185 |
| benzinga_headlines | headline:buyback:last_5d         | next_1d  |             3.4 |  0.0019 |  2.1349 |  0.0017 |  1.6398 |        7.7268 |        6.8723 |          1.6398 |
| benzinga_headlines | headline:deal:last_5d            | next_1d  |            17.5 | -0.0017 | -1.6844 | -0.0019 | -1.6055 |       -0.942  |       -1.8834 |          1.6055 |
| sec_phrases        | 8k_says:merger agreement:last_5d | next_1d  |             2.7 | -0.0014 | -1.5775 | -0.0029 | -3.049  |       -2.0207 |       -6.395  |          1.5775 |

#### Predict the size of the next move (volatility)

| source             | feature                            | target      |   names_per_day |    ic_A |      t_A |    ic_B |      t_B |   spread_bp_A |   spread_bp_B |   weaker_half_t |
|:-------------------|:-----------------------------------|:------------|----------------:|--------:|---------:|--------:|---------:|--------------:|--------------:|----------------:|
| benzinga           | benzinga_articles:spike            | abs_next_1d |            40   |  0.0602 |  42.1418 |  0.0605 |  33.1146 |       44.5313 |       47.5629 |         33.1146 |
| benzinga           | benzinga_solo_articles:spike       | abs_next_1d |            35.2 |  0.0554 |  41.2701 |  0.0515 |  30.4308 |       42.599  |       40.5426 |         30.4308 |
| benzinga_headlines | headline:beat                      | abs_next_1d |             4.4 |  0.042  |  30.4218 |  0.0642 |  34.8119 |      100.819  |      146.162  |         30.4218 |
| benzinga           | benzinga_articles:level            | abs_next_1d |            77.7 |  0.0495 |  33.0725 |  0.057  |  28.9425 |      216.31   |      nan      |         28.9425 |
| benzinga_headlines | headline:miss                      | abs_next_1d |             2   |  0.0368 |  27.4682 |  0.0493 |  31.0339 |      123.254  |      159.81   |         27.4682 |
| benzinga           | benzinga_solo_articles:level       | abs_next_1d |            50.6 |  0.0526 |  38.3884 |  0.0484 |  26.9329 |      nan      |      nan      |         26.9329 |
| sec_filings        | sec_8k_7.01                        | abs_next_1d |             5.5 |  0.0276 |  31.2794 |  0.0298 |  26.2212 |       49.496  |       59.0994 |         26.2212 |
| benzinga_headlines | headline:beat:last_5d              | abs_next_1d |            20.9 |  0.0274 |  25.1354 |  0.0464 |  31.4238 |       32.1269 |       47.0333 |         25.1354 |
| benzinga_headlines | headline:miss:last_5d              | abs_next_1d |             9.6 |  0.0242 |  23.3358 |  0.0324 |  26.8497 |       41.4663 |       48.4186 |         23.3358 |
| benzinga           | benzinga_solo_articles:abnormal    | abs_next_1d |           384.7 |  0.0394 |  26.8235 |  0.0417 |  22.4736 |       23.4383 |       27.3955 |         22.4736 |
| benzinga           | benzinga_articles:abnormal         | abs_next_1d |           392.9 |  0.0352 |  24.6506 |  0.0402 |  21.2046 |       24.7286 |       30.4659 |         21.2046 |
| benzinga           | benzinga_articles:abnormal_5d      | abs_next_1d |           390   |  0.0341 |  28.5347 |  0.0317 |  20.0577 |       19.257  |       20.186  |         20.0577 |
| sec_filings        | sec_10q                            | abs_next_1d |             5.2 |  0.0196 |  19.7471 |  0.0302 |  21.5914 |       49.5076 |       78.5732 |         19.7471 |
| wikipedia          | wiki_views:level                   | abs_next_1d |            34.7 |  0.0213 |  20.0752 |  0.0239 |  19.1761 |      nan      |      nan      |         19.1761 |
| benzinga           | benzinga_solo_articles:abnormal_5d | abs_next_1d |           382.7 |  0.0382 |  33.1004 |  0.0287 |  18.9872 |       18.6303 |       17.2834 |         18.9872 |
| benzinga_headlines | headline:guidance_up               | abs_next_1d |             0.6 |  0.0291 |  19.3485 |  0.0337 |  18.7358 |      115.854  |      149.286  |         18.7358 |
| sec_filings        | sec_8k_7.01:last_5d                | abs_next_1d |            26.3 |  0.0212 |  25.0619 |  0.0195 |  18.617  |       16.1155 |       15.534  |         18.617  |
| sec_filings        | sec_424b:last_5d                   | abs_next_1d |            10.1 | -0.0167 | -17.3188 | -0.0227 | -19.0011 |      -16.1201 |      -25.3843 |         17.3188 |
| sec_phrases        | 8k_says:tariffs                    | abs_next_1d |             1.6 |  0.0198 |  16.5315 |  0.0255 |  20.3939 |       62.7433 |       72.1167 |         16.5315 |
| benzinga_headlines | headline:guidance_down             | abs_next_1d |             0.2 |  0.0306 |  16.3784 |  0.0328 |  18.0459 |      181.734  |      204.651  |         16.3784 |
| sec_phrases        | 8k_says:share repurchase program   | abs_next_1d |             1.1 |  0.0181 |  15.7919 |  0.0212 |  17.4758 |       60.9511 |       72.7477 |         15.7919 |
| benzinga_headlines | headline:pt_cut                    | abs_next_1d |             6.1 |  0.0165 |  15.6244 |  0.0212 |  17.3866 |       42.5335 |       27.2929 |         15.6244 |
| sec_filings        | sec_8k_8.01                        | abs_next_1d |             5   |  0.0129 |  16.1643 |  0.0135 |  14.0758 |       27.5337 |       34.6286 |         14.0758 |
| benzinga_headlines | headline:pt_cut:last_5d            | abs_next_1d |            24.5 |  0.0161 |  15.0186 |  0.02   |  13.7606 |       19.7914 |       11.327  |         13.7606 |
| sec_phrases        | 8k_says:tariffs:last_5d            | abs_next_1d |             7.9 |  0.013  |  13.7046 |  0.0187 |  17.7752 |       18.0061 |       20.2408 |         13.7046 |

#### Move together with the news (same window: descriptive, not tradable)

| source             | feature                      | target   |   names_per_day |    ic_A |      t_A |    ic_B |      t_B |   spread_bp_A |   spread_bp_B |   weaker_half_t |
|:-------------------|:-----------------------------|:---------|----------------:|--------:|---------:|--------:|---------:|--------------:|--------------:|----------------:|
| benzinga           | benzinga:tone                | past_1d  |            29.9 |  0.1687 |  64.2213 |  0.1257 |  42.1496 |      164.085  |      129.592  |         42.1496 |
| benzinga_headlines | headline:upgrade             | past_1d  |             5.6 |  0.0345 |  31.2248 |  0.0369 |  31.3131 |       70.741  |      103.615  |         31.2248 |
| benzinga_headlines | headline:downgrade           | past_1d  |             5.4 | -0.0318 | -26.9665 | -0.0316 | -25.2692 |      -71.3858 |     -106.68   |         25.2692 |
| benzinga           | benzinga:tone_change         | past_1d  |            33.1 |  0.094  |  25.3962 |  0.0771 |  21.8979 |       66.2519 |       66.4562 |         21.8979 |
| benzinga_headlines | headline:pt_raised           | past_1d  |             9   |  0.0313 |  26.6225 |  0.0307 |  20.5876 |       90.808  |       52.5695 |         20.5876 |
| benzinga_headlines | headline:pt_cut              | past_1d  |             6.1 | -0.0341 | -29.4986 | -0.0271 | -18.4376 |     -144.989  |      -55.9239 |         18.4376 |
| benzinga_headlines | headline:miss                | past_1d  |             2   | -0.0249 | -17.2015 | -0.0304 | -18.8849 |     -156.683  |     -179.276  |         17.2015 |
| benzinga_headlines | headline:deal                | past_1d  |             4   |  0.0245 |  24.775  |  0.0168 |  14.6013 |       56.3383 |       45.6514 |         14.6013 |
| benzinga_headlines | headline:upgrade:last_5d     | past_1d  |            22.6 |  0.0171 |  16.0817 |  0.0162 |  13.9344 |       18.1037 |       21.4796 |         13.9344 |
| benzinga_headlines | headline:buyback             | past_1d  |             0.7 |  0.0155 |  12.8205 |  0.0209 |  15.8381 |       62.7663 |      103.422  |         12.8205 |
| benzinga_headlines | headline:downgrade:last_5d   | past_1d  |            21.9 | -0.0157 | -14.3353 | -0.0147 | -12.1945 |      -16.2087 |      -23.5708 |         12.1945 |
| benzinga_headlines | headline:guidance_down       | past_1d  |             0.2 | -0.0298 | -13.7066 | -0.0274 | -12.0586 |     -336.643  |     -344.008  |         12.0586 |
| benzinga_headlines | headline:guidance_up         | past_1d  |             0.6 |  0.0227 |  13.5246 |  0.0225 |  11.2932 |      163.643  |      169.624  |         11.2932 |
| benzinga_headlines | headline:new_low             | past_1d  |             1.6 | -0.0255 | -11.3164 | -0.0362 | -11.1562 |      -96.0221 |     -134.856  |         11.1562 |
| benzinga_headlines | headline:beat                | past_1d  |             4.4 |  0.0161 |  12.0397 |  0.016  |  10.6019 |       66.2637 |       59.6127 |         10.6019 |
| benzinga_headlines | headline:miss:last_5d        | past_1d  |             9.6 | -0.0101 |  -9.1486 | -0.0122 |  -9.5679 |      -32.4332 |      -38.5506 |          9.1486 |
| benzinga           | benzinga_solo_articles:spike | past_1d  |            35.2 |  0.0135 |  12.4594 |  0.0114 |   8.9153 |        9.3522 |        8.0304 |          8.9153 |
| benzinga           | benzinga_articles:spike      | past_1d  |            40   |  0.0162 |  13.6689 |  0.0107 |   8.3644 |       10.6573 |        9.1482 |          8.3644 |
| benzinga_headlines | headline:buyback:last_5d     | past_1d  |             3.4 |  0.0072 |   7.4534 |  0.0096 |   8.7365 |       18.9921 |       25.5088 |          7.4534 |
| benzinga           | benzinga_solo_articles:level | past_1d  |            50.6 |  0.014  |  11.9004 |  0.0125 |   7.4389 |      nan      |      nan      |          7.4389 |
| benzinga_headlines | headline:pt_raised:last_5d   | past_1d  |            36   |  0.0143 |  11.0561 |  0.0147 |   7.3614 |       23.01   |       11.6704 |          7.3614 |
| benzinga_headlines | headline:pt_cut:last_5d      | past_1d  |            24.5 | -0.0149 | -12.0153 | -0.013  |  -6.9512 |      -33.9837 |      -12.9218 |          6.9512 |
| benzinga           | benzinga_articles:level      | past_1d  |            77.7 |  0.0172 |  11.5717 |  0.0128 |   6.7312 |      -11.3654 |      nan      |          6.7312 |
| benzinga_headlines | headline:new_high            | past_1d  |             3.7 |  0.0302 |  15.4467 |  0.0127 |   6.4418 |       69.0984 |       69.7604 |          6.4418 |
| benzinga_headlines | headline:offering            | past_1d  |             0.6 | -0.0114 |  -8.9746 | -0.0082 |  -6.4105 |      -80.1728 |      -61.9453 |          6.4105 |

### Market-wide news themes vs ETFs

5254 theme-asset-horizon pairs; same sign and |t| > 2 in both halves: 3 (about 6.8 expected by luck).

#### Predictive (from the next close on)

| feature                          | asset   | horizon   |   corr_A |     t_A |   corr_B |     t_B |   weaker_half_t |
|:---------------------------------|:--------|:----------|---------:|--------:|---------:|--------:|----------------:|
| 8k_says:FDA approval             | HYG     | next_1d   |  -0.0599 | -2.3118 |  -0.065  | -2.2888 |          2.2888 |
| 8k_says:tender offer             | UUP     | next_1d   |   0.0691 |  2.6666 |   0.0537 |  1.8917 |          1.8917 |
| 8k_says:class action             | HYG     | next_1d   |  -0.0598 | -2.3081 |  -0.0517 | -1.8223 |          1.8223 |
| 8k_says:complete response letter | HYG     | next_1d   |  -0.0471 | -1.8169 |  -0.0653 | -2.2982 |          1.8169 |
| news_share:rate hike             | HYG     | next_1d   |  -0.0487 | -1.715  |  -0.0471 | -1.6398 |          1.6398 |
| 8k_says:preliminary results      | HYG     | next_1d   |  -0.0643 | -2.4791 |  -0.0455 | -1.6017 |          1.6017 |
| 8k_says:going concern            | TLT     | next_1d   |  -0.0406 | -1.569  |  -0.0566 | -1.9934 |          1.569  |
| 8k_says:merger agreement         | HYG     | next_1d   |  -0.0385 | -1.4879 |  -0.0621 | -2.1862 |          1.4879 |
| 8k_says:covenant waiver          | HYG     | next_1d   |  -0.0385 | -1.478  |  -0.0621 | -2.1694 |          1.478  |
| news_share:terrorist attack      | GLD     | next_1d   |   0.0459 |  1.6167 |   0.0424 |  1.4774 |          1.4774 |
| 8k_says:material weakness        | HYG     | next_1d   |  -0.0416 | -1.6069 |  -0.0416 | -1.4644 |          1.4644 |
| 8k_says:Department of Justice    | HYG     | next_1d   |  -0.0713 | -2.7524 |  -0.0414 | -1.4595 |          1.4595 |
| 8k_says:work stoppage            | UUP     | next_1d   |   0.0615 |  2.3758 |   0.0409 |  1.4396 |          1.4396 |
| news_share:rate hike             | XLU     | next_1d   |  -0.0404 | -1.4232 |  -0.0543 | -1.8911 |          1.4232 |
| 8k_says:preliminary results      | HYG     | next_5d   |  -0.1047 | -1.8069 |  -0.0897 | -1.4109 |          1.4109 |
| news_share:Ukraine               | USO     | next_5d   |   0.1284 |  2.0208 |   0.0907 |  1.4099 |          1.4099 |
| news_share:election              | GLD     | next_5d   |  -0.0869 | -1.3672 |  -0.1412 | -2.1958 |          1.3672 |
| news_share:OPEC                  | ^VIX    | next_1d   |   0.0386 |  1.3583 |   0.0454 |  1.5825 |          1.3583 |
| 8k_says:share repurchase program | GLD     | next_1d   |  -0.0446 | -1.7203 |  -0.0382 | -1.3448 |          1.3448 |
| news_share:impeachment           | TLT     | next_1d   |  -0.0381 | -1.3398 |  -0.0608 | -2.1192 |          1.3398 |
| news_share:stimulus              | XLU     | next_1d   |  -0.052  | -1.8308 |  -0.0385 | -1.3392 |          1.3392 |
| 8k_says:tender offer             | HYG     | next_1d   |  -0.0337 | -1.3011 |  -0.0754 | -2.6543 |          1.3011 |
| 8k_says:subpoena                 | TLT     | next_1d   |  -0.0337 | -1.2999 |  -0.0536 | -1.8891 |          1.2999 |
| news_share:electric vehicle      | XLF     | next_1d   |   0.0369 |  1.2993 |   0.0392 |  1.3666 |          1.2993 |
| news_share:rate hike             | XLB     | next_1d   |  -0.0528 | -1.8592 |  -0.0373 | -1.2993 |          1.2993 |

#### Same day (descriptive)

| feature                            | asset   | horizon   |   corr_A |     t_A |   corr_B |     t_B |   weaker_half_t |
|:-----------------------------------|:--------|:----------|---------:|--------:|---------:|--------:|----------------:|
| hacker_news:stories                | ^VIX    | same_day  |   0.1101 |  4.2532 |   0.0847 |  2.9829 |          2.9829 |
| news_share:regulation              | ^VIX    | same_day  |  -0.0672 | -2.3655 |  -0.0636 | -2.2143 |          2.2143 |
| news_share:bankruptcy              | ^VIX    | same_day  |  -0.0535 | -1.8817 |  -0.0618 | -2.1544 |          1.8817 |
| 8k_says:class action               | HYG     | same_day  |  -0.0764 | -2.9498 |  -0.053  | -1.8659 |          1.8659 |
| 8k_says:going concern              | TLT     | same_day  |  -0.0473 | -1.8262 |  -0.0602 | -2.1211 |          1.8262 |
| 8k_says:reverse stock split        | UUP     | same_day  |   0.0604 |  2.3332 |   0.0504 |  1.7742 |          1.7742 |
| news_share:antitrust               | HYG     | same_day  |   0.0526 |  1.8499 |   0.0509 |  1.7736 |          1.7736 |
| hacker_news:stories                | HYG     | same_day  |  -0.0455 | -1.7563 |  -0.0852 | -3.0011 |          1.7563 |
| 8k_says:data breach                | USO     | same_day  |   0.0622 |  2.3972 |   0.0498 |  1.7535 |          1.7535 |
| news_share:supply chain            | TLT     | same_day  |   0.0619 |  2.1779 |   0.05   |  1.7423 |          1.7423 |
| news_share:bear market             | USO     | same_day  |  -0.0665 | -2.3404 |  -0.0495 | -1.725  |          1.725  |
| news_share:artificial intelligence | ^VIX    | same_day  |  -0.07   | -2.4618 |  -0.048  | -1.6725 |          1.6725 |
| news_share:artificial intelligence | HYG     | same_day  |   0.0517 |  1.8184 |   0.0476 |  1.6573 |          1.6573 |
| news_share:antitrust               | XLU     | same_day  |   0.0571 |  2.0108 |   0.0451 |  1.5725 |          1.5725 |
| 8k_says:complete response letter   | HYG     | same_day  |  -0.0491 | -1.8951 |  -0.0444 | -1.5647 |          1.5647 |
| 8k_says:tender offer               | UUP     | same_day  |   0.0388 |  1.4959 |   0.05   |  1.7617 |          1.4959 |
| news_share:default                 | ^VIX    | same_day  |  -0.0424 | -1.4916 |  -0.064  | -2.2299 |          1.4916 |
| news_share:stimulus                | ^VIX    | same_day  |  -0.0471 | -1.6563 |  -0.0424 | -1.4758 |          1.4758 |
| 8k_says:subpoena                   | TLT     | same_day  |  -0.0378 | -1.4583 |  -0.0691 | -2.4329 |          1.4583 |
| news_share:lockdown                | USO     | same_day  |  -0.0901 | -3.1694 |  -0.0415 | -1.4473 |          1.4473 |
| news_share:antitrust               | ^VIX    | same_day  |  -0.0935 | -3.2901 |  -0.0415 | -1.4473 |          1.4473 |
| 8k_says:going concern              | XLE     | same_day  |   0.0485 |  1.8719 |   0.0409 |  1.4393 |          1.4393 |
| news_tone_change:tariff            | ^VIX    | same_day  |   0.0402 |  1.4215 |   0.0446 |  1.5539 |          1.4215 |
| 8k_says:material weakness          | HYG     | same_day  |  -0.0613 | -2.3653 |  -0.0399 | -1.4052 |          1.4052 |
| 8k_says:tender offer               | HYG     | same_day  |  -0.0357 | -1.3796 |  -0.0557 | -1.9619 |          1.3796 |

