# Stage 2: gold [3, 4] -> level >= 4? (n=216, 114 positive)

OOF accuracy: tree 0.6991  logistic 0.7361  majority 0.5278  baseline 0.7176
balanced accuracy: {'tree': 0.7056, 'logistic': 0.7381, 'baseline': 0.7103}
McNemar tree vs each baseline (GO needs every p < 0.05): 20261110-061504 acc 0.7083 tree-only 40 base-only 42 p=0.91216; 20261115-103226 acc 0.6991 tree-only 44 base-only 44 p=1.0; 20261115-103358 acc 0.7037 tree-only 42 base-only 43 p=1.0; majority acc 0.7176 tree-only 40 base-only 44 p=0.74364
placebo (100 shuffles): mean 0.4962, p95 0.5601851851851852
per fold: {0: {'n': 44, 'depth': 2, 'tree': 0.6136, 'baseline': 0.7045}, 1: {'n': 44, 'depth': 5, 'tree': 0.6591, 'baseline': 0.6818}, 2: {'n': 38, 'depth': 2, 'tree': 0.6579, 'baseline': 0.6316}, 3: {'n': 43, 'depth': 5, 'tree': 0.7442, 'baseline': 0.7674}, 4: {'n': 47, 'depth': 4, 'tree': 0.8085, 'baseline': 0.7872}}
**NO-GO**
