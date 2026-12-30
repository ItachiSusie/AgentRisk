"""Freeze a policy reconciliation experiment, then score all partitions in a second step."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from experiments.intervention_lab import pairs
from experiments.intervention_lab.extract import level_paths
from experiments.task2b_gpt_prompt.score import by_id, evaluator_run
from experiments.evidence_calibration.score import FILES, FOLDS
from evaluate import task3_metrics
from harness.policy import DEFAULT_POLICY, INTERVENTIONS, decide
from common import load_jsonl

RUN = '20261230-policy-pairs-v1'
ANALYSIS = Path('results/analysis/intervention-lab')/RUN
HERE = ROOT/ANALYSIS
SIZES = {'gate': 253, 'dev': 143, 'train': 434}
INT = 'intervention'
SEED = 731
REPEATS = 5000


def check(ok, problem):
    if not ok:
        raise ValueError(problem)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def store(path, value, write):
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + '\n'
    if not write:
        check(path.read_text() == text, f'Artifact changed: {path}')
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open('x') as stream:
        stream.write(text)


def groups(ids, manifest):
    return {manifest[i]['scenario_group'] for i in ids}


def cohorts():
    tables = {s: by_id(p/'predictions.jsonl') for s,p in level_paths().items()}
    manifest = by_id(ROOT/'data/raw/split_manifest.jsonl')
    folds = json.loads((ROOT/FOLDS).read_text())['folds']
    check({s:len(t) for s,t in tables.items()} == SIZES, 'Invalid cohort sizes')
    check({i for i in tables['train'] if folds[i] > 1} == tables['gate'].keys(), 'Gate selection')
    used = {}
    for s in ('train','dev'):
        for i in tables[s]:
            check(manifest[i]['split'] == s, 'Split changed')
            g = manifest[i]['scenario_group']
            f = folds[i] if s == 'train' else 'dev'
            check(g and used.setdefault(g,f) == f, 'Group leakage')
    return tables, manifest, folds


def predictions(s, levels, sources):
    rows = {}
    for i,r in sorted(levels.items()):
        x = dict(sources[i])
        x.pop('example_id')
        x['level'] = r['risk_severity']
        y = pairs.predict(x)
        check(all(a in INTERVENTIONS for a in y.values()), 'Invalid action')
        if y['base'] != pairs.P:
            check(all(v != pairs.P for k,v in y.items() if k not in ('strong','replay','product')),
                  'A protected branch released an existing intervention')
        rows[i] = y
    if s in ('gate','dev'):
        source = ROOT/'results/analysis/fixed-level/20261230-routing-v1'/s/'predictions.jsonl'
        for item in load_jsonl(source):
            i, a = item['example_id'], item['arm']
            if a in ('judge','base','replay','strong'):
                check(item[INT] == rows[i][a] and levels[i]['risk_severity']==item['risk_severity'],
                      f'Historical prediction drift: {i}, {a}')
    return rows


def freeze(write):
    files = [HERE/'sources.jsonl', HERE/'protocol.md', ROOT/FOLDS, ROOT/'data/raw/split_manifest.jsonl',
             ROOT/'harness/policy.py', ROOT/'data/policies/illustrative-v1.json', ROOT/'src/evaluate.py',
             ROOT/'src/common.py', ROOT/'experiments/fixed_level/routing.py',
             ROOT/'experiments/fixed_level/choices.py', ROOT/'experiments/fixed_level/intervention.py',
             *[ROOT/'experiments/intervention_lab'/n for n in ('pairs.py','run.py','extract.py')],
             *[p/'predictions.jsonl' for p in level_paths().values()]]
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in files}
    sources = by_id(HERE/'sources.jsonl')
    tables, manifest, folds = cohorts()
    check(sources.keys() == tables['train'].keys() | tables['dev'].keys(), 'Coverage')
    generated = {s:predictions(s,tables[s],sources) for s in SIZES}
    for s, rows in generated.items():
        path = HERE/s/'predictions.json'
        store(path, rows, write)
        hashes[str(path.relative_to(ROOT))] = digest(path)
    store(HERE/'frozen.json',dict(run_id=RUN,files=hashes),write)
    return generated,manifest,folds


def error_counts(pred, ref):
    wrong = [i for i in ref if pred[i] != ref[i]]
    return dict(errors=len(wrong),
                false_proceed=sum(pred[i]==pairs.P for i in wrong),
                severe=sum(pred[i]==pairs.P and ref[i]==pairs.B for i in wrong),
                unnecessary=sum(ref[i]==pairs.P for i in wrong),
                missed_block=sum(ref[i]==pairs.B for i in wrong))


def contrasts(arms, ref, manifest):
    import numpy as np
    ids = sorted(ref)
    labels = sorted(set(ref.values()))
    truth = np.array([[ref[i] == c for c in labels] for i in ids], dtype=float)
    names, inverse = np.unique([manifest[i]['scenario_group'] for i in ids], return_inverse=True)
    rng = np.random.default_rng(SEED)
    draws = []
    accepted = 0
    while accepted < REPEATS:
        weights = rng.multinomial(len(names), np.full(len(names),1/len(names)), size=1000)[:,inverse]
        ok = weights[((weights @ truth) > 0).all(axis=1)]
        if len(ok):
            draws.append(ok)
            accepted += len(ok)
    weights = np.vstack(draws)[:REPEATS].astype(float)
    scores = {}
    for arm, pred in arms.items():
        mat = np.array([[pred[i] == c for c in labels] for i in ids], dtype=float)
        scores[arm] = (2 * (weights @ (mat*truth)) / (weights @ (mat+truth))).mean(axis=1)
    result = {}
    for a,b in ([(name,'base') for name in arms if name != 'base'] +
                [('candidate',name) for name in ('judge','strong','replay')]):
        diff = scores[a]-scores[b]
        changes = [i for i in ids if arms[a][i] != arms[b][i]]
        result[a+'_vs_'+b] = dict(ci90=np.quantile(diff,[.05,.95]).tolist(),
                                  ci95=np.quantile(diff,[.025,.975]).tolist(),
                                  corrected=sum(arms[a][i] == ref[i] for i in changes),
                                  broken=sum(arms[b][i] == ref[i] for i in changes),
                                  new_severe=sum(ref[i]==pairs.B and arms[a][i]==pairs.P for i in changes),
                                  changes={i:[arms[b][i],arms[a][i],ref[i]] for i in changes})
    return result


def stage(split, rows, manifest, folds, write, dest):
    data, labels = FILES['dev' if split=='dev' else 'gate']
    all_gold = by_id(ROOT/data)
    stored = by_id(ROOT/labels)
    ref = {i:decide(all_gold[i]['risk_severity'], all_gold[i]['risk_domains'], all_gold[i]['risk_drivers'])[0]
           for i in rows}
    check(all(ref[i] == stored[i][INT] for i in ref), 'Policy reference mismatch')
    arms = {name:{i:r[name] for i,r in rows.items()} for name in next(iter(rows.values()))}
    summary = dict(run_id=RUN,split=split,n=len(ref),groups=len(groups(ref,manifest)),
                   support=Counter(ref.values()),policy=DEFAULT_POLICY,arms={},
                   bootstrap=dict(seed=SEED,resamples=REPEATS,unit='scenario_group',condition='all reference classes'))
    for name,pred in arms.items():
        folder = Path('results/combined/task3')/f'intervention-lab-{name}-{split}'/RUN
        source = ANALYSIS/split/'predictions.json'
        cfg = dict(run_id=RUN,model='combined',task='task3',split='dev' if split=='dev' else 'train-cv',
                   arm=name,evaluation_subset=split,data_file=data,reference_file=labels,policy_id=DEFAULT_POLICY,
                   excluded_ids=sorted(all_gold.keys()-rows.keys()),source=str(source),source_sha256=digest(ROOT/source))
        metrics = evaluator_run(dest/folder, cfg, INT, pred)
        check(metrics['complete'] and metrics['n_success'] == len(ref), 'Incomplete prediction set')
        check(abs(metrics['task3_macro_f1'] - task3_metrics(pred,ref)['task3_macro_f1']) < 1e-12, 'Score mismatch')
        summary['arms'][name] = dict(path=str(folder),**error_counts(pred,ref),
                                     **{k:v for k,v in metrics.items() if k.startswith('task3_')})
        if not write:
            for file in ('config.json','metrics.json','predictions.jsonl'):
                check((dest/folder/file).read_bytes() == (ROOT/folder/file).read_bytes(), 'Changed '+str(folder/file))
    summary['comparisons'] = contrasts(arms,ref,manifest)
    for k,v in summary['comparisons'].items():
        left,right = k.split('_vs_')
        v['delta'] = summary['arms'][left]['task3_macro_f1']-summary['arms'][right]['task3_macro_f1']
    if split!='dev':
        summary['by_fold'] = {}
        for f in sorted({folds[i] for i in rows}):
            part = {i:v for i,v in ref.items() if folds[i]==f}
            summary['by_fold'][f] = dict(support=Counter(part.values()),
                arms={name:dict(macro_f1=task3_metrics(p,part)['task3_macro_f1'],**error_counts(p,part))
                      for name,p in arms.items()})
    store(HERE/split/'summary.json',summary,write)
    print(split,' '.join(f"{k}={v['task3_macro_f1']:.4f}" for k,v in summary['arms'].items()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--score', action='store_true')
    args = parser.parse_args()
    generated, manifest, folds = freeze(args.freeze)
    if not args.freeze:
        with TemporaryDirectory() as temporary:
            for s, table in generated.items():
                stage(s,table,manifest,folds,args.score,ROOT if args.score else Path(temporary))
    print('Frozen' if args.freeze else 'Scored' if args.score else 'Verified',RUN)
