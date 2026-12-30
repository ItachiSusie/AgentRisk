"""A leakage-controlled intervention experiment with separate fit, predict and score stages."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import numpy as np
import sklearn
import scipy

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'src')]
from experiments.intervention_lab import run, posterior
from experiments.intervention_lab.run import store, check, digest, groups, by_id, cohorts, SIZES
from experiments.fixed_level.qwen import DIGESTS

OLD = run.HERE
RUN = '20261230-policy-posterior-v1'
ANALYSIS = Path('results/analysis/intervention-lab')/RUN
HERE = ROOT/ANALYSIS


def freeze(write):
    hashes = json.loads((OLD/'frozen.json').read_text())['files']
    for name,h in hashes.items():
        check(digest(ROOT/name)==h, 'Changed previous result: '+name)
    for file in (HERE/'sources.jsonl',HERE/'protocol.md',ROOT/'data/raw/train.jsonl',
                 *[Path(__file__).with_name(x) for x in ('learn.py','posterior.py','learning_inputs.py')]):
        hashes[str(file.relative_to(ROOT))]=digest(file)
    packages = dict(numpy=np.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__)
    store(HERE/'design.json',dict(run_id=RUN,files=hashes,packages=packages,
          representation={p.name:h for p,h in DIGESTS.items()}),write)


def vectors(folder,ids):
    for p,h in DIGESTS.items():
        check(digest(folder/p.name)==h, 'Changed text source: '+p.name)
    meta=json.loads((folder/'meta.json').read_text())
    for split,h in meta['data_sha256'].items():
        check(digest(ROOT/'data/raw'/(split+'.jsonl'))==h, 'Changed source data')
    with np.load(folder/'features.npz',allow_pickle=False) as z:
        index = {str(i):k for k,i in enumerate(z['ids'])}
        check(len(index)==len(z['ids']) and set(ids) <=index.keys(), 'Incomplete text representations')
        take=[index[i] for i in ids]
        h=z['h'][take,1:].astype(float)*z['norm_weight'].astype(float)
        x=z['x'][take,1:].astype(float)
    return [a[:,k] for a in (h,x) for k in range(3)]


def plans(tables,manifest,folds):
    train=set(tables['train'])
    gate=set(tables['gate'])
    yield 'gate',sorted(train-gate),sorted(gate)
    yield 'dev',sorted(train),sorted(tables['dev'])
    for f in range(5):
        target={i for i in train if folds[i]==f}
        yield 'train',sorted(train-target),sorted(target)


def infer(cache,write):
    tables,manifest,folds=cohorts()
    X=by_id(HERE/'sources.jsonl')
    ids=sorted(X)
    check(set(ids)==tables['dev'].keys()|tables['train'].keys(),'Representation mismatch')
    index={i:k for k,i in enumerate(ids)}
    enc=vectors(cache,ids)
    controls={s:json.loads((OLD/s/'predictions.json').read_text()) for s in tables}
    train=by_id(ROOT/'data/raw/train.jsonl')
    all_rows={s:{} for s in tables}
    trace={s:[] for s in tables}
    for s,fit,test in plans(tables,manifest,folds):
        check(not groups(fit,manifest) & groups(test,manifest), 'Same scenario in fit and test')
        check(set(fit) <= tables['train'].keys() and not set(test)&all_rows[s].keys(),'Invalid fold order')
        # Only fit labels enter the estimator. No retrieval outputs are predictors.
        targets=[{k:train[i][k] for k in ('risk_severity','risk_domains','risk_drivers')} for i in fit]
        lev=[tables[s][i]['risk_severity'] for i in test]
        take=[index[i] for i in fit+test]
        probs=posterior.predict(targets,[X[i] for i in fit],[X[i] for i in test],lev,[a[take] for a in enc])
        trace[s].append(dict(fit=fit,test=test))
        for k,i in enumerate(test):
            ctrl={n:controls[s][i][n] for n in ('base','replay','strong','judge')}
            selected=posterior.choose({name:p[k] for name,p in probs.items()},ctrl['base'],ctrl['judge'])
            check(ctrl['base']==X[i]['plain'],'Different anchor')
            all_rows[s][i]={**ctrl,**selected}
    hashes={}
    for s,x in all_rows.items():
        check(tables[s].keys()==x.keys(),'Coverage')
        store(HERE/s/'folds.json',trace[s],write)
        store(HERE/s/'predictions.json',x,write)
        hashes[s]=digest(HERE/s/'predictions.json')
    store(HERE/'predictions_sha256.json',hashes,write)


def score(write):
    _,manifest,folds=cohorts()
    hashes=json.loads((HERE/'predictions_sha256.json').read_text())
    # Reuse the v1 evaluator unchanged, switching its output namespace only for this call.
    original=run.RUN,run.ANALYSIS,run.HERE
    try:
        run.RUN,run.ANALYSIS,run.HERE=RUN,ANALYSIS,HERE
        with TemporaryDirectory() as tmp:
            for s,n in SIZES.items():
                path=HERE/s/'predictions.json'
                check(hashes[s]==digest(path),'Prediction drift')
                rows=json.loads(path.read_text())
                check(len(rows)==n,'Incomplete predictions')
                run.stage(s,rows,manifest,folds,write,ROOT if write else Path(tmp))
    finally:
        run.RUN,run.ANALYSIS,run.HERE=original


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,default=ROOT/'cache/joint-vs-separate')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--freeze',action='store_true')
    modes.add_argument('--predict',action='store_true')
    modes.add_argument('--score',action='store_true')
    args=parser.parse_args()
    freeze(args.freeze)
    if args.freeze:
        print('Design frozen',RUN)
    elif args.predict:
        infer(args.cache,True)
        print('Predictions saved',RUN)
    elif args.score:
        score(True)
    else:
        infer(args.cache,False)
        score(False)
        print('Verified',RUN)
