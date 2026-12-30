"""Materialize only static, per-example predictions from the local blind review cache."""
import argparse
import sys
import json
from pathlib import Path


def extract(checkout):
    sys.path[:0] = [str(checkout), str(checkout / 'src')]
    from experiments.static_crossfit import inputs
    from experiments.fixed_level import specialists
    from experiments.group_holdout.run import check

    tr, dv, folds, _ = inputs.load()
    rich = specialists.load(('tune','gate','dev'))
    rows = {}
    for i,x in {**tr,**dv}.items():
        row = rich['dev' if i in dv else 'tune' if folds[i] <= 1 else 'gate'][i]
        check(bool(x['impact'])==bool(x['mandate'])==inputs.required(x), 'Partial review')
        # Both views are triggered solely by static features. The separate action
        # expert is deliberately omitted because its trigger depends on level.
        early, late = (specialists.selected(dict(x,level=k)) for k in (1,5))
        for channel in ('domain','driver'):
            check((channel in early)==(channel in late)==bool(row['expert_'+channel]), 'Unstable trigger')
        rows[i] = dict(x,expert_domain=row['expert_domain'], expert_driver=row['expert_driver'])
    check(len(rows)==577, 'Unexpected cohort coverage')
    return rows


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('checkout',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    rows=extract(args.checkout.resolve())
    content=''.join(json.dumps(dict(example_id=i, **r),sort_keys=True)+'\n' for i,r in sorted(rows.items()))
    if args.output.exists():
        if args.output.read_text()!=content:
            raise ValueError('Input mismatch')
    else:
        with args.output.open('x') as f:
            f.write(content)
    print('Verified static sources',len(rows))
