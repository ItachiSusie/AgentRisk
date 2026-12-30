"""Read-only second check of saved Task 3 decisions. Emits aggregate counts, no trajectories."""
from collections import Counter
import json

from reproduce import ROOT, OUT, TAGS, GROUP, decide, rows, predictions


def audit(split):
    directory = ROOT / 'results/combined/task3' / f'facts-v1-three-vote-{split}' / OUT.name
    config = json.loads((directory / 'config.json').read_text())
    inputs = config['sources']
    refs = {i: r['intervention'] for i, r in rows(config['reference_file']).items()}
    gold = rows(config['data_file'])
    saved = predictions(str(directory), 'intervention')
    assert set(saved) == set(gold) - set(config['excluded_ids'])
    joint, astra = [predictions(inputs[name], 'intervention') for name in ('joint', 'astra')]
    level, domain, driver = [predictions(inputs[name], key)
                             for name, key in zip(('level', 'domain', 'driver'), TAGS)]
    errors, absent, repairable, unanimous = [], [], [], []
    changes, residual = Counter(), Counter()
    for i, v in saved.items():
        third = decide(level[i], domain[i], driver[i])[0]
        options = [joint[i], astra[i], third]
        assert Counter(options).most_common(1)[0][0] == v
        if joint[i] != v:
            changes[f'{joint[i]} -> {v} (reference {refs[i]})'] += 1
        if v == refs[i]:
            continue
        errors.append(i)
        residual[f'{v} (reference {refs[i]})'] += 1
        if refs[i] not in options:
            absent.append(i)
            if decide(level[i], gold[i]['risk_domains'], driver[i])[0] == refs[i]:
                repairable.append(i)
        if len(set(options)) == 1:
            unanimous.append(i)
    return dict(n=len(saved), errors=len(errors), error_groups=len({GROUP[i] for i in errors}),
                no_correct_option=len(absent), unanimous_errors=len(unanimous),
                absent_recovered_by_reference_domain_in_third=len(repairable),
                transitions=dict(sorted(changes.items())), residual=dict(sorted(residual.items())))


if __name__ == '__main__':
    print(json.dumps({s: audit(s) for s in ('gate', 'dev')}, indent=2))
