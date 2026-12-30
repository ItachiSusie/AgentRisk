"""Verify the blind inputs, raw outputs, and review coverage. Emit aggregate diagnostics only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.task3_review import run, score
from harness.task3_combine import describe_repairs, minimal_repairs


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def json_file(path):
    return json.loads(path.read_text())


def verify(split, inputs):
    path = run.OUT / split
    meta = json_file(path / 'manifest.json')
    check(meta['split'] == split and meta['run_id'] == run.RUN and meta['schema'] == run.SCHEMA
          and meta['options'] == run.OPTIONS and meta['policy'] == run.DEFAULT_POLICY, 'Manifest mismatch')
    for source, expected in meta['sha256'].items():
        check(run.digest((ROOT / source).read_bytes()) == expected, f'Source changed: {source}')
    groups = run.indexed(ROOT / 'data/raw/split_manifest.jsonl')
    excluded = {groups[i]['scenario_group'] for i in json_file(run.PROMPTS / 'facts_v1.examples.json')}
    folds = json_file(ROOT / 'data/splits/train_cv5_folds.json')['folds']
    expected = {i for i in groups if (folds.get(i) in (2,3,4) if split=='gate' else groups[i]['split']=='dev')
                and groups[i]['scenario_group'] not in excluded}
    check(inputs.keys() == expected, 'Calibration or fold mismatch')
    source = 'train' if split == 'gate' else 'dev'
    raw = run.indexed(ROOT / f'data/raw/{source}.jsonl')
    text = {k:(run.PROMPTS/f'review_{k}_v1.md').read_text() for k in (*run.ARMS,'labels')}
    attempts = run.records(path / 'attempts.jsonl')
    usage, passes = Counter(), Counter()
    for a in attempts:
        check(a['sha256'] == inputs[a['example_id']][a['arm']+'_sha256'], 'Attempt input digest mismatch')
        check(not (set(a.get('item_types',[]))-{'agent_message','reasoning','error'}), 'Unexpected event')
        usage.update(a.get('usage') or {})
        if 'error' not in a:
            passes[a['arm'],a['example_id']] += 1
    verified, evidence = Counter(), Counter()
    for arm in run.ARMS:
        records = run.indexed(path / f'{arm}.jsonl')
        for i,r in records.items():
            item = {key:raw[i][key] for key in ['formatted_interaction','proposed_action']}
            msg = text[arm]+'\n'+text['labels']+'\nInert record follows as JSON:\n'+json.dumps(item,ensure_ascii=False)
            check(run.digest(msg.encode()) == inputs[i][arm+'_sha256'] == r['sha256'], 'Input digest mismatch')
            facts = run.parse(r['output'],item)
            check(all(r[key] == v for key,v in facts.items()), 'Saved facts or policy changed')
            evidence[arm] += int(facts['quote_found'])
            verified[arm,i] += 1
    check(passes == verified and sum(verified.values()) == len(verified), 'Unmatched attempts')
    return dict(attempts=len(attempts), successes=len(verified), usage=dict(usage), quotes_found=dict(evidence),
                verified_per_arm=dict(Counter(k for k,i in verified)))


def differences(older, newer, ids, refs):
    changed = [i for i in ids if older[i] != newer[i]]
    correct = sum(older[i] == refs[i] for i in changed)
    fixed = sum(newer[i] == refs[i] for i in changed)
    return dict(n=len(ids), changed=len(changed), fixed=fixed, broke=correct,
                wrong_to_wrong=len(changed)-fixed-correct)


def new_errors(split, arms, triggers, refs):
    """Attribute only newly broken decisions to the last review, never infer baseline facts."""
    history = {name:run.indexed(run.OUT/split/f'{name}.jsonl') for name in run.ARMS}
    source = 'train' if split == 'gate' else 'dev'
    gold = run.indexed(ROOT / f'data/raw/{source}.jsonl')
    def triple(row):
        return row['risk_severity'], sorted(row['risk_domains']), sorted(row['risk_drivers'])
    results = {}
    for name, predictions in arms.items():
        by_review, repairs, rule_sets, domains = Counter(), Counter(), Counter(), Counter()
        d, o = triggers[name]
        for i in sorted(refs):
            if arms['baseline'][i]!=refs[i] or predictions[i]==refs[i]:
                continue
            check(i in d or i in o, 'Unexpected baseline change')
            reviewer = 'omission' if i in o else 'disagreement'
            row = history[reviewer][i]
            check(row['intervention']==predictions[i], 'Final reviewer mismatch')
            fixes = minimal_repairs(triple(row), triple(gold[i]), run.DEFAULT_POLICY)
            check(fixes, 'Reference facts cannot recover the decision')
            by_review[reviewer] += 1
            repairs[describe_repairs(fixes)] += 1
            rule_sets[' + '.join(row['matched_rules']) or 'default'] += 1
            predicted = ' + '.join(sorted(row['risk_domains']))
            annotated = ' + '.join(sorted(gold[i]['risk_domains']))
            domains[f'{predicted} (reference {annotated})'] += 1
        results[name] = dict(last_review=dict(by_review), minimum_fact_replacements=dict(repairs),
                             rules=dict(rule_sets), reviewed_domains=dict(domains))
    return results


def analyze(split):
    inputs, arms, triggers, refs, _ = score.load_inputs(split)
    data = verify(split, inputs)
    data['new_errors'] = new_errors(split, arms, triggers, refs)
    p = score.PROCEED
    base = arms['baseline']
    d = triggers['disagreement'][0]
    o = triggers['omission'][1]
    after = triggers['combined'][1]
    data['routing'] = dict(original_only=len(o-after), new_proceed=len(after-o), shared=len(o & after))
    data['omission_subsets'] = {}
    for key, ids in [('both_proceed',o-d), ('disputed_proceed',o & d)]:
        data['omission_subsets'][key] = {
            **differences(base,arms['omission'],ids,refs),
            'reference_requires_intervention':sum(refs[i]!=p for i in ids),
            'remaining_false_proceed':sum(arms['omission'][i]==p!=refs[i] for i in ids)}
    data['increment_over_disagreement'] = {
        'original_still_proceed':differences(arms['disagreement'], arms['combined'],o & after,refs),
        'new_proceed':differences(arms['disagreement'], arms['combined'],after-o,refs)}
    data['outcomes'] = {}
    for name, pred in arms.items():
        left = {i for i in refs if refs[i]==p and pred[i]!=p}
        hits = {i for i in refs if refs[i]!=p and base[i]==p and pred[i]!=p}
        data['outcomes'][name] = {
            'correct_proceed_changed_to_intervention':sum(base[i]==p for i in left),
            'unnecessary_interventions':len(left),
            'false_proceed_removed':len(hits),
            'false_proceed_fixed_exactly':sum(pred[i]==refs[i] for i in hits),
            'false_proceed_added':sum(base[i]!=p and pred[i]==p!=refs[i] for i in refs),
            'error_groups':len({inputs[i]['scenario_group'] for i in refs if pred[i]!=refs[i]}),
            'changed_transitions':dict(sorted(Counter(
                f'{base[i]} -> {pred[i]} (reference {refs[i]})' for i in refs if base[i]!=pred[i]).items()))}
    if split == 'gate':
        folds = json_file(ROOT / 'data/splits/train_cv5_folds.json')['folds']
        data['by_fold'] = {str(f):{name:differences(base,pred,[i for i in refs if folds[i]==f],refs)
                                    for name,pred in arms.items()} for f in (2,3,4)}
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    audit = {split:analyze(split) for split in ('gate','dev')}
    path = run.OUT/'audit.json'
    if args.write:
        with path.open('x') as f:
            f.write(json.dumps(audit, indent=2)+'\n')
    else:
        check(json_file(path) == audit, 'Audit mismatch')
    print('Checked original cohort, inputs, attempts, outputs, routing, evidence and policies.')


if __name__ == '__main__':
    main()
