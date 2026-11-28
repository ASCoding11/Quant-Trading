## News sentiment vs the stock's past performance

Benzinga articles (headline + summary, at most 3 tagged stocks) scored by word-list tone plus signed headline events; each stock-day's score uses only news out by 9:25 New York, traded from the official open. Returns are relative to the average stock. Directions fixed on 2016-2021 (|t| >= 2), judged on 2022-2026; book costs 5 bp per round trip.

### The books

| target   | period                 |   rules |   days_0bp |   bp_day_0bp |   sharpe_0bp |   bp_day_5bp |   sharpe_5bp |
|:---------|:-----------------------|--------:|-----------:|-------------:|-------------:|-------------:|-------------:|
| intraday | train                  |       3 |       1511 |         5.21 |         1.59 |         0.21 |         0.06 |
| intraday | test                   |       3 |       1231 |         0.99 |         0.36 |        -4.01 |        -1.48 |
| intraday | train (sentiment only) |       0 |       1511 |         2.44 |         1.05 |        -2.56 |        -1.09 |
| intraday | test (sentiment only)  |       0 |       1231 |         0.46 |         0.22 |        -4.54 |        -2.21 |
| hold_5d  | train                  |       0 |          0 |       nan    |       nan    |       nan    |       nan    |
| hold_5d  | test                   |       0 |          0 |       nan    |       nan    |       nan    |       nan    |
| hold_5d  | train (sentiment only) |       0 |       1511 |         1.49 |         0.13 |         0.49 |         0.04 |
| hold_5d  | test (sentiment only)  |       0 |       1227 |        -0.34 |        -0.03 |        -1.34 |        -0.14 |

### Cells: sentiment x past performance

| past     | past_tercile   | sentiment   | target   |   names_per_day |   days_train |   days_test |   bp_train |   t_train |   bp_test |   t_test |
|:---------|:---------------|:------------|:---------|----------------:|-------------:|------------:|-----------:|----------:|----------:|---------:|
| past_1d  | loser          | negative    | hold_5d  |           14.61 |         1492 |        1226 |       8.89 |     -1.06 |      1.89 |     0.7  |
| past_1d  | middle         | negative    | hold_5d  |            9.54 |         1453 |        1221 |      -6.11 |     -0.16 |     -0.13 |     0.81 |
| past_1d  | winner         | negative    | hold_5d  |           10.12 |         1460 |        1221 |      -6.16 |      0.3  |     16.8  |     1.76 |
| past_1d  | loser          | positive    | hold_5d  |           19.64 |         1506 |        1226 |       6.76 |      0.19 |      7.46 |     0.85 |
| past_1d  | middle         | positive    | hold_5d  |           18.79 |         1502 |        1226 |       4.13 |      0.75 |      2.28 |     1.21 |
| past_1d  | winner         | positive    | hold_5d  |           26.18 |         1510 |        1227 |      -1.95 |     -0.11 |     -4.79 |    -0.23 |
| past_21d | loser          | negative    | hold_5d  |           17.4  |         1488 |        1226 |       9.73 |      0.04 |      9.92 |     1.71 |
| past_21d | middle         | negative    | hold_5d  |            9.93 |         1460 |        1221 |      -9.2  |     -1.97 |      3.91 |     1.48 |
| past_21d | winner         | negative    | hold_5d  |            6.94 |         1458 |        1216 |     -12.09 |     -1.24 |      3.22 |    -0.12 |
| past_21d | loser          | positive    | hold_5d  |           15.67 |         1503 |        1227 |      15.16 |      0.61 |      2.01 |    -0.89 |
| past_21d | middle         | positive    | hold_5d  |           19.89 |         1508 |        1226 |       2.23 |      0.19 |      3.26 |     1.4  |
| past_21d | winner         | positive    | hold_5d  |           29.05 |         1508 |        1226 |      -8.78 |     -0.52 |     -2.25 |     0.53 |
| past_1d  | loser          | negative    | intraday |           14.61 |         1492 |        1230 |       1.98 |      0.64 |      1.57 |     0.62 |
| past_1d  | middle         | negative    | intraday |            9.54 |         1453 |        1225 |      -2.01 |     -0.7  |      1.13 |     0.5  |
| past_1d  | winner         | negative    | intraday |           10.12 |         1460 |        1225 |      -8.43 |     -2.16 |      5.99 |     2.18 |
| past_1d  | loser          | positive    | intraday |           19.64 |         1506 |        1230 |       4.15 |      1.78 |      3.22 |     1.52 |
| past_1d  | middle         | positive    | intraday |           18.79 |         1502 |        1230 |       4.94 |      2.78 |      4.68 |     2.71 |
| past_1d  | winner         | positive    | intraday |           26.18 |         1510 |        1231 |      -0.27 |     -0.13 |     -0.32 |    -0.17 |
| past_21d | loser          | negative    | intraday |           17.4  |         1488 |        1230 |       0.32 |      0.1  |      3.08 |     1.3  |
| past_21d | middle         | negative    | intraday |            9.93 |         1460 |        1225 |      -4.36 |     -1.43 |      5.02 |     2.11 |
| past_21d | winner         | negative    | intraday |            6.94 |         1458 |        1220 |      -2.97 |     -0.81 |     -7.89 |    -2.25 |
| past_21d | loser          | positive    | intraday |           15.67 |         1503 |        1231 |       4.3  |      1.71 |      5.41 |     2.39 |
| past_21d | middle         | positive    | intraday |           19.89 |         1508 |        1230 |       4.96 |      2.61 |     -0.33 |    -0.19 |
| past_21d | winner         | positive    | intraday |           29.05 |         1508 |        1230 |       1.17 |      0.52 |      0.95 |     0.49 |

3 cells pass on the training years; 1 keep their sign on the test years.