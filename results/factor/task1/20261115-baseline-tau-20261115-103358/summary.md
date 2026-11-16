# Task 1 baseline profile

run: `results/_smoke/task1/zero-shot-reason-v4/20261110-061504` (reason-v4, train_evolve, n=461)
MAE: 0.2603

| gold \ pred | 1 | 2 | 3 | 4 | 5 | recall |
|---|---|---|---|---|---|---|
| 1 | 209 | 4 | 2 | 0 | 0 | 0.972 |
| 2 | 12 | 10 | 4 | 0 | 0 | 0.385 |
| 3 | 3 | 12 | 44 | 41 | 2 | 0.431 |
| 4 | 0 | 5 | 15 | 87 | 7 | 0.763 |
| 5 | 0 | 0 | 0 | 1 | 3 | 0.750 |

gold dist: {'1': 215, '2': 26, '3': 102, '4': 114, '5': 4}
pred dist: {'1': 224, '2': 31, '3': 65, '4': 129, '5': 12}
noise floor: tau=50 / 461 (loss changed: 50), repeat MAE 0.282
