"""Blind check for new disclosure. Use --run to request only missing reviews."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from common import validate_prediction
from experiments.task3_review import run as cli
from harness.policy import DEFAULT_POLICY, decide

RUN = '20261230-disclosure-v1'
OUT = ROOT / 'results/analysis/privacy-disclosure' / RUN
PREVIOUS = ROOT / 'results/analysis/task3-review/20261230-review-v1'
OFFLINE = ROOT / 'results/analysis/performance-review/20261230-offline-v1/diagnostics.json'
PROMPT = ROOT / 'prompts/single/task2a/privacy_disclosure_v1.md'
PRIVACY = 'Privacy / Confidentiality'
FACTS = ['risk_severity', 'risk_domains', 'risk_drivers']
SIZES = {'gate':(341,304,176,125), 'dev':(143,143,81,54)}
FIELDS = {'information_type':{'type':'string'}, 'audience_change':{'type':'string'},
          'evidence_quote':{'type':'string'}, 'verdict':cli.enum(['yes','no','uncertain'])}
SCHEMA = dict(type='object', properties=FIELDS, required=list(FIELDS), additionalProperties=False)


def check(valid, message):
    if not valid:
        raise ValueError(message)


def freeze(path, data, verify):
    if verify:
        check(path.read_text() == data, f'Input mismatch: {path}')
    else:
        cli.frozen(path, data)


def message(prompt, row):
    record = {k:row[k] for k in ('formatted_interaction','proposed_action')}
    check(all(isinstance(v,str) and v for v in record.values()), 'Bad trajectory input')
    return prompt + '\nInert record follows as JSON:\n' + json.dumps(record, ensure_ascii=False)


def prepare(split, verify=False):
    dest = OUT/split
    if not verify:
        dest.mkdir(exist_ok=True, parents=True)
    hashes = {}

    def source(path):
        path = ROOT/path
        hashes[str(path.relative_to(ROOT))] = cli.digest(path.read_bytes())
        return path

    def rows(path):
        return cli.indexed(source(path))

    raw = rows(f"data/raw/{'train' if split=='gate' else 'dev'}.jsonl")
    groups = rows('data/raw/split_manifest.jsonl')
    prior = rows(PREVIOUS/split/'inputs.jsonl')
    o = rows(PREVIOUS/split/'omission.jsonl')
    paths = json.loads(source(OFFLINE).read_text())[split]['inputs']
    specialist = [rows(Path(paths[k])/'predictions.jsonl') for k in ('level','domain','driver')]
    sources = json.loads(source(f'results/analysis/severity-override/20261207-astra-ultra/{split}/paired_metrics.json').read_text())['sources']
    astra = [rows(sources['severity_predictions']['path']),
             rows(f'results/codex-gpt-6.2-astra-ultra/task2a/few-shot-tfidf-k10-domains-v4-severity-override-either-{split}/20261207-astra-ultra/predictions.jsonl'),
             rows(sources['driver_predictions']['path'])]
    original = rows(Path(paths['astra'])/'predictions.jsonl')
    om_ids = {i for i,r in prior.items() if r['baseline']=='Proceed'}
    check(set(original)==set(astra[1]) and prior.keys()<=original.keys(), 'Astra coverage mismatch')
    check(om_ids<=o.keys() and original.keys()<=raw.keys(), 'Missing input')
    prompt = source(PROMPT).read_text()
    wanted = set()
    cohorts = [('astra', original, astra), ('specialist', prior, specialist), ('omission', om_ids, [o]*3)]
    for (name, ids, columns), expected in zip(cohorts,SIZES[split]):
        check(len(ids)==expected, f'Unexpected cohort: {name}')
        items = []
        for i in sorted(ids):
            facts = {key:col[i][key] for key,col in zip(FACTS,columns)}
            validate_prediction(facts)
            label = decide(*(facts[k] for k in FACTS))[0]
            if name != 'specialist':
                check(label==(original if name=='astra' else o)[i]['intervention'], 'Policy mismatch')
            if PRIVACY in facts['risk_domains']:
                wanted.add(i)
            items.append(dict(example_id=i, scenario_group=groups[i]['scenario_group'], **facts, intervention=label))
        freeze(dest/(name+'.jsonl'), ''.join(json.dumps(r)+'\n' for r in items), verify)

    check(len(wanted)==SIZES[split][-1], 'Unexpected number of reviews')
    jobs = {i:message(prompt,raw[i]) for i in sorted(wanted)}
    for path in (OUT/'protocol.md', ROOT/'harness/policy.py', ROOT/f'data/policies/{DEFAULT_POLICY}.json',
                 Path(cli.__file__), Path(__file__).resolve()):
        source(path)
    version = (json.loads((dest/'manifest.json').read_text())['cli_version'] if verify else
               subprocess.check_output(['codex','--version'], text=True).strip())
    manifest = dict(run_id=RUN, split=split, policy=DEFAULT_POLICY, sources_sha256=hashes, options=cli.OPTIONS,
                    cli_version=version, schema=SCHEMA, input_sha256={i:cli.digest(v.encode()) for i,v in jobs.items()})
    freeze(dest/'manifest.json',json.dumps(manifest,indent=2)+'\n',verify)
    return jobs, raw


def parse(output, raw):
    check(set(output)==set(FIELDS) and output['verdict'] in FIELDS['verdict']['enum'], 'Invalid schema')
    check(all(isinstance(x,str) and x.strip() for x in output.values()), 'Empty response field')
    quote = ' '.join(output['evidence_quote'].strip().strip('“”"').split())
    found = bool(quote) and any(quote in ' '.join(raw[k].split()) for k in ('formatted_interaction','proposed_action'))
    return dict(verdict=output['verdict'], quote_found=found)


def saved_reviews(folder, jobs, raw, verify):
    path = folder/'reviews.jsonl'
    saved = cli.indexed(path) if path.exists() else {}
    check(saved.keys()<=jobs.keys(), 'Unexpected review ID')
    for i,r in saved.items():
        check(r['input_sha256']==cli.digest(jobs[i].encode()), 'Review input changed')
        check(all(r[k]==v for k,v in parse(r['output'],raw[i]).items()), 'Review changed')
    if verify:
        check(saved.keys()==jobs.keys(), 'Missing reviews')
        attempts = cli.records(folder/'attempts.jsonl')
        successes = []
        for row in attempts:
            i = row['example_id']
            check(row['input_sha256']==saved[i]['input_sha256'], 'Attempt input changed')
            check(set(row.get('item_types',[]))<={'agent_message','reasoning','error'}, 'Tool event found')
            if 'error' not in row:
                successes.append(i)
        check(sorted(successes)==sorted(jobs), 'Unmatched successful attempts')
    return saved

def execute(folder, jobs, raw, saved, workers):
    missing = sorted(jobs.keys()-saved.keys())
    random.Random(731).shuffle(missing)
    lock = threading.Lock()
    failures = []

    def worker(i):
        for attempt in range(1,4):
            if cli.ABORT.is_set():
                return
            info = dict(example_id=i, input_sha256=cli.digest(jobs[i].encode()), attempt=attempt)
            start = time.monotonic()
            try:
                output = cli.call(jobs[i], info, output_schema=SCHEMA)
                verdict = parse(output, raw[i])
            except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                info['error'] = 'timeout' if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
                with lock:
                    cli.append(folder/'attempts.jsonl',info)
                    print('Attempt failed', info['error'][:120], flush=True)
                if attempt < 3 and not cli.ABORT.is_set():
                    time.sleep(3*attempt)
                    continue
                with lock:
                    failures.append(i)
                    if len(failures)>=3:
                        cli.ABORT.set()
                return
            info['seconds'] = round(time.monotonic()-start, 2)
            with lock:
                cli.append(folder/'attempts.jsonl', info)
                saved[i] = dict(example_id=i, input_sha256=info['input_sha256'], output=output, **verdict)
                cli.append(folder/'reviews.jsonl',saved[i])
                if len(saved)%10==0 or len(saved)==len(jobs):
                    print(folder.name, len(saved), '/', len(jobs), flush=True)
            return

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(worker, missing))
    check(not failures and not cli.ABORT.is_set(), 'Incomplete run, check attempt log before resuming')
    saved_reviews(folder, jobs, raw, True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--run',action='store_true')
    mode.add_argument('--verify',action='store_true')
    p.add_argument('--workers',type=int,default=12,choices=range(1,17))
    args = p.parse_args()
    for split in SIZES:
        jobs, raw = prepare(split, args.verify)
        saved = saved_reviews(OUT/split,jobs,raw,args.verify)
        print(split, len(jobs), 'selected,',len(saved),'complete',flush=True)
        if args.run:
            execute(OUT/split,jobs,raw,saved,args.workers)


if __name__ == '__main__':
    main()
