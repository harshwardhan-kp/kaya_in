| Specialist | Mode | Split | Gold items | Finding class | Precision (all findings) | Precision (gold items only) | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 70 | deviate | 0.50 | 0.60 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.80 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | pipeline | seen | 22 | deviate | n/a | n/a | 0.00 | 0 / 0 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 2 / 9 |  |
| spec_compliance | pipeline | heldout | 23 | deviate | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 1 / 14 |  |
| spec_compliance | pipeline | all | 115 | deviate | 0.50 | 0.60 | 0.25 | 3 / 3 / 9 | 32 / 106 |
|  |  |  |  | missing | 0.59 | 0.80 | 0.32 | 16 / 11 / 34 |  |
| spec_compliance | generic | dev | 70 | deviate | 0.00 | 0.00 | 0.00 | 0 / 3 / 9 | 12 / 61 |
|  |  |  |  | missing | 0.03 | 0.54 | 0.26 | 7 / 269 / 20 |  |
| spec_compliance | generic | seen | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 3 | 6 / 22 |
|  |  |  |  | missing | 0.05 | 0.60 | 0.33 | 3 / 60 / 6 |  |
| spec_compliance | generic | heldout | 23 | deviate | 0.00 | n/a | n/a | 0 / 3 / 0 | 7 / 23 |
|  |  |  |  | missing | 0.07 | 0.60 | 0.43 | 6 / 77 / 8 |  |
| spec_compliance | generic | all | 115 | deviate | 0.00 | 0.00 | 0.00 | 0 / 8 / 12 | 25 / 106 |
|  |  |  |  | missing | 0.04 | 0.57 | 0.32 | 16 / 406 / 34 |  |
| spec_compliance | raw | dev | 70 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.11 | 3 / 810 / 24 |  |
| spec_compliance | raw | seen | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 3 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 167 / 9 |  |
| spec_compliance | raw | heldout | 23 | deviate | 0.00 | n/a | n/a | 0 / 15 / 0 | 0 / 23 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 298 / 14 |  |
| spec_compliance | raw | all | 115 | deviate | 0.00 | n/a | 0.00 | 0 / 20 / 12 | 3 / 106 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.06 | 3 / 1275 / 47 |  |
| bid_leveling | pipeline | dev | 54 | excluded | 0.65 | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | pipeline | seen | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | pipeline | heldout | 18 | excluded | 0.20 | 0.20 | 0.33 | 1 / 4 / 2 | 5 / 18 |
|  |  |  |  | not_addressed | 0.31 | 0.31 | 1.00 | 4 / 9 / 0 |  |
| bid_leveling | pipeline | all | 72 | excluded | 0.59 | 0.59 | 0.88 | 23 / 16 / 3 | 42 / 72 |
|  |  |  |  | not_addressed | 0.56 | 0.56 | 1.00 | 18 / 14 / 0 |  |
| bid_leveling | raw | dev | 54 | excluded | 0.71 | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 0.30 | 1.00 | 14 / 33 / 0 |  |
| bid_leveling | raw | seen | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | raw | heldout | 18 | excluded | n/a | n/a | 0.00 | 0 / 0 / 3 | 4 / 18 |
|  |  |  |  | not_addressed | 0.22 | 0.22 | 1.00 | 4 / 14 / 0 |  |
| bid_leveling | raw | all | 72 | excluded | 0.71 | 0.71 | 0.19 | 5 / 2 / 21 | 23 / 72 |
|  |  |  |  | not_addressed | 0.28 | 0.28 | 1.00 | 18 / 47 / 0 |  |

Generic mode confidence calibration (uncapped confidence of matched gold items, rows correct / rows):

| Split | conf 0.0-0.5 | 0.5-0.7 | 0.7-1.0 |
|---|---|---|---|
| dev | 13 / 54 | 1 / 5 | 5 / 8 |
| seen | 0 / 11 | 3 / 3 | 3 / 3 |
| heldout | 2 / 13 | 4 / 7 | 1 / 1 |

Cap effect: with the PDF cap (0.55), rows at confidence >= 0.7 go from 12 to 0.
