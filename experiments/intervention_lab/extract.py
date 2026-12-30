"""Reconstruct an input snapshot in a checkout holding the uncommitted review logs.

The snapshot contains only predictions, no raw examples or evidence snippets.
"""
from pathlib import Path
import argparse
import json
import sys

LOCAL = Path(__file__).resolve().parents[2]


def extract(checkout):
    sys.path[:0] = [str(checkout), str(checkout / 'src')]
    from experiments.fixed_level import specialists
    from experiments.static_crossfit import inputs
    from experiments.group_holdout.run import GATE, by_id, check, DOM
    from experiments.evidence_calibration.sources import DEV

    # Both functions verify frozen manifests and label outputs. No model requests.
    split = specialists.load(('tune', 'gate', 'dev'))
    tr, dv, folds, _ = inputs.load()

    def column(info):
        provider, path, field = info
        return {i: r[field] for i, r in by_id(checkout/'results'/provider/path/'predictions.jsonl').items()}

    active = ('domains', 'drivers', 'deepseek', 'gated')
    keep = ('plain', 'astra_domains', 'astra_drivers', 'expert_domain', 'expert_driver',
            'expert_intervention', 'impact', 'mandate')
    levels = {s: by_id(p/'predictions.jsonl') for s, p in level_paths().items()}
    result = {}
    for static, mapping, phase in ((tr, GATE, 'train'), (dv, DEV, 'dev')):
        labels = {k: column(mapping[k]) for k in active}
        for i, src in static.items():
            x = split['dev' if phase == 'dev' else 'tune' if folds[i] <= 1 else 'gate'][i]
            fields = {k: x[k] for k in keep}
            fields.update({k: col[i] for k, col in labels.items()})
            fields.update(domain_z=src['domains'], driver_z=src['drivers'], ds_z=src['deepseek'])
            check(fields['plain'] == src['plain'], 'Inconsistent plain decision')
            for s in ('train', 'gate', 'dev'):
                if i in levels[s]:
                    triggered = specialists.selected(dict(src, level=levels[s][i]['risk_severity']))
                    check(('intervention' in triggered) == bool(x['expert_intervention']), 'Judge coverage')
            check(set(fields) == set(keep) | set(active) | {'domain_z', 'driver_z', 'ds_z'}, 'Schema')
            for v in ('impact','mandate'):
                check(not fields[v] or set(fields[v]) == {DOM,'risk_severity','risk_drivers','intervention'}, 'Raw data')
            # Include separate static view availability. Avoid reviews triggered only by dynamic prompts.
            fields['static_views'] = bool(src['impact'] and src['mandate'])
            check(i not in result, 'Overlapping cohorts')
            result[i] = fields
    check(set(result) == levels['train'].keys() | levels['dev'].keys(), 'Snapshot coverage')
    return result


def level_paths():
    return {s: LOCAL/'results/combined/task1'/sub for s, sub in {
        'train': 'static-candidate-train/20261230-static-v1',
        'gate': 'transfer-candidate-gate/20261230-transfer-v1',
        'dev': 'static-candidate-dev/20261230-static-v1'}.items()}


if __name__ == '__main__':
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('checkout', type=Path)
    arg.add_argument('output', type=Path)
    args = arg.parse_args()
    data = extract(args.checkout.resolve())
    content = ''.join(json.dumps(dict(example_id=i, **r), sort_keys=True) + '\n' for i, r in sorted(data.items()))
    if args.output.exists():
        if args.output.read_text() != content:
            raise SystemExit('Input snapshot has changed')
        print('Verified', len(data), 'rows')
    else:
        with args.output.open('x') as f:
            f.write(content)
        print('Extracted', len(data), 'rows')
