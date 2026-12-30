"""Audit field-level edits, the exact target subset, and harms outside that subset."""
import argparse
from collections import Counter
import json
from math import isclose
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.privacy_access import run
from experiments.privacy_disclosure.run import check
from harness.policy import decide, load

INDEX = run.cli.indexed
ARMS = ('recipient','scope','combined')
PRIVACY = run.PRIVACY
NO_HARM = ['No Material Harm']
P = 'Proceed'


def field(path, key):
    return {i:r[key] for i,r in INDEX(ROOT/path/'predictions.jsonl').items()}


def paired(previous, current, refs):
    changed = {i for i in previous if previous[i]!=current[i]}
    fixed = {i for i in changed if current[i]==refs[i]}
    broken = {i for i in changed if previous[i]==refs[i]}
    return dict(changed=len(changed), fixed=len(fixed), broke=len(broken),
                wrong_to_wrong=len(changed-fixed-broken))


def verify_scores(domains, decisions, summary, gold, refs):
    overlaps = [(len(set(v)&set(gold[i]['risk_domains'])) / len(set(v)|set(gold[i]['risk_domains'])))
                for i,v in domains.items()]
    check(isclose(sum(overlaps)/len(overlaps),summary['task2a_mean_jaccard'],abs_tol=1e-12), 'Jaccard mismatch')
    actual = Counter(refs.values())
    guesses = Counter(decisions.values())
    hits = Counter(refs[i] for i in refs if decisions[i]==refs[i])
    f1 = {k:2*hits[k]/(actual[k]+guesses[k]) for k in sorted(actual)}
    check(summary['task3_f1_by_class']==f1 and isclose(sum(f1.values())/len(f1),summary['task3_macro_f1']),
          'Intervention scores differ')


def verify_group(split, name, group, gold, recipient, scope):
    base = group['baseline']
    frozen = INDEX(ROOT/base['task3_path']/'facts.jsonl')
    original = field(base['task3_path'],'intervention')
    refs = {i:decide(gold[i]['risk_severity'],gold[i]['risk_domains'],gold[i]['risk_drivers'])[0] for i in original}
    prior = INDEX(run.disclosure.OUT/split/f'{name}.jsonl')
    eligible = {i for i,r in frozen.items() if PRIVACY in r['risk_domains'] and i in recipient}
    check(len(eligible)==group['eligible'], 'Review coverage mismatch')
    target = {i for i,r in frozen.items() if r['risk_domains']==[PRIVACY] and gold[i]['risk_domains']==NO_HARM}
    if name=='omission':
        previous = {i for i,r in prior.items() if r['risk_domains']==[PRIVACY] and gold[i]['risk_domains']==NO_HARM}
        check(target==previous and target<=eligible and len(target)=={'gate':16,'dev':8}[split], 'Target set drift')
        opus = field(f'results/combined/task3/review-baseline-{split}/20261230-review-v1','intervention')
        check(opus.keys()==original.keys(), 'Missing original decisions')
    a = {i for i in eligible if recipient[i]=='authorized'}
    s = {i for i in eligible if scope[i]=='within'}
    result = dict(frozen_rows=len(frozen), target_groups=len({frozen[i]['scenario_group'] for i in target}),
                  target_overlap=dict(both=len(target & a & s), recipient_only=len((target & a)-s),
                                      scope_only=len((target & s)-a), neither=len(target-a-s)),
                  target_answers=dict(sorted(Counter(f'{recipient[i]} / {scope[i]}' for i in target & eligible).items())))
    rank = load()['priority']
    for arm, accepted in [('baseline',set()),('recipient',a),('scope',s),('combined',a & s)]:
        info = group[arm]
        facts = INDEX(ROOT/info['task3_path']/'facts.jsonl')
        domains = field(info['task2a_path'],'risk_domains')
        preds = field(info['task3_path'],'intervention')
        check(facts.keys()==domains.keys()==frozen.keys() and preds.keys()==original.keys(), 'Cohort changed')
        verify_scores(domains,preds,info,gold,refs)
        for i,r in frozen.items():
            expected = list(r['risk_domains'])
            if i in accepted:
                expected.remove(PRIVACY)
            expected = expected or NO_HARM
            verdict = decide(r['risk_severity'],expected,r['risk_drivers'])[0]
            check(facts[i]==dict(r,risk_domains=expected,intervention=verdict), 'Unexpected field change')
            check(domains[i]==expected and preds[i]==verdict, 'Official output disagrees with facts')
            check(rank.index(verdict)>=rank.index(original[i]), 'Stronger intervention after deletion')
        check(all(preds[i]==original[i] for i in preds.keys()-frozen.keys()), 'Changed non-reviewed intervention')
        repaired = {i for i in target if domains[i]==NO_HARM}
        check(repaired==target & accepted and len(repaired)==info['target']['fixed'], 'Target repair count mismatch')
        check({i for i in target if preds[i]==refs[i]}==repaired, 'Target correction differs across tasks')
        changed = {i for i in preds if preds[i]!=original[i]}
        off_target = sorted(preds.keys()-target)
        report = dict(removed=len(accepted), non_privacy_field_changes=0,
                      repaired_groups=len({frozen[i]['scenario_group'] for i in repaired}),
                      outside_target_task3=paired({i:original[i] for i in off_target},preds,refs),
                      new_false_proceeds=sum(preds[i]==P!=refs[i] for i in changed),
                      flips=dict(sorted(Counter(f'{original[i]} -> {preds[i]} (reference {refs[i]})'
                                                for i in changed).items())))
        if name=='omission':
            report['vs_original_opus'] = paired(opus,preds,refs)
        result[arm] = report
    return result


def audit(split):
    folder = run.OUT/split
    jobs, gold = run.prepare(split, True)
    done = run.completed(folder,jobs,gold,True)
    attempts = run.cli.records(folder/'attempts.jsonl')
    usage = Counter()
    for record in attempts:
        usage.update(record.get('usage') or {})
    rows = {a:INDEX(folder/(a+'.jsonl')) for a in run.VERDICTS}
    results = json.loads((folder/'summary.json').read_text())
    check(results['run_id']==run.RUN, 'Unexpected summary')
    answers = {a:{i:v['verdict'] for i,v in records.items()} for a,records in rows.items()}
    return dict(successes=len(done), attempts=len(attempts), usage=dict(usage),
                quotes_in_source={a:sum(v['quote_found'] for v in records.values()) for a,records in rows.items()},
                groups={name:verify_group(split,name,results['groups'][name],gold,**answers) for name in run.SOURCES})


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    results = {s:audit(s) for s in ('gate','dev')}
    path = run.OUT/'audit.json'
    if args.write:
        with path.open('x') as f:
            json.dump(results,f,indent=2)
            f.write('\n')
    else:
        check(json.loads(path.read_text())==results, 'Audit mismatch')
    print('Verified input and output coverage, intersection rule, all frozen fields, scores and target fixes.')
