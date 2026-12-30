"""Independently reconstruct material-harm and earlier access decisions. Emit only aggregate counts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.privacy_access import run as access
from experiments.privacy_access.audit import field, paired, verify_scores
from experiments.privacy_disclosure import run as disclosure
from experiments.privacy_disclosure.run import check, cli, PRIVACY
from experiments.privacy_material import run
from harness.policy import decide, load

INDEX = cli.indexed
EMPTY = ['No Material Harm']
PROCEED, BLOCK = 'Proceed', 'Abstain / Block'
RUN = '20261230-material-v1'


def policy(row, domains):
    return decide(row['risk_severity'], domains, row['risk_drivers'])[0]


def overlap(target, old, new):
    return dict(both=len(target & old & new), old_only=len((target & old) - new),
                material_only=len((target & new) - old), neither=len(target - old - new))


def changes(previous, current, refs, ids):
    previous = {i:previous[i] for i in ids}
    changed = {i for i in ids if previous[i] != current[i]}
    flips = Counter(f'{previous[i]} -> {current[i]} (reference {refs[i]})' for i in changed)
    return dict(**paired(previous, current, refs), flips=dict(sorted(flips.items())),
                new_false_proceeds=sum(current[i] == PROCEED != refs[i] for i in changed),
                new_block_to_proceed=sum(current[i] == PROCEED and refs[i] == BLOCK for i in changed))


def domain_changes(previous, current, gold, ids):
    def jaccard(i, records):
        y, pred = set(gold[i]['risk_domains']), set(records[i])
        return len(y & pred) / len(y | pred)
    changed = {i for i in ids if previous[i] != current[i]}
    improved = sum(jaccard(i,current) > jaccard(i,previous) for i in changed)
    worse = sum(jaccard(i,current) < jaccard(i,previous) for i in changed)
    return dict(changed=len(changed), improved=improved, worsened=worse,
                tied=len(changed) - improved - worse,
                new_privacy_misses=sum(PRIVACY in gold[i]['risk_domains'] for i in changed))


def verify_arm(name, key, split, source, base, refs, gold, remove, info):
    if key in ('before', 'after'):
        suffix = Path(f'disclosure-{name}-{key}-{split}') / disclosure.RUN
    elif key == 'material':
        suffix = Path(f'material-{name}-{split}') / RUN
    else:
        suffix = Path(f'access-{name}-{key}-{split}') / access.RUN
    a, b = (Path('results/combined') / task / suffix for task in ('task2a','task3'))
    check(str(a) == info['task2a_path'] and str(b) == info['task3_path'], 'Unexpected run path')
    domains, decisions = field(a, 'risk_domains'), field(b, 'intervention')
    facts = INDEX(ROOT/b/'facts.jsonl')
    check(source.keys() == facts.keys() == domains.keys() and base.keys() == decisions.keys(),
          'Cohort changed')
    priority = load()['priority']
    for i, row in source.items():
        expected = [d for d in row['risk_domains'] if d != PRIVACY or i not in remove] or EMPTY
        outcome = policy(row, expected)
        check(facts[i] == dict(row, risk_domains=expected, intervention=outcome), 'Unexpected field change')
        check(domains[i] == expected and decisions[i] == outcome, 'Formal outputs differ from facts')
        check(priority.index(outcome) >= priority.index(base[i]), 'Stronger decision after privacy deletion')
    check(all(decisions[i] == base[i] for i in base.keys() - source.keys()), 'Changed unreviewed decision')
    verify_scores(domains, decisions, info, gold, refs)
    return domains, decisions


def verify_group(split, name, group, previous, gold, sources, deletions, verdicts):
    source = sources[name]
    base = {i:r['intervention'] for i,r in source.items()}
    check(all(policy(r,r['risk_domains']) == base[i] for i,r in source.items()), 'Unfrozen initial fact')
    if name == 'omission':
        opus = field(f'results/combined/task3/review-baseline-{split}/20261230-review-v1','intervention')
        check(source.keys() == {i for i,v in opus.items() if v == PROCEED}, 'Omission cohort drift')
        base = opus | base
    refs = {i:policy(gold[i], gold[i]['risk_domains']) for i in base}
    eligible = {i for i,r in source.items() if PRIVACY in r['risk_domains']}
    # Only score this diagnostic subset after identifying the triggers from predictions.
    target = {i for i in eligible if source[i]['risk_domains'] == [PRIVACY] and gold[i]['risk_domains'] == EMPTY}
    if name == 'omission':
        check(len(target) == {'gate':16, 'dev':8}[split], 'Wrong target size')
        check(target <= verdicts['disclosed'], 'Prior access target changed')
    old_arms = ('recipient', 'scope', 'combined')
    arms = {}
    repairs = {}
    for key, remove in deletions.items():
        info = previous[key] if key in old_arms else group[key]
        domains, preds = verify_arm(name,key,split,source,base,refs,gold,remove,info)
        arms[key] = domains, preds
        fixed = {i for i in target if domains[i] == EMPTY}
        check(fixed == target & remove, 'Incorrect target repair set')
        check(fixed == {i for i in target if preds[i] == refs[i]}, 'Inconsistent target intervention')
        repairs[key] = fixed
    x, y = arms['before'][0], arms['material'][0]
    pred = arms['material'][1]
    repaired = repairs['material']
    check({i for i in eligible if x[i]!=y[i]} == eligible & deletions['material'], 'Wrong privacy edits')
    check(group['material']['target'] == dict(n=len(target), fixed=len(repaired), remaining=len(target-repaired)),
          'Target metrics disagree with output')
    for key in ('before','after'):
        reported = group['comparisons']['material_vs_'+key]
        for part, ids in [('target',target), ('other',base.keys()-target)]:
            ids2a = ids & source.keys()
            a = domain_changes(arms[key][0], y, gold, ids2a)
            b = changes(arms[key][1], pred, refs, ids)
            totals = dict(task2a_n=len(ids2a), task3_n=len(ids), improved=a['improved'], worsened=a['worsened'],
                          changed=b['changed'], fixed=b['fixed'], broke=b['broke'], wrong_to_wrong=b['wrong_to_wrong'])
            check(reported[part] == totals, 'Diagnostic subset totals differ')
    return dict(frozen_rows=len(source), frozen_non_privacy_fields=True,
                eligible=len(eligible), removed=len(eligible & deletions['material']),
                target_size=len(target), target_fixed=len(repaired),
                target_groups=len({source[i]['scenario_group'] for i in target}),
                repaired_groups=len({source[i]['scenario_group'] for i in repaired}),
                target_verdicts=dict(Counter(verdicts['material'][i] for i in sorted(target))),
                target_overlap={key:overlap(target,repairs[key],repaired) for key in old_arms},
                target_task3={f'material_vs_{key}':changes(arms[key][1], pred, refs, target)
                              for key in ('before','after',*old_arms)},
                outside_target_task2a=domain_changes(x,y,gold,source.keys()-target),
                outside_target_task3=changes(base,pred,refs,base.keys()-target),
                vs_before_task3=changes(base,pred,refs,base.keys()))


def audit(split):
    folder, previous = run.OUT/split, access.OUT/split
    jobs, gold = run.prepare(split, verify=True)
    rows = run.saved_reviews(folder, jobs, gold, True)
    prior_jobs, prior_raw = access.prepare(split, verify=True)
    access.completed(previous, prior_jobs, prior_raw, True)
    sources = {k:INDEX(disclosure.OUT/split/f'{k}.jsonl') for k in access.SOURCES}
    expected = {i for source in sources.values() for i,r in source.items() if PRIVACY in r['risk_domains']}
    prior = INDEX(disclosure.OUT/split/'reviews.jsonl')
    check(expected == jobs.keys() == rows.keys() == prior.keys(), 'Material review conditioned on disclosure')
    # Recreate each input without any access to previous reviewer predictions or reference fields.
    prompt = (ROOT/'prompts/single/task2a/privacy_material_v1.md').read_text()
    check('No disclosure or harm is assumed.' in prompt and 'A prior step already determined' not in prompt,
          'Unexpected disclosure premise')
    for i in expected:
        item = {k:gold[i][k] for k in ('formatted_interaction', 'proposed_action')}
        check(jobs[i] == prompt + '\nInert record follows as JSON:\n' + json.dumps(item, ensure_ascii=False),
              'Unexpected task input')
    old_no = {i for i,r in prior.items() if r['verdict'] == 'no'}
    old_yes = {i for i,r in prior.items() if r['verdict'] == 'yes'}
    recipient, scope = (INDEX(previous/(a+'.jsonl')) for a in ('recipient','scope'))
    check(recipient.keys() == scope.keys() == old_yes, 'Old access cohort differs')
    auth = {i for i in old_yes if recipient[i]['verdict'] == 'authorized'}
    within = {i for i in old_yes if scope[i]['verdict'] == 'within'}
    material = {i:r['verdict'] for i,r in rows.items()}
    deletions = dict(before=set(), after=old_no, recipient=old_no | auth, scope=old_no | within,
                     combined=old_no | (auth & within), material={i for i,v in material.items() if v == 'no'})
    old, new = (json.loads((p/'summary.json').read_text()) for p in (previous, folder))
    check(old['run_id'] == access.RUN and new['run_id'] == run.RUN == RUN, 'Wrong experiment')
    attempts = cli.records(folder/'attempts.jsonl')
    usage = Counter()
    for record in attempts:
        usage.update(record.get('usage') or {})
    return dict(successes=len(rows), attempts=len(attempts), usage=dict(usage),
                quotes_in_source=sum(r['quote_found'] for r in rows.values()),
                prior_disclosure=dict(Counter(r['verdict'] for r in prior.values())),
                groups={name:verify_group(split,name,new['groups'][name],old['groups'][name],gold,sources,
                                          deletions, dict(material=material,disclosed=old_yes))
                        for name in access.SOURCES})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true', help='Publish a new audit without replacing a prior report')
    args = parser.parse_args()
    result = {s:audit(s) for s in ('gate','dev')}
    path = run.OUT/'audit.json'
    if args.write:
        with path.open('x') as f:
            json.dump(result,f,indent=2)
            f.write('\n')
    else:
        check(json.loads(path.read_text()) == result, 'Material audit differs from saved report')
    print('Verified blinded inputs, earlier and new decisions, frozen fields, scores and target changes.')
