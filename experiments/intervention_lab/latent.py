"""Generate all splits of the cue experiment before opening the reference files."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.intervention_lab import run,cues
from experiments.intervention_lab.run import check, digest, cohorts, store, by_id, SIZES

ORIGINAL=run.HERE
RUN='20261230-policy-cues-v1'
ANALYSIS=Path('results/analysis/intervention-lab')/RUN
HERE=ROOT/ANALYSIS


def freeze(write):
    files=json.loads((ORIGINAL/'frozen.json').read_text())['files']
    for name,h in files.items():
        check(digest(ROOT/name)==h,'Changed original: '+name)
    for path in (HERE/'sources.jsonl',HERE/'protocol.md',*[Path(__file__).with_name(p) for p in
                  ('cues.py','cue_inputs.py','latent.py')]):
        files[str(path.relative_to(ROOT))]=digest(path)
    tables,manifest,folds=cohorts()
    x=by_id(ORIGINAL/'sources.jsonl')
    z=by_id(HERE/'sources.jsonl')
    check(x.keys()==z.keys(),'Different input cohorts')
    result={}
    for s, table in tables.items():
        controls=json.loads((ORIGINAL/s/'predictions.json').read_text())
        outputs={}
        for i,row in sorted(table.items()):
            raw={k:v for k,v in x[i].items() if k!='example_id'}
            cue={k:v for k,v in z[i].items() if k!='example_id'}
            x0=dict(raw,level=row['risk_severity'])
            anchor={k:controls[i][k] for k in ('judge','strong','replay','base')}
            outputs[i]=cues.predict(x0,cue,anchor)
            if anchor['judge'] != cues.P:
                check(outputs[i]['candidate']==anchor['judge'],'Changed an intervention')
        check(len(outputs)==SIZES[s],'Missing prediction')
        result[s]=outputs
        path=HERE/s/'predictions.json'
        store(path, outputs, write)
        files[str(path.relative_to(ROOT))]=digest(path)
    store(HERE/'frozen.json',dict(run_id=RUN,files=files),write)
    return result,manifest,folds


def score(data,manifest,folds,write):
    original=run.RUN,run.ANALYSIS,run.HERE
    try:
        run.RUN,run.ANALYSIS,run.HERE=RUN,ANALYSIS,HERE
        with TemporaryDirectory() as tmp:
            for s in SIZES:
                run.stage(s,data[s],manifest,folds,write,ROOT if write else Path(tmp))
    finally:
        run.RUN,run.ANALYSIS,run.HERE=original


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--freeze',action='store_true')
    modes.add_argument('--score',action='store_true')
    args=parser.parse_args()
    values,groups,fold_numbers=freeze(args.freeze)
    if not args.freeze:
        score(values,groups,fold_numbers,args.score)
    print('Frozen' if args.freeze else 'Scored' if args.score else 'Verified',RUN)
