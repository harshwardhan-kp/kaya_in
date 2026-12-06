| Specialist | Mode | Split | Gold items | Finding class | Precision (all findings) | Precision (gold items only) | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 70 | deviate | 0.50 | 0.60 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.80 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | pipeline | seen | 22 | deviate | n/a | n/a | 0.00 | 0 / 0 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 2 / 9 |  |
| spec_compliance | pipeline | heldout | 23 | deviate | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 1 / 14 |  |
| spec_compliance | pipeline | heldout2 | 23 | deviate | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 3 / 12 |  |
| spec_compliance | pipeline | all | 138 | deviate | 0.50 | 0.60 | 0.25 | 3 / 3 / 9 | 32 / 129 |
|  |  |  |  | missing | 0.53 | 0.80 | 0.26 | 16 / 14 / 46 |  |
| spec_compliance | generic | dev | 70 | deviate | 0.00 | 0.00 | 0.00 | 0 / 3 / 9 | 12 / 61 |
|  |  |  |  | missing | 0.03 | 0.54 | 0.26 | 7 / 269 / 20 |  |
| spec_compliance | generic | seen | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 3 | 6 / 22 |
|  |  |  |  | missing | 0.05 | 0.60 | 0.33 | 3 / 61 / 6 |  |
| spec_compliance | generic | heldout | 23 | deviate | 0.00 | n/a | n/a | 0 / 3 / 0 | 7 / 23 |
|  |  |  |  | missing | 0.07 | 0.60 | 0.43 | 6 / 79 / 8 |  |
| spec_compliance | generic | heldout2 | 23 | deviate | 0.00 | n/a | n/a | 0 / 5 / 0 | 11 / 23 |
|  |  |  |  | missing | 0.08 | 0.89 | 0.67 | 8 / 98 / 4 |  |
| spec_compliance | generic | all | 138 | deviate | 0.00 | 0.00 | 0.00 | 0 / 13 / 12 | 36 / 129 |
|  |  |  |  | missing | 0.05 | 0.65 | 0.39 | 24 / 507 / 38 |  |
| spec_compliance | raw | dev | 70 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.11 | 3 / 810 / 24 |  |
| spec_compliance | raw | seen | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 3 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 167 / 9 |  |
| spec_compliance | raw | heldout | 23 | deviate | 0.00 | n/a | n/a | 0 / 15 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 298 / 14 |  |
| spec_compliance | raw | heldout2 | 23 | deviate | 0.00 | n/a | n/a | 0 / 4 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 274 / 12 |  |
| spec_compliance | raw | all | 138 | deviate | 0.00 | n/a | 0.00 | 0 / 24 / 12 | 3 / 129 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.05 | 3 / 1549 / 59 |  |
| bid_leveling | pipeline | dev | 54 | excluded | 0.70 | 0.70 | 0.91 | 21 / 9 / 2 | 41 / 54 |
|  |  |  |  | not_addressed | 0.82 | 0.82 | 1.00 | 14 / 3 / 0 |  |
| bid_leveling | pipeline | seen | 18 | excluded | 0.25 | 0.25 | 0.33 | 1 / 3 / 2 | 11 / 18 |
|  |  |  |  | not_addressed | 0.50 | 0.50 | 1.00 | 4 / 4 / 0 |  |
| bid_leveling | pipeline | heldout | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | pipeline | heldout2 | 27 | excluded | 0.60 | 0.60 | 0.50 | 3 / 2 / 3 | 15 / 27 |
|  |  |  |  | not_addressed | 0.50 | 0.50 | 1.00 | 10 / 10 / 0 |  |
| bid_leveling | pipeline | all | 99 | excluded | 0.64 | 0.64 | 0.78 | 25 / 14 / 7 | 67 / 99 |
|  |  |  |  | not_addressed | 0.62 | 0.62 | 1.00 | 28 / 17 / 0 |  |
| bid_leveling | raw | dev | 54 | excluded | 0.71 | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 0.30 | 1.00 | 14 / 33 / 0 |  |
| bid_leveling | raw | seen | 18 | excluded | n/a | n/a | 0.00 | 0 / 0 / 3 | 4 / 18 |
|  |  |  |  | not_addressed | 0.22 | 0.22 | 1.00 | 4 / 14 / 0 |  |
| bid_leveling | raw | heldout | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | raw | heldout2 | 27 | excluded | 0.00 | 0.00 | 0.00 | 0 / 1 / 6 | 10 / 27 |
|  |  |  |  | not_addressed | 0.38 | 0.38 | 1.00 | 10 / 16 / 0 |  |
| bid_leveling | raw | all | 99 | excluded | 0.62 | 0.62 | 0.16 | 5 / 3 / 27 | 33 / 99 |
|  |  |  |  | not_addressed | 0.31 | 0.31 | 1.00 | 28 / 63 / 0 |  |

Generic mode confidence calibration (uncapped confidence of matched gold items, rows correct / rows):

| Split | conf 0.0-0.5 | 0.5-0.7 | 0.7-1.0 |
|---|---|---|---|
| dev | 13 / 54 | 1 / 5 | 5 / 8 |
| seen | 0 / 11 | 3 / 3 | 3 / 3 |
| heldout | 2 / 13 | 4 / 7 | 1 / 1 |
| heldout2 | 3 / 13 | 6 / 7 | 2 / 2 |

Findings surfaced (generic mode). Before, every requirement row was a finding; now only comply and deviate rows are, and unclear and missing rows are one grouped handoff per pair:

| Split | Pairs | Requirement rows (old findings) | Findings now |
|---|---|---|---|
| dev | 10 | 1213 | 48 |
| seen | 3 | 296 | 28 |
| heldout | 3 | 309 | 16 |
| heldout2 | 3 | 509 | 30 |

Cap effect: with the PDF cap (0.55), rows at confidence >= 0.7 go from 14 to 0.
