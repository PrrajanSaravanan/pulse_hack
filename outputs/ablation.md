| configuration | score | accuracy | wrong commits | earliness | searches/req |
|---|---|---|---|---|---|
| PULSE (safe preset, default) | 45.5 | 1.000 | 0 | 9.1% | 1.00 |
| - conditional stability wait | 46.4 | 1.000 | 7 | 14.5% | 1.00 |
| - correction-cue window | 38.6 | 1.000 | 20 | 8.8% | 1.00 |
| - pause (punctuation) wait | 44.2 | 1.000 | 4 | 9.2% | 1.00 |
| - risky-tail words | 45.2 | 1.000 | 2 | 9.8% | 1.00 |
| - budget-opener & size-confirmer guards | 45.3 | 1.000 | 2 | 9.9% | 1.00 |
| - all soft guards (unique match only) | 42.5 | 1.000 | 21 | 15.9% | 1.00 |
| learned guard only (GBM, threshold 0.99) | 43.7 | 1.000 | 1 | 6.8% | 1.00 |
| learned guard + rule vetoes (0.99) | 43.7 | 1.000 | 1 | 6.7% | 1.00 |
| aggressive preset | 46.4 | 1.000 | 7 | 14.5% | 1.00 |
| no early commit | 40.0 | 1.000 | 0 | 0.0% | 1.00 |
