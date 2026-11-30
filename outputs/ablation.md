| configuration | score | accuracy | wrong commits | earliness | searches/req |
|---|---|---|---|---|---|
| PULSE (safe preset, default) | 44.5 | 1.000 | 2 | 8.6% | 1.00 |
| - stability wait (min_stable=0) | 44.6 | 1.000 | 8 | 12.1% | 1.00 |
| - correction-cue window | 38.0 | 1.000 | 21 | 8.3% | 1.00 |
| - pause (punctuation) wait | 43.8 | 1.000 | 4 | 8.6% | 1.00 |
| - risky-tail words | 44.8 | 1.000 | 2 | 9.1% | 1.00 |
| - all soft guards (unique match only) | 42.5 | 1.000 | 21 | 15.9% | 1.00 |
| learned guard only (GBM, threshold 0.99) | 44.0 | 1.000 | 2 | 7.7% | 1.00 |
| learned guard + rule vetoes (0.99) | 44.0 | 1.000 | 2 | 7.7% | 1.00 |
| aggressive preset | 46.1 | 1.000 | 8 | 14.6% | 1.00 |
| no early commit | 40.0 | 1.000 | 0 | 0.0% | 1.00 |
