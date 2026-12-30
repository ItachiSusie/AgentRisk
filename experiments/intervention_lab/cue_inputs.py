"""Extract only coarse indicators and already-available predictions from signed local sources."""
import argparse
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]


def extract(checkout):
    sys.path[:0]=[str(checkout),str(checkout/'src'),str(ROOT)]
    from experiments.fixed_level import specialists
    from experiments.static_crossfit import inputs
    from experiments.intervention_lab.cues import flags
    from experiments.group_holdout.run import by_id
    x=specialists.load(('tune','gate','dev'))
    tr,dv,_,_=inputs.load()
    output={}
    for phase,rows in x.items():
        text=by_id(ROOT/'data/raw'/('dev.jsonl' if phase=='dev' else 'train.jsonl'))
        folder=checkout/'results/analysis/evidence-calibration/20261230-evidence-v1'/phase
        views=[by_id(folder/f'{v}.jsonl') for v in ('impact','mandate')]
        for i,r in rows.items():
            base=(dv if phase=='dev' else tr)[i]
            snippets=[v[i] for v in views] if base['impact'] else []
            output[i]=dict(domain=r['astra_alt_domains'],driver=r['astra_alt_drivers'],
                           **flags(text[i]['proposed_action'],snippets))
    return output


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    data=extract(args.checkout.resolve())
    content=''.join(json.dumps(dict(example_id=i,**x),sort_keys=True)+'\n' for i,x in sorted(data.items()))
    if args.output.exists():
        if args.output.read_text()!=content:
            raise ValueError('Changed source snapshot')
    else:
        with args.output.open('x') as stream:
            stream.write(content)
    print('Verified cue rows',len(data))
