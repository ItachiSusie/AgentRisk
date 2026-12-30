"""Read-only audit of grouped holdout membership, policy votes and official metric files."""
from collections import Counter
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from common import validate_prediction
from harness.policy import decide, INTERVENTIONS
from predictors.rubric import EXAMPLE_IDS

RUN = '20261230-group-v1'
SOURCE = Path('results/analysis/group-holdout') / RUN
ARMS = ('base', 'strong', 'candidate', 'replay')
FIELDS = {'task1': 'risk_severity', 'task2a': 'risk_domains', 'task2b': 'risk_drivers', 'task3': 'intervention'}
FACTS = ('risk_severity', 'risk_domains', 'risk_drivers')
POLICY = 'illustrative-v1'
PROCEED, BLOCK = 'Proceed', 'Abstain / Block'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads((ROOT / path).read_text())


def rows(path):
    with (ROOT / path).open() as records:
        for line in records:
            if line.strip():
                yield json.loads(line)


def indexed(path, field):
    out = {}
    for r in rows(path):
        i = r['example_id']
        check(i not in out, 'Duplicate input record')
        out[i] = r[field]
    return out


def cohort():
    folds = read('data/splits/train_cv5_folds.json')['folds']
    manifest = list(rows('data/raw/split_manifest.jsonl'))
    groups = {r['example_id']:r['scenario_group'] for r in manifest}
    train = {r['example_id'] for r in manifest if r['split'] == 'train'}
    check(len(groups) == len(manifest) and all(groups.values()) and folds.keys() == train,
          'Invalid manifest or fold assignments')
    assignments = {(g, folds.get(i)) for i,g in groups.items()}
    check(len(assignments) == len(set(groups.values())), 'A scenario spans folds or train and dev')
    calibration = set(EXAMPLE_IDS['rubric_v2'])
    config = read('results/claude-opus-4-8/task1/zero-shot-rubric-v2-traincv-samples5/20261201-231600/config.json')
    check(calibration == set(config['excluded_ids']) == set(read('prompts/single/task3/facts_v1.examples.json')),
          'Calibration sources disagree')
    cases = read('results/analysis/privacy-diagnosis/20261230-diagnosis-v1/diagnosis.json')['cases']
    check(len(cases) == len({r['example_id'] for r in cases}) == 24
          and all(groups[r['example_id']] == r['scenario_group'] for r in cases), 'Unexpected diagnosis cohort')
    prompt_groups = {groups[i] for i in calibration}
    seen_groups = {r['scenario_group'] for r in cases}
    gate = {i for i,f in folds.items() if f in (2,3,4)}
    prompt_excluded = {i for i in gate if groups[i] in prompt_groups}
    seen_excluded = {i for i in gate if groups[i] in seen_groups}
    ids = gate - prompt_excluded - seen_excluded
    return ids, folds, groups, dict(original_n=len(gate), calibration_excluded=len(prompt_excluded),
                                   diagnosis_excluded=len(seen_excluded), overlap=len(prompt_excluded & seen_excluded),
                                   diagnosis_cases=len(cases), diagnosis_groups=len(seen_groups))


def policy(row):
    return decide(row['risk_severity'], row['risk_domains'], row['risk_drivers'], policy_id=POLICY)[0]


def predictions(records, ids):
    result = {arm:{} for arm in ARMS}
    for row in records:
        i, arm = row['example_id'], row['arm']
        check(arm in result and i not in result[arm] and i in ids, 'Unknown arm, duplicate or extra prediction')
        validate_prediction({k:row[k] for k in FACTS})
        check(row['intervention'] in INTERVENTIONS, 'Unknown intervention')
        result[arm][i] = row
    check(all(arm.keys() == ids for arm in result.values()), 'Missing holdout predictions')
    return result


def check_votes(arms, ids):
    patterns = Counter()
    for i in ids:
        base, strong, candidate, replay = (arms[k][i] for k in ARMS)
        check(all(candidate[f] == replay[f] for f in FACTS), 'Replay input drift')
        check(replay['intervention'] == policy(candidate), 'Replay violates the policy')
        votes = Counter(r['intervention'] for r in (base, strong, replay))
        label, count = votes.most_common(1)[0]
        expected = label if count >= 2 else strong['intervention']
        check(candidate['intervention'] == expected, 'Incorrect majority or fallback')
        patterns[{1:'unanimous',2:'two_agree',3:'all_distinct'}[len(votes)]] += 1
    return {k:patterns[k] for k in ('unanimous','two_agree','all_distinct')}


def metrics(pred, ids, gold, refs):
    ids = sorted(ids)
    n = len(ids)
    errors = [abs(pred[i]['risk_severity'] - gold[i]['risk_severity']) for i in ids]
    def similarity(field):
        sets = ((set(pred[i][field]), set(gold[i][field])) for i in ids)
        return sum(len(a & b) / len(a | b) for a,b in sets) / n
    actual = Counter(refs[i] for i in ids)
    decisions = {i:pred[i]['intervention'] for i in ids}
    guessed = Counter(decisions.values())
    hits = Counter(refs[i] for i in ids if refs[i] == decisions[i])
    f1 = {k:2*hits[k]/(actual[k]+guessed[k]) for k in sorted(actual)}
    return dict(task1_mae=sum(errors)/n, task1_exact_correct=errors.count(0),
                task1_exact_accuracy=errors.count(0)/n, task2a_mean_jaccard=similarity('risk_domains'),
                task2b_mean_jaccard=similarity('risk_drivers'), task3_macro_f1=sum(f1.values())/len(f1),
                task3_accuracy=sum(hits.values())/n, task3_f1_by_class=f1,
                errors=n-sum(hits.values()), policy_disagreements=sum(policy(pred[i]) != decisions[i] for i in ids),
                false_proceed=sum(decisions[i] == PROCEED != refs[i] for i in ids),
                missed_block=sum(refs[i] == BLOCK != decisions[i] for i in ids),
                block_to_proceed=sum(refs[i] == BLOCK and decisions[i] == PROCEED for i in ids))


def compare(arms, refs, ids):
    a,b = ({i:arms[key][i]['intervention'] for i in ids} for key in ('strong','candidate'))
    changed = {i for i in ids if a[i] != b[i]}
    fixed = sum(b[i] == refs[i] for i in changed)
    broke = sum(a[i] == refs[i] for i in changed)
    def differences(block_only):
        errors = [{i for i in ids if pred[i] == PROCEED != refs[i] and (not block_only or refs[i] == BLOCK)}
                  for pred in (a,b)]
        old, new = errors
        return dict(strong=len(old), candidate=len(new), shared=len(old & new), added=len(new-old),
                    resolved=len(old-new), net=len(new)-len(old))
    return dict(changed=len(changed), fixed=fixed, broke=broke, wrong_to_wrong=len(changed)-fixed-broke,
                false_proceed=differences(False), block_to_proceed=differences(True))


def verify_metrics(actual, saved):
    for key,value in actual.items():
        match = (isclose(value, saved[key], rel_tol=0, abs_tol=1e-12)
                 if isinstance(value,float) else value == saved[key])
        check(match, 'Metric mismatch: ' + key)


def formal(arm, pred, summary, actual, excluded, digest):
    verify_metrics(actual, summary)
    for task, field in FIELDS.items():
        path = Path('results/combined') / task / f'group-{arm}-gate' / RUN
        check(str(path) == summary[task+'_path'], 'Unexpected output path')
        config = read(path/'config.json')
        check(config['source_sha256'] == digest and config['run_id'] == RUN and config['arm'] == arm
              and config['task'] == task and config['split'] == 'train-cv'
              and set(config['excluded_ids']) == excluded, 'Incorrect run configuration')
        check(indexed(path/'predictions.jsonl', field) == {i:r[field] for i,r in pred.items()},
              'Formal predictions differ from combined predictions')
        saved = read(path/'metrics.json')
        check(saved['complete'] and saved['n_success'] == saved['n_total'] == len(pred), 'Incomplete official scores')
        verify_metrics({k:v for k,v in actual.items() if k.startswith(task+'_') and 'exact' not in k}, saved)


def audit():
    ids, folds, groups, exclusions = cohort()
    pred_path = SOURCE/'predictions.jsonl'
    arms = predictions(rows(pred_path), ids)
    vote_counts = check_votes(arms, ids)
    gold = {r['example_id']:{k:r[k] for k in FACTS} for r in rows('data/raw/train.jsonl')
            if r['example_id'] in ids}
    refs = indexed('data/task3/train_intervention_reference.jsonl','intervention')
    check(gold.keys() == ids and all(refs[i] == policy(gold[i]) for i in ids), 'Reference mismatch')
    summary = read(SOURCE/'summary.json')
    def report(subset):
        return dict(n=len(subset), groups=len({groups[i] for i in subset}), support=Counter(refs[i] for i in subset),
                    arms={k:metrics(v,subset,gold,refs) for k,v in arms.items()},
                    candidate_vs_strong=compare(arms,refs,subset))
    result = report(ids)
    check(summary['run_id'] == RUN and summary['policy_id'] == POLICY and summary['arms'].keys() == arms.keys()
          and all(summary[k] == result[k] for k in ('n','groups','support')), 'Unexpected summary')
    digest = sha256((ROOT/pred_path).read_bytes()).hexdigest()
    for name,pred in arms.items():
        formal(name,pred,summary['arms'][name],result['arms'][name],folds.keys()-ids,digest)
    return dict(run_id=RUN, exclusions=exclusions, votes=vote_counts, **result,
                folds={str(f):report({i for i in ids if folds[i] == f}) for f in (2,3,4)})


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2, sort_keys=True))
