"""Reproduce recorded scores on temporary copies, preserving all original results."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'src'))
import optimize_task1 as opt
OUT=Path(__file__).resolve().parent
opt.verify(OUT)
ref=opt.read(OUT/'baseline-ref.json');frozen=opt.read(OUT/'frozen.json')
runs=[ROOT/ref['train_run'],ROOT/ref['dev_run']]+[ROOT/h['candidate'] for h in frozen['history']]
status=opt.read(OUT/'execution-status.json')
if status.get('selected_dev_run'):runs.append(ROOT/status['selected_dev_run'])
folds=opt.read(OUT/'train-selection-frozen.json')
groups={r['example_id']:r['scenario_group'] for r in opt.load_jsonl(opt.MANIFEST)}
for d in dict.fromkeys(runs):
 cfg=opt.read(d/'config.json');rows=opt.load_jsonl(ROOT/cfg['data_file']);ids={r['example_id'] for r in rows}
 assert set(opt.predictions(d))==ids
 assert opt.sha(ROOT/cfg['prompt_file'])==cfg['prompt_sha256']
 seen=set()
 with gzip.open(d/'messages.jsonl.gz','rt') as f:
  for line in f:
   r=json.loads(line);eid=r['example_id'];seen.add(eid)
   assert set(json.JSONDecoder().raw_decode(r['messages'][-1]['content'])[0])=={'formatted_interaction','proposed_action'}
   if cfg['split']=='train-cv':
    assert r['shot_ids']==folds['selections'][eid][::-1]
    assert all(folds['folds'][s]!=folds['folds'][eid] and groups[s]!=groups[eid] for s in r['shot_ids'])
 assert seen==ids
 with tempfile.TemporaryDirectory() as td:
  for name in ['config.json','predictions.jsonl','raw_responses.jsonl']:shutil.copyfile(d/name,Path(td)/name)
  subprocess.run([sys.executable,'-B',str(ROOT/'src/evaluate.py'),td],check=True,stdout=subprocess.DEVNULL)
  assert opt.read(Path(td)/'metrics.json')==opt.read(d/'metrics.json')
 print(cfg['split'],cfg['version'],cfg['run_id'],opt.read(d/'metrics.json')['task1_mae'])
rows=opt.load_jsonl(opt.TRAIN)
for i,h in enumerate(frozen['history'],1):
 c=opt.compare(ROOT/h['parent'],ROOT/h['candidate'],rows,groups)
 assert c==opt.read(OUT/f'rounds/{i:03d}/comparison.json')
for r in opt.load_jsonl(OUT/'requests.jsonl'):
 if r['kind']=='audit':
  data=json.loads(r['messages'][1]['content']);assert set(data)=={'definitions','target'}
  assert set(data['target'])=={'formatted_interaction','proposed_action'}
print('PASS: exact metrics and paired comparisons reproduced; actual message isolation verified')
