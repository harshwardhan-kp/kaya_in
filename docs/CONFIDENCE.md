# How confidence is computed

Confidence is a number from 0 to 1 attached to every finding and every specialist result. **It is a hand-set heuristic score, not a calibrated probability**, with one exception (lead time, below). Each rule is in code, so you can read exactly what moves it.

| Specialist | Rule (see the file) |
|---|---|
| prequal | 0.90, minus 0.15 per unknown criterion, minus 0.30 if a finding has no source. Floor 0.1. (`prequal.py`) |
| spec_compliance | Per row: 0.95 for a clear comply/deviate, 0.40 for unclear, 0.85 for "missing", scaled by how well the matched text scored (0.7 to 1.0). Result is derived from the rows. (`spec_compliance.py`) |
| bid_leveling | Starts at 0.90 for the recommended bid. 0.50 if the top two leveled bids are within the close-call threshold, 0.55 if only one bid is eligible. Minus 0.10 if scope gaps were priced from other bids, minus 0.10 for escalation / liquidated-damages / conditional lead-time clauses, minus 0.05 if prequal is missing or flagged. (`bid_leveling.py`) |
| lead_time | 0.5 + min(n,30)/100 minus 0.4 x relative spread of p10..p90. Clamped 0.2 to 0.9. (`lead_time.py`) |
| delivery_risk | 0.35 + n_history/30, capped 0.9; capped 0.5 when the history pool is thin. (`delivery_risk.py`) |
| discovery | 0.85 if a registry candidate is judged equivalent, else 0.40. (`discovery.py`) |
| award memo | Starts from the bid-leveling confidence, capped at (lead-time confidence + 0.2, floor 0.3), and capped at 0.60 whenever any high-severity risk is listed. (`workflow.py`) |

## Calibration check

`evals/lead_time_backtest.py` walks forward through each purchase history, predicts every order from earlier deliveries only, and checks whether the real lead time fell inside the stated p10 to p90 band (nominal 80%).

Result on the synthetic sample data (`evals/lead_time_backtest.json`):

| dataset | orders tested | inside p10..p90 | below p10 | above p90 |
|---|---|---|---|---|
| alpha | 35 | 54% | 0 | 16 |
| bravo | 22 | 82% | 2 | 2 |

Reading: on bravo the band is about right. On alpha the band is **too narrow**: lead times are lengthening in that dataset, and a walk-forward predictor only sees orders already delivered, so it under-predicts. Foreman's own trend driver flags the lengthening, but the band does not widen for it yet. Treat alpha confidence as optimistic. This is the known weakness, not fixed. The other specialists have no calibration check yet because the sample data has no ground truth for them.
