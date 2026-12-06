| Specialist | Mode | Split | Gold items | Finding class | Precision (all findings) | Precision (gold items only) | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 70 | deviate | 0.50 | 0.60 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.80 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | pipeline | heldout | 22 | deviate | n/a | n/a | 0.00 | 0 / 0 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 2 / 9 |  |
| spec_compliance | pipeline | all | 92 | deviate | 0.50 | 0.60 | 0.25 | 3 / 3 / 9 | 32 / 83 |
|  |  |  |  | missing | 0.62 | 0.80 | 0.44 | 16 / 10 / 20 |  |
| spec_compliance | generic | dev | 70 | deviate | 0.00 | 0.00 | 0.00 | 0 / 3 / 9 | 12 / 61 |
|  |  |  |  | missing | 0.03 | 0.54 | 0.26 | 7 / 268 / 20 |  |
| spec_compliance | generic | heldout | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 3 | 6 / 22 |
|  |  |  |  | missing | 0.05 | 0.60 | 0.33 | 3 / 61 / 6 |  |
| spec_compliance | generic | all | 92 | deviate | 0.00 | 0.00 | 0.00 | 0 / 5 / 12 | 18 / 83 |
|  |  |  |  | missing | 0.03 | 0.56 | 0.28 | 10 / 329 / 26 |  |
| spec_compliance | raw | dev | 70 | deviate | 0.00 | n/a | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.11 | 3 / 810 / 24 |  |
| spec_compliance | raw | heldout | 22 | deviate | 0.00 | n/a | 0.00 | 0 / 3 / 3 | 0 / 22 |
|  |  |  |  | missing | 0.00 | n/a | 0.00 | 0 / 167 / 9 |  |
| spec_compliance | raw | all | 92 | deviate | 0.00 | n/a | 0.00 | 0 / 5 / 12 | 3 / 83 |
|  |  |  |  | missing | 0.00 | 0.19 | 0.08 | 3 / 977 / 33 |  |
| bid_leveling | pipeline | dev | 54 | excluded | 0.65 | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | pipeline | heldout | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | pipeline | all | 54 | excluded | 0.65 | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | raw | dev | 54 | excluded | 0.71 | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 0.30 | 1.00 | 14 / 33 / 0 |  |
| bid_leveling | raw | heldout | 0 | excluded | n/a | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | raw | all | 54 | excluded | 0.71 | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 0.30 | 1.00 | 14 / 33 / 0 |  |
