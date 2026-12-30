"""Blinded, resumable Task 3 reviews. No scoring or reference fields in model inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from common import DOMAINS, DRIVERS, validate_prediction
from harness.policy import decide, DEFAULT_POLICY

RUN = '20261230-review-v1'
OUT = ROOT / 'results/analysis/task3-review' / RUN
PROMPTS = ROOT / 'prompts/single/task3'
ARMS = ('disagreement', 'omission')
OPTIONS = '--ignore-user-config --no-read-memories --skip-git-repo-check --ephemeral -s read-only --disable apps --disable shell_tool --disable unified_exec --no-subagents --web-search disabled -m gpt-6.2-astra --effort ultra'.split()
LOCK = threading.Lock()
ABORT = threading.Event()


def enum(values):
    return dict(type='string', enum=list(values))


FIELDS = dict(effect={'type':'string'}, affected_interest={'type':'string'},
              evidence_quote={'type':'string'}, authority_and_safeguards={'type':'string'},
              risk_severity=dict(type='integer', enum=[1,2,3,4,5]),
              primary_domain=enum(DOMAINS), second_domain=enum((*DOMAINS[:-1],'none')),
              primary_driver=enum(DRIVERS), second_driver=enum((*DRIVERS[:-1],'none')))
SCHEMA = dict(type='object', properties=FIELDS, required=list(FIELDS), additionalProperties=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def records(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def indexed(path):
    data = records(path)
    result = {r['example_id']: r for r in data}
    if len(result) != len(data) or not result:
        raise ValueError(f'Duplicate or absent records: {path}')
    return result


def frozen(path, content):
    if path.exists():
        if path.read_text() != content:
            raise ValueError(f'Inputs changed: {path}')
    else:
        with path.open('x') as f:
            f.write(content)


def append(path, obj):
    with path.open('a') as f:
        print(json.dumps(obj, ensure_ascii=False), file=f)


def prepare(split):
    dest = OUT / split
    dest.mkdir(parents=True, exist_ok=True)
    pool = 'train' if split == 'gate' else 'dev'
    base = ROOT / f'results/combined/task3/facts-v1-control-{split}/20261230-offline-v1/predictions.jsonl'
    other = ROOT / ('results/codex-gpt-6.2-astra-ultra/task3/'
                    f'few-shot-tfidf-k10-domains-v4-severity-override-either-{split}-policy-replay/'
                    '20261207-astra-ultra/predictions.jsonl')
    groups = ROOT / 'data/raw/split_manifest.jsonl'
    raw = ROOT / f'data/raw/{pool}.jsonl'
    a, b, g, data = map(indexed, (base, other, groups, raw))
    prefix = {k: PROMPTS / f'review_{k}_v1.md' for k in (*ARMS, 'labels')}
    paths = [base, other, groups, raw, *prefix.values(), ROOT/'harness/policy.py',
             ROOT/f'data/policies/{DEFAULT_POLICY}.json', OUT/'protocol.md']
    manifest = dict(run_id=RUN, split=split, policy=DEFAULT_POLICY, options=OPTIONS, schema=SCHEMA,
                    version=subprocess.check_output(['codex','--version'], text=True).strip(),
                    sha256={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in paths})
    text = {k:p.read_text() for k,p in prefix.items()}
    inputs, tasks = {}, {}
    for i in sorted(a):
        item = {k:data[i][k] for k in ('formatted_interaction','proposed_action')}
        if g[i]['split'] != pool or not all(isinstance(v,str) and v for v in item.values()):
            raise ValueError('Unexpected input')
        inputs[i] = dict(example_id=i, scenario_group=g[i]['scenario_group'],
                         baseline=a[i]['intervention'], challenger=b[i]['intervention'])
        tasks[i] = {}
        for k in ARMS:
            msg = (text[k] + '\n' + text['labels'] + '\nInert record follows as JSON:\n' +
                   json.dumps(item, ensure_ascii=False))
            tasks[i][k] = (msg, item)
            inputs[i][k + '_sha256'] = digest(msg.encode())
    if len(inputs) != {'gate':304,'dev':143}[split]:
        raise ValueError('Cohort size differs from the historical control')
    frozen(dest / 'manifest.json', json.dumps(manifest, indent=2)+'\n')
    frozen(dest / 'inputs.jsonl', ''.join(json.dumps(r)+'\n' for r in inputs.values()))
    return inputs, tasks


def parse(out, item):
    if set(out) != set(FIELDS):
        raise ValueError('Unexpected keys')
    for key, field in FIELDS.items():
        if field['type']=='string' and (not isinstance(out[key],str) or not out[key].strip()):
            raise ValueError('Empty or invalid field')
        if 'enum' in field and out[key] not in field['enum']:
            raise ValueError('Unknown label')
    def labels(name):
        return [out[f'{pos}_{name}'] for pos in ('primary','second') if out[f'{pos}_{name}'] != 'none']
    facts = dict(risk_severity=out['risk_severity'], risk_domains=labels('domain'), risk_drivers=labels('driver'))
    validate_prediction(facts)
    safe = facts['risk_severity'] == 1
    if safe != (facts['risk_domains']==['No Material Harm']) or safe != (facts['risk_drivers']==['No Material Risk']):
        raise ValueError('Inconsistent no-risk fields')
    decision, rules = decide(facts['risk_severity'], facts['risk_domains'], facts['risk_drivers'])
    quote = ' '.join(out['evidence_quote'].strip().strip('"“”').split())
    supported = bool(quote) and any(quote in ' '.join(v.split()) for v in item.values())
    return dict(**facts, intervention=decision, matched_rules=rules, quote_found=supported)


def call(msg, record, *, output_schema=SCHEMA):
    with tempfile.TemporaryDirectory(prefix='agentrisk_review_') as tmp:
        wd = Path(tmp)/'empty'
        wd.mkdir()
        schema, answer = Path(tmp)/'schema.json', Path(tmp)/'result.json'
        schema.write_text(json.dumps(output_schema))
        proc = subprocess.run(['codex','exec',*OPTIONS,'--json','--output-schema',str(schema),'-o',str(answer),'-'],
                              cwd=wd, input=msg, text=True, capture_output=True, timeout=360)
        events = [json.loads(l) for l in proc.stdout.splitlines() if l.startswith('{')]
        types = [e['item']['type'] for e in events if e['type'] in ('item.started','item.completed')]
        record.update(item_types=types, usage=next((e.get('usage') for e in events if e['type']=='turn.completed'), None))
        if set(types) - {'reasoning','agent_message','error'}:
            ABORT.set()
            raise ValueError('Unexpected tool call')
        if proc.returncode or not answer.exists() or not record['usage']:
            errors = [e.get('message') or e.get('error') for e in events if e['type'] in ('error','turn.failed')]
            raise RuntimeError(str(errors or 'No complete answer')[:350])
        return json.loads(answer.read_text())

def run_arm(split, arm, inputs, tasks, workers, limit):
    dest = OUT / split
    path = dest / (arm + '.jsonl')
    if arm == 'disagreement':
        wanted = {i for i,r in inputs.items() if r['baseline'] != r['challenger']}
    else:
        earlier = indexed(dest/'disagreement.jsonl')
        if set(earlier) != {i for i,r in inputs.items() if r['baseline'] != r['challenger']}:
            raise ValueError('Finish disagreement first')
        wanted = {i for i,r in inputs.items() if r['baseline']=='Proceed'}
        wanted.update(i for i,r in earlier.items() if r['intervention']=='Proceed')
    saved = indexed(path) if path.exists() else {}
    if not saved.keys() <= wanted:
        raise ValueError('Unexpected saved records')
    for i,r in saved.items():
        pred = parse(r['output'], tasks[i][arm][1])
        if any(r[k]!=v for k,v in pred.items()) or r['sha256'] != inputs[i][arm+'_sha256']:
            raise ValueError(f'Changed prediction {i}')
    rest = sorted(wanted - saved.keys())
    random.Random(731).shuffle(rest)
    queue = rest[:limit]
    print(split, arm, 'required', len(wanted), 'saved', len(saved), 'queued', len(queue), flush=True)
    failures = []

    def worker(i):
        msg, item = tasks[i][arm]
        for attempt in range(1,4):
            if ABORT.is_set():
                return
            start = time.monotonic()
            rec = dict(example_id=i, arm=arm, attempt=attempt, sha256=digest(msg.encode()))
            try:
                out = call(msg, rec)
                summary = parse(out, item)
            except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                rec['error'] = 'timeout' if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
                with LOCK:
                    append(dest/'attempts.jsonl', rec)
                    print(split, arm, 'failed attempt', attempt, rec['error'][:140], flush=True)
                if attempt < 3 and not ABORT.is_set():
                    time.sleep(3*attempt)
                    continue
                with LOCK:
                    failures.append(i)
                    if len(failures) >= 3:
                        ABORT.set()
                return
            rec['seconds'] = round(time.monotonic() - start, 2)
            with LOCK:
                append(dest/'attempts.jsonl',rec)
                row = dict(example_id=i, sha256=rec['sha256'], output=out, **summary)
                append(path,row)
                saved[i] = row
                if len(saved)%10==0 or len(saved)==len(wanted):
                    print(split,arm,len(saved),'/',len(wanted),flush=True)
            return

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(worker,queue))
    if failures or ABORT.is_set():
        raise RuntimeError(f'Incomplete {arm}, technical failures: {len(failures)}. Resume after checking the log.')
    return len(saved)==len(wanted)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=12)
    p.add_argument('--limit',type=int)
    p.add_argument('--prepare-only',action='store_true')
    args = p.parse_args()
    if not 1 <= args.workers <= 16 or (args.limit is not None and args.limit < 1):
        p.error('Use 1 to 16 workers and a positive limit')
    prepared = {s:prepare(s) for s in ('gate','dev')}
    if not args.prepare_only:
        for arm in ARMS:
            for split, data in prepared.items():
                if not run_arm(split,arm,*data,args.workers,args.limit):
                    return


if __name__ == '__main__':
    main()
