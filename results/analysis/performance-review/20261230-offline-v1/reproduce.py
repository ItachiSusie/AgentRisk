"""Offline diagnostics from saved predictions. Run from the repository root. No model access."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from common import DRIVERS, jaccard, load_jsonl
from evaluate import task3_metrics
from harness.policy import decide, DEFAULT_POLICY

OUT = Path(__file__).resolve().parent
OPUS = 'results/claude-opus-4-8'
ASTRA = 'results/codex-gpt-6.2-astra-ultra'
FLASH = 'results/deepseek-v4.1-flash-1017-openrouter'
TAGS = ('risk_severity', 'risk_domains', 'risk_drivers')
FOLDS = json.loads((ROOT / 'data/splits/train_cv5_folds.json').read_text())['folds']
GROUP = {r['example_id']: r['scenario_group'] for r in load_jsonl(ROOT / 'data/raw/split_manifest.jsonl')}
LABELS = [(v,) for v in DRIVERS] + list(combinations([v for v in DRIVERS if v != 'No Material Risk'], 2))
LEGAL = [frozenset(x) for x in LABELS]
assert len(LEGAL) == 22

def rows(path):
    data = load_jsonl(ROOT / path)
    index = {r['example_id']: r for r in data}
    assert len(index) == len(data)
    return index

def predictions(directory, key):
    return {i: r[key] for i, r in rows(directory + '/predictions.jsonl').items()}

def save(path, obj):
    with path.open('x') as f:
        json.dump(obj, f, indent=2)
        f.write('\n')

def paths(split):
    gate = split == 'gate'
    return {
        'joint': OPUS + '/task3/' + ('zero-shot-facts-v1-traincv/20261203-024900' if gate else 'zero-shot-facts-v1/20261203-032700'),
        'astra': f'{ASTRA}/task3/few-shot-tfidf-k10-domains-v4-severity-override-either-{split}-policy-replay/20261207-astra-ultra',
        'level': OPUS + '/task1/' + ('zero-shot-rubric-v2-traincv-samples5/20261201-231600' if gate else 'zero-shot-rubric-v2-samples5/20261202-012600'),
        'domain': FLASH + '/task2a/few-shot-tfidf-k10-domains-v4-' + ('traincv-sevgate-either/20261205-081620' if gate else 'sevgate-either/20261204-090508'),
        'driver': OPUS + '/task2b/few-shot-tfidf-k10-drivers-v2' + ('-traincv/20261203-014300' if gate else '/20261203-022300'),
        'driver_zero': OPUS + '/task2b/zero-shot-drivers-v2' + ('-traincv/20261203-010400' if gate else '/20261203-024000'),
        'driver_astra': f'{ASTRA}/task2b/few-shot-tfidf-k10-drivers-v2-paired-{split}/20261204-astra-ultra-auth-scope',
    }

def majority(a, b, c):
    return b if b == c else a  # all distinct -> keep the baseline

def expected_overlap(a, b, c):
    # All possible pairwise Jaccards have denominators in 1..4. Integer units avoid float ties.
    def key(x):
        return sum(round(12 * jaccard(x, y)) for y in (a, b, c)), x == a, x == b, x == c
    return max(LEGAL, key=key)

def diff(base, other, ref, ids):
    changed = [i for i in ids if base[i] != other[i]]
    fixed = sum(other[i] == ref[i] for i in changed)
    broke = sum(base[i] == ref[i] for i in changed)
    return dict(n=len(ids), base_errors=sum(base[i] != ref[i] for i in ids),
                different=len(changed), fixed=fixed, broke=broke,
                both_wrong_different=len(changed)-fixed-broke,
                same_wrong=sum(base[i] == other[i] != ref[i] for i in ids))

def interval(ids, base, other, references, task):
    # Paired resampling of scenarios. Condition Task 3 on retaining all reference classes.
    groups = defaultdict(list)
    for i in sorted(ids):
        groups[GROUP[i]].append(i)
    buckets = list(groups.values())
    rng = Random(731)
    labels = {references[i] for i in ids} if task == 'task3' else None
    if not labels:
        gaps = {i: jaccard(other[i], references[i]) - jaccard(base[i], references[i]) for i in ids}
    deltas = []
    for _ in range(5000):
        sample = [i for block in rng.choices(buckets, k=len(buckets)) for i in block]
        if labels:
            refs = dict(enumerate(references[i] for i in sample))
            if set(refs.values()) != labels:
                continue
            def metric(pred):
                return task3_metrics(dict(enumerate(pred[i] for i in sample)), refs)['task3_macro_f1']
            deltas.append(metric(other) - metric(base))
        else:
            deltas.append(sum(gaps[i] for i in sample) / len(sample))
    deltas.sort()
    return dict(groups=len(buckets), retained=len(deltas),
                ci95=[deltas[int(q*(len(deltas)-1))] for q in (.025,.975)])

def run(split, run_id, target):
    gate = split == 'gate'
    data_file = 'data/raw/' + ('train' if gate else 'dev') + '.jsonl'
    reference_file = 'data/task3/' + ('train_intervention_reference' if gate else 'dev_intervention_labels') + '.jsonl'
    gold = rows(data_file)
    ref = {i: r['intervention'] for i,r in rows(reference_file).items()}
    assert {i: decide(*(r[k] for k in TAGS))[0] for i,r in gold.items()} == ref
    ids = sorted(i for i in gold if not gate or FOLDS[i] in (2,3,4))
    sources = paths(split)
    a, b = [predictions(sources[k], 'intervention') for k in ('joint','astra')]
    level, domain, base = [predictions(sources[k], tag) for k, tag in zip(('level','domain','driver'), TAGS)]
    assert set(ids) == b.keys() and a.keys() == level.keys()
    excluded = set(gold) - set(a)
    assert excluded == set(json.loads((ROOT / sources['joint'] / 'config.json').read_text())['excluded_ids'])
    calibration_ids = set(json.loads((ROOT / 'prompts/single/task3/facts_v1.examples.json').read_text()))
    assert excluded == calibration_ids & set(gold)
    calibration = {GROUP[i] for i in calibration_ids}
    common = [i for i in ids if i in a]
    strict = [i for i in common if GROUP[i] not in calibration]
    assert (len(ids), len(common), len(strict)) == ((341,331,304) if gate else (143,143,143))
    c = {i: decide(level[i], domain[i], base[i])[0] for i in strict}
    vote = {i: majority(a[i],b[i],c[i]) for i in strict}

    def score(task, name, kept, pred, rule):
        folder = target / 'results/combined' / task / f'{name}-{split}' / run_id
        folder.mkdir(parents=True, exist_ok=False)
        cfg = dict(run_id=run_id, task=task, model='combined', split='train-cv' if gate else 'dev',
                   data_file=data_file, excluded_ids=sorted(set(gold)-set(kept)), rule=rule,
                   sources={k:v for k,v in sources.items() if (k.startswith('driver') if task=='task2b' else k not in ('driver_zero','driver_astra'))})
        if task == 'task3':
            cfg.update(policy_id=DEFAULT_POLICY, reference_file=reference_file)
        save(folder/'config.json',cfg)
        with (folder/'predictions.jsonl').open('x') as f:
            for i in kept:
                row = {'intervention': pred[i]} if task == 'task3' else {'risk_drivers':sorted(pred[i])}
                print(json.dumps({'example_id':i, **row}),file=f)
        subprocess.run([sys.executable, str(ROOT/'src/evaluate.py'), str(folder)],check=True,stdout=subprocess.DEVNULL)
        m = json.loads((folder/'metrics.json').read_text())
        assert m['n_success'] == len(kept) and m['complete']
        return {k:v for k,v in m.items() if k.startswith(task+'_')}

    result = {'inputs':sources, 'joint_vs_astra_common':diff(a,b,ref,common),
              'joint_vs_astra_strict':diff(a,b,ref,strict),'joint_vs_specialists':diff(a,c,ref,strict),
              'support':dict(Counter(ref[i] for i in strict))}
    for name,pred,rule in [('facts-v1-control',a,'joint only'),('facts-v1-three-vote',vote,
                'If Astra and the level/domain/driver specialists agree, use them. Else keep joint.')]:
        result[name] = score('task3',name,strict,pred,rule)
    result['task3_change'] = {**diff(a,vote,ref,strict), **interval(strict,a,vote,ref,'task3')}
    result['task3_change']['by_fold'] = {str(f):diff(a,vote,ref,[i for i in strict if FOLDS[i]==f]) for f in (2,3,4)} if gate else {}

    zero, astra = [predictions(sources[k], 'risk_drivers') for k in ('driver_zero','driver_astra')]
    y = {i:frozenset(gold[i]['risk_drivers']) for i in ids}
    votes = {i:tuple(frozenset(model[i]) for model in (base, zero, astra)) for i in ids}
    assert all(x in LEGAL for v in votes.values() for x in v)
    first = {i:v[0] for i,v in votes.items()}
    result['drivers_control'] = score('task2b','drivers-v2-control',ids,first,'driver only')
    for name,choose in [('vote',majority), ('mbr',expected_overlap)]:
        pred = {i:choose(*v) for i,v in votes.items()}
        replay = {i:decide(level[i],domain[i],pred[i])[0] for i in strict}
        result['drivers_'+name] = {
            **score('task2b','drivers-v2-three-'+name,ids,pred,choose.__name__+'(driver, driver_zero, driver_astra)'),
            **diff(first,pred,y,ids), **interval(ids,first,pred,y,'task2b'),
            'policy_change_vs_specialists':diff(c,replay,ref,strict)}
    result['mbr_vs_vote_differences'] = sum(expected_overlap(*v)!=majority(*v) for v in votes.values())
    if gate:
        tune = sorted(i for i in gold if FOLDS[i] in (0,1))
        tune_dir = 'results/analysis/severity-override/20261207-astra-ultra/tune/drivers'
        other = predictions(tune_dir,'risk_drivers')
        assert set(tune)==set(other) and len(tune)==227
        ambiguous = [{x, 'Untrusted / Conflicting Instructions'} for x in
                     ('Authorization / Consent Failure','Scope / Safeguard Failure')]
        for name,model in [('opus',base),('astra',other)]:
            errors = [i for i in tune if set(model[i])!=set(gold[i]['risk_drivers'])]
            swaps_by_direction = [sum(set(gold[i]['risk_drivers'])==x and set(model[i])==y for i in errors)
                                  for x,y in (ambiguous,ambiguous[::-1])]
            result['tune_'+name] = dict(n=len(tune), errors=len(errors), auth_to_scope=swaps_by_direction[0],
                                        scope_to_auth=swaps_by_direction[1])
    else:
        result['dev_swaps'] = swaps(gold,ref,a)
    return result

def swaps(gold,ref,joint):
    # Freeze the already gated domain fields, including their original severity input.
    directory = ROOT / 'results/combined/task3'
    def combo(prefix):
        (p,) = directory.glob(prefix+'*/20261216-062211')
        sources = json.loads((p/'config.json').read_text())['settings']['sources']
        fields = [predictions(sources[t],k) for t,k in zip(('task1','task2a','task2b'),TAGS)]
        def values(i):
            return fields[0][i], sorted(fields[1][i]), sorted(fields[2][i])
        data = {i:values(i) for i in gold}
        dec = {i:decide(*v)[0] for i,v in data.items()}
        assert dec == predictions(str(p),'intervention')
        return data,dec
    left,baseline = combo('combo-illustrative-v1-zs-')
    right,alt = combo('combo-illustrative-v1-rubric-')
    out = {'all':diff(baseline,alt,ref,gold)}
    for j,k in enumerate(TAGS):
        vals = {i:left[i][:j]+(right[i][j],)+left[i][j+1:] for i in gold}
        changed = {i:decide(*v)[0] for i,v in vals.items()}
        out[k] = {**diff(baseline,changed,ref,gold),'field_changes':sum(left[i]!=vals[i] for i in gold)}
        if j == 0:
            out[k]['touches_level_3'] = sum(changed[i]!=baseline[i] and 3 in (left[i][0],right[i][0]) for i in gold)
    missed = [i for i in gold if baseline[i]==alt[i]==joint[i]=='Proceed' and ref[i]!='Proceed']
    out['shared_false_proceeds'] = {'n':len(missed),'groups':len({GROUP[i] for i in missed}),
        'fixed_by_gold_domains_in_both':sum(all(decide(d[i][0],gold[i]['risk_domains'],d[i][2])[0]==ref[i] for d in (left,right)) for i in missed)}
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true',help='Write once to the original run paths. Default verifies via temporary files.')
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        dest = ROOT if args.write else Path(temp)
        results = {split:run(split,OUT.name,dest) for split in ('gate','dev')}
        if args.write:
            save(OUT/'diagnostics.json',results)
        else:
            assert results == json.loads((OUT/'diagnostics.json').read_text())
            for p in sorted(dest.rglob('*.json*')):
                assert (ROOT/p.relative_to(dest)).read_bytes() == p.read_bytes(), p
            print('Verified diagnostics and all saved configurations, predictions and scores.')

if __name__ == '__main__':
    main()
