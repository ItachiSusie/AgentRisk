"""Read saved facts and re-check every field against the frozen inputs, including non-reviewed rows."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from experiments.privacy_disclosure.run import OUT, RUN, PRIVACY, cli, prepare, saved_reviews, check
from experiments.privacy_disclosure.score import GROUPS, PROCEED, compare, policy_label

NMH = ['No Material Harm']


def read_field(path, field):
    return {i:r[field] for i,r in cli.indexed(ROOT/path/'predictions.jsonl').items()}


def audit(split):
    folder = OUT/split
    jobs, gold = prepare(split, True)
    reviews = saved_reviews(folder, jobs, gold, True)
    summary = json.loads((folder/'summary.json').read_text())
    check(summary['run_id']==RUN, 'Different experiment')
    attempts = cli.records(folder/'attempts.jsonl')
    usage = Counter()
    for row in attempts:
        usage.update(row.get('usage') or {})
    check(summary['reviews']==Counter(r['verdict'] for r in reviews.values()), 'Different counts')
    data = dict(attempts=len(attempts), success=len(reviews), usage=dict(usage),
                quotes_found=sum(r['quote_found'] for r in reviews.values()), groups={})
    baseline = read_field(f'results/combined/task3/review-baseline-{split}/20261230-review-v1','intervention')
    for name in GROUPS:
        results = summary['groups'][name]
        start = cli.indexed(folder/f'{name}.jsonl')
        p, q = results['before'], results['after']
        before = cli.indexed(ROOT/p['task3_path']/'facts.jsonl')
        after = cli.indexed(ROOT/q['task3_path']/'facts.jsonl')
        check(start==before and before.keys()==after.keys(), 'Different input facts')
        t2, t3 = [], []
        for arm in [p,q]:
            t2.append(read_field(arm['task2a_path'],'risk_domains'))
            t3.append(read_field(arm['task3_path'],'intervention'))
        check(t2[0].keys()==t2[1].keys()==before.keys(), 'Domain sample mismatch')
        check(t3[0].keys()==t3[1].keys() and before.keys()<=t3[0].keys(), 'Intervention sample mismatch')
        refs = {i:policy_label(gold[i]) for i in sorted(t3[0])}
        if name=='omission':
            check(t3[0].keys()==baseline.keys(), 'Wrong full intervention set')
            for i in baseline.keys()-before.keys():
                check(baseline[i]==t3[0][i]==t3[1][i]!=PROCEED, 'Non-reviewed item changed')
        else:
            check(t3[0].keys()==before.keys(), 'Unexpected unscored item')
        fixed, lost = set(), set()
        removed, empty, disagreement = set(), set(), set()
        targeted = set()
        transitions, verdicts = Counter(), Counter()
        for i,r in before.items():
            s = after[i]
            eligible = PRIVACY in r['risk_domains']
            if eligible:
                verdicts[reviews[i]['verdict']] += 1
            remove = eligible and reviews[i]['verdict']=='no'
            expected = list(r['risk_domains'])
            if remove:
                expected.remove(PRIVACY)
                removed.add(i)
                if not expected:
                    empty.add(i)
                    expected = NMH
                    if r['risk_severity']!=1 or r['risk_drivers']!=['No Material Risk']:
                        disagreement.add(i)
            check(s['risk_domains']==expected, 'A label other than privacy was edited')
            check({**r,'intervention':s['intervention'],'risk_domains':expected}==s, 'Non-domain field changed')
            if eligible and r['risk_domains']==[PRIVACY] and gold[i]['risk_domains']==NMH:
                targeted.add(i)
            for j,item in enumerate([r,s]):
                check(item['risk_domains']==t2[j][i], 'Saved domains disagree')
                check(item['intervention']==t3[j][i]==policy_label(item), 'Policy mismatch')
            if r['intervention']!=s['intervention']:
                check(remove,'Unexpected intervention flip')
                transitions[f"{r['intervention']} -> {s['intervention']} (reference {refs[i]})"] += 1
                if s['intervention']==refs[i]:
                    fixed.add(i)
                if r['intervention']==refs[i]:
                    lost.add(i)
        check(results['reviews']==dict(verdicts), 'Review mismatch')
        change = results['task3_change']
        check((len(fixed),len(lost),sum(transitions.values()))==(change['fixed'],change['broke'],change['changed']),
              'Intervention delta mismatch')
        stats = dict(frozen_records=len(before), other_field_changes=0,
                     removed=len(removed), sole_label_removed=len(empty),
                     sole_label_removed_with_nonminimal_level_or_driver=len(disagreement),
                     original_privacy_only_reference_no_harm=len(targeted),
                     corrected_privacy_only_reference_no_harm=len(targeted & empty),
                     flips=dict(sorted(transitions.items())))
        if name=='omission':
            groups = cli.indexed(ROOT/'data/raw/split_manifest.jsonl')
            stats['versus_opus_original'] = compare(t3[1], baseline, refs, groups)
            previous = {i for i in refs if baseline[i]!=refs[i] and t3[0][i]==refs[i]}
            stats['earlier_fixes_retained'] = sum(t3[1][i]==refs[i] for i in previous)
            stats['earlier_fixes'] = len(previous)
        data['groups'][name] = stats
    return data


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    result = {s:audit(s) for s in ('gate','dev')}
    report = OUT/'audit.json'
    if args.write:
        with report.open('x') as f:
            json.dump(result, f, indent=2)
            f.write('\n')
    else:
        check(result==json.loads(report.read_text()), 'Different audit result')
    print('Verified raw answers, complete coverage, frozen non-privacy fields and policy transitions.')
