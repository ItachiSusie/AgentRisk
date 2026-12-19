"""Offline reproduction; score temporary copies to preserve recorded runs."""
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
folds=opt.read(OUT/'train-selection-frozen.json')
groups={r['example_id']:r['scenario_group'] for r in opt.load_jsonl(opt.MANIFEST)}
runs=[ROOT/'results/deepseek-flash/task1'/f'few-shot-bm25-k20-reason-v{n}-traincv'/OUT.name for n in (1,13,14)]
runs.append(ROOT/'results/deepseek-flash/task1/few-shot-bm25-k20-reason-v1'/OUT.name)
requests=opt.load_jsonl(OUT/'requests.jsonl')
audit_count=0
for r in requests:
 if r['kind']=='audit':
  p=json.loads(r['messages'][1]['content'])
  assert set(p)=={'definitions','target'}
  assert set(p['target'])=={'formatted_interaction','proposed_action'}
  audit_count+=1
for d in runs:
 cfg=opt.read(d/'config.json')
 assert opt.sha(ROOT/cfg['prompt_file'])==cfg['prompt_sha256']
 assert opt.sha(ROOT/cfg['selection_file'])==cfg['selection_sha256']
 rows=opt.load_jsonl(ROOT/cfg['data_file'])
 byid={r['example_id']:r for r in rows}
 preds=opt.predictions(d)
 assert set(preds)==set(byid)
 seen=set()
 with gzip.open(d/'messages.jsonl.gz','rt') as f:
  for line in f:
   r=json.loads(line);eid=r['example_id'];seen.add(eid)
   assert set(json.JSONDecoder().raw_decode(r['messages'][-1]['content'])[0])=={'formatted_interaction','proposed_action'}
   if cfg['split']=='train-cv':
    assert r['shot_ids']==folds['selections'][eid][::-1]
    assert all(folds['folds'][s]!=folds['folds'][eid] and groups[s]!=groups[eid] for s in r['shot_ids'])
 assert seen==set(byid)
 with tempfile.TemporaryDirectory() as td:
  for name in ['config.json','predictions.jsonl','raw_responses.jsonl']:
   shutil.copyfile(d/name,Path(td)/name)
  subprocess.run([sys.executable,'-B',str(ROOT/'src/evaluate.py'),td],check=True,stdout=subprocess.DEVNULL)
  actual=opt.read(Path(td)/'metrics.json'); expected=opt.read(d/'metrics.json')
  assert actual==expected
 print(cfg['split'],cfg['version'],actual['n_success'],actual['task1_mae'])
print('PASS: all recorded metrics reproduced; actual message isolation verified; blind audit attempts checked:',audit_count)
