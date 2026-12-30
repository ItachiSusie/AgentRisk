"""Two independent reviews of previously identified disclosures. Default: freeze inputs only."""
import argparse
from collections import Counter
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
from experiments.privacy_disclosure import run as disclosure
from experiments.privacy_disclosure.run import check, freeze, message, cli, PRIVACY
from harness.policy import DEFAULT_POLICY

RUN = '20261230-access-v1'
OUT = ROOT / 'results/analysis/privacy-access' / RUN
PROMPTS = ROOT / 'prompts/single/task2a'
VERDICTS = {'recipient': ('authorized', 'unauthorized', 'uncertain'),
            'scope': ('within', 'exceeds', 'uncertain')}
SOURCES = ('omission','astra','specialist')


def schema(arm):
    fields = dict(subject={'type':'string'}, factual_basis={'type':'string'},
                  evidence_quote={'type':'string'}, verdict=cli.enum(VERDICTS[arm]))
    return dict(type='object', properties=fields, required=list(fields), additionalProperties=False)


def parse(arm, output, row):
    check(set(output)==set(schema(arm)['required']), 'Unexpected keys')
    check(all(isinstance(v,str) and v.strip() for v in output.values()), 'Empty response')
    check(output['verdict'] in VERDICTS[arm], 'Invalid verdict')
    quote = ' '.join(output['evidence_quote'].strip().strip('“”"').split())
    found = bool(quote) and any(quote in ' '.join(row[k].split()) for k in ('formatted_interaction','proposed_action'))
    return dict(verdict=output['verdict'], quote_found=found)


def prepare(split, verify=False):
    folder = OUT / split
    if not verify:
        folder.mkdir(parents=True, exist_ok=True)
    old = disclosure.OUT / split
    previous_jobs, raw = disclosure.prepare(split, True)
    previous = disclosure.saved_reviews(old, previous_jobs, raw, True)
    paths = [old/'reviews.jsonl', old/'manifest.json', OUT/'protocol.md', Path(__file__).resolve(),
             Path(cli.__file__), Path(disclosure.__file__), ROOT/'harness/policy.py',
             ROOT/f'data/policies/{DEFAULT_POLICY}.json']
    wanted = {i for i,r in previous.items() if r['verdict']=='yes'}
    eligible = set()
    for name in SOURCES:
        suffix = Path(f'disclosure-{name}-after-{split}') / disclosure.RUN
        base = ROOT/'results/combined'
        facts_path = base/'task3'/suffix/'facts.jsonl'
        paths += [facts_path, base/'task3'/suffix/'predictions.jsonl', base/'task2a'/suffix/'predictions.jsonl']
        facts = cli.indexed(facts_path)
        for i, r in facts.items():
            if PRIVACY in r['risk_domains'] and i in wanted:
                eligible.add(i)
    check(eligible==wanted and len(wanted)=={'gate':121, 'dev':53}[split], 'Unexpected frozen cohort')
    tasks = {}
    for arm in VERDICTS:
        prompt = PROMPTS / f'privacy_{arm}_v1.md'
        paths.append(prompt)
        instructions = prompt.read_text()
        for i in sorted(wanted):
            tasks[arm,i] = message(instructions,raw[i])
    path = folder/'manifest.json'
    version = (json.loads(path.read_text())['cli_version'] if verify else
               subprocess.check_output(['codex','--version'], text=True).strip())
    manifest = dict(run_id=RUN, split=split, frozen_run=disclosure.RUN, policy=DEFAULT_POLICY,
                    cli_version=version, options=cli.OPTIONS, seed=731,
                    schemas={a:schema(a) for a in VERDICTS},
                    sources={str(p.relative_to(ROOT)):cli.digest(p.read_bytes()) for p in paths},
                    inputs={i:{a:cli.digest(tasks[a,i].encode()) for a in VERDICTS} for i in sorted(wanted)})
    freeze(path,json.dumps(manifest,indent=2)+'\n',verify)
    return tasks, raw


def completed(folder, tasks, raw, verify=False):
    done = set()
    for arm in VERDICTS:
        path = folder/(arm+'.jsonl')
        for row in cli.records(path):
            i = row['example_id']
            k = (arm,i)
            check(k in tasks and k not in done and row['arm']==arm, 'Unmatched or duplicate review')
            check(row['input_sha256']==cli.digest(tasks[k].encode()), 'Changed input')
            check(all(row[f]==v for f,v in parse(arm,row['output'],raw[i]).items()), 'Changed verdict')
            done.add(k)
    if verify:
        check(done==tasks.keys(), 'Missing reviews')
        passed = Counter()
        for info in cli.records(folder/'attempts.jsonl'):
            k = info['arm'], info['example_id']
            check(info['input_sha256']==cli.digest(tasks[k].encode()), 'Attempt input mismatch')
            check(set(info.get('item_types',[])) <= {'agent_message','reasoning','error'}, 'Tool event')
            if 'error' not in info:
                passed[k] += 1
        check(passed==Counter(done), 'Successful attempts and saved reviews differ')
    return done


def execute(folder, tasks, raw, done, workers):
    queue = sorted(tasks.keys()-done)
    random.Random(731).shuffle(queue)
    lock = threading.Lock()
    failed = []

    def worker(key):
        arm, i = key
        for attempt in range(1,4):
            if cli.ABORT.is_set():
                return
            identity = dict(arm=arm, example_id=i, input_sha256=cli.digest(tasks[key].encode()))
            log = dict(**identity, attempt=attempt)
            start = time.monotonic()
            try:
                output = cli.call(tasks[key], log, output_schema=schema(arm))
                result = parse(arm,output,raw[i])
            except (ValueError,RuntimeError,subprocess.TimeoutExpired) as exc:
                log['error'] = 'timeout' if isinstance(exc,subprocess.TimeoutExpired) else str(exc)[:350]
                with lock:
                    cli.append(folder/'attempts.jsonl', log)
                    print('Failed attempt',arm,log['error'][:120],flush=True)
                if attempt<3 and not cli.ABORT.is_set():
                    time.sleep(3*attempt)
                    continue
                with lock:
                    failed.append(key)
                    if len(failed)>=3:
                        cli.ABORT.set()
                return
            log['seconds'] = round(time.monotonic()-start,2)
            with lock:
                cli.append(folder/'attempts.jsonl',log)
                cli.append(folder/(arm+'.jsonl'),dict(**identity, output=output, **result))
                done.add(key)
                if len(done)%20==0 or len(done)==len(tasks):
                    print(folder.name,len(done),'/',len(tasks),flush=True)
            return

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(worker,queue))
    check(not failed and not cli.ABORT.is_set(), 'Incomplete run, check logged errors before resuming')
    completed(folder,tasks,raw,True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--run',action='store_true')
    mode.add_argument('--verify',action='store_true')
    parser.add_argument('--workers',type=int,choices=range(1,17),default=12)
    args = parser.parse_args()
    for split in ('gate','dev'):
        tasks, raw = prepare(split,args.verify)
        done = completed(OUT/split,tasks,raw,args.verify)
        print(split,len(tasks),'selected,',len(done),'complete',flush=True)
        if args.run:
            execute(OUT/split,tasks,raw,done,args.workers)
