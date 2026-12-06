| Specialist | Mode | Split | Gold items | Finding class | Precision | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 48 | deviate | 1.00 | 0.60 | 3 / 0 / 2 | 32 / 42 |
|  |  |  |  | missing | 0.84 | 0.70 | 16 / 3 / 7 |  |
| spec_compliance | pipeline | heldout | 22 | deviate | 0.00 | 0.00 | 0 / 3 / 4 | 0 / 19 |
|  |  |  |  | missing | 0.00 | 0.00 | 0 / 5 / 4 |  |
| spec_compliance | pipeline | all | 70 | deviate | 0.50 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | raw | dev | 48 | deviate | 0.00 | 0.00 | 0 / 2 / 5 | 3 / 42 |
|  |  |  |  | missing | 0.01 | 0.13 | 3 / 422 / 20 |  |
| spec_compliance | raw | heldout | 22 | deviate | n/a | 0.00 | 0 / 0 / 4 | 0 / 19 |
|  |  |  |  | missing | 0.00 | 0.00 | 0 / 388 / 4 |  |
| spec_compliance | raw | all | 70 | deviate | 0.00 | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.11 | 3 / 810 / 24 |  |
| bid_leveling | pipeline | dev | 27 | excluded | 0.50 | 0.88 | 7 / 7 / 1 | 17 / 27 |
|  |  |  |  | not_addressed | 0.75 | 1.00 | 9 / 3 / 0 |  |
| bid_leveling | pipeline | heldout | 27 | excluded | 0.75 | 1.00 | 15 / 5 / 0 | 20 / 27 |
|  |  |  |  | not_addressed | 0.71 | 1.00 | 5 / 2 / 0 |  |
| bid_leveling | pipeline | all | 54 | excluded | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | raw | dev | 27 | excluded | n/a | 0.00 | 0 / 0 / 8 | 9 / 27 |
|  |  |  |  | not_addressed | 0.33 | 1.00 | 9 / 18 / 0 |  |
| bid_leveling | raw | heldout | 27 | excluded | 0.71 | 0.33 | 5 / 2 / 10 | 10 / 27 |
|  |  |  |  | not_addressed | 0.25 | 1.00 | 5 / 15 / 0 |  |
| bid_leveling | raw | all | 54 | excluded | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 1.00 | 14 / 33 / 0 |  |
