| Specialist | Mode | Split | Gold items | Finding class | Precision | Recall | TP / FP / FN | Status accuracy |
|---|---|---|---|---|---|---|---|---|
| spec_compliance | pipeline | dev | 70 | deviate | 0.50 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | pipeline | heldout | 0 | deviate | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | missing | n/a | n/a | 0 / 0 / 0 |  |
| spec_compliance | pipeline | all | 70 | deviate | 0.50 | 0.33 | 3 / 3 / 6 | 32 / 61 |
|  |  |  |  | missing | 0.67 | 0.59 | 16 / 8 / 11 |  |
| spec_compliance | generic | dev | 70 | deviate | 0.00 | 0.00 | 0 / 3 / 9 | 8 / 61 |
|  |  |  |  | missing | 0.01 | 0.15 | 4 / 272 / 23 |  |
| spec_compliance | generic | heldout | 0 | deviate | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | missing | n/a | n/a | 0 / 0 / 0 |  |
| spec_compliance | generic | all | 70 | deviate | 0.00 | 0.00 | 0 / 3 / 9 | 8 / 61 |
|  |  |  |  | missing | 0.01 | 0.15 | 4 / 272 / 23 |  |
| spec_compliance | raw | dev | 70 | deviate | 0.00 | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.11 | 3 / 810 / 24 |  |
| spec_compliance | raw | heldout | 0 | deviate | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | missing | n/a | n/a | 0 / 0 / 0 |  |
| spec_compliance | raw | all | 70 | deviate | 0.00 | 0.00 | 0 / 2 / 9 | 3 / 61 |
|  |  |  |  | missing | 0.00 | 0.11 | 3 / 810 / 24 |  |
| bid_leveling | pipeline | dev | 54 | excluded | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | pipeline | heldout | 0 | excluded | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | pipeline | all | 54 | excluded | 0.65 | 0.96 | 22 / 12 / 1 | 37 / 54 |
|  |  |  |  | not_addressed | 0.74 | 1.00 | 14 / 5 / 0 |  |
| bid_leveling | raw | dev | 54 | excluded | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 1.00 | 14 / 33 / 0 |  |
| bid_leveling | raw | heldout | 0 | excluded | n/a | n/a | 0 / 0 / 0 | 0 / 0 |
|  |  |  |  | not_addressed | n/a | n/a | 0 / 0 / 0 |  |
| bid_leveling | raw | all | 54 | excluded | 0.71 | 0.22 | 5 / 2 / 18 | 19 / 54 |
|  |  |  |  | not_addressed | 0.30 | 1.00 | 14 / 33 / 0 |  |
