"""Recovery v2: exclude exhausted invalid audits, without weakening the evidence gate.
Original frozen implementation is retained; amendment is frozen before further API calls.
"""
import json
from pathlib import Path
import sys
import optimize_task1 as opt


def exhausted_invalid_audit(calls, messages):
    import hashlib
    params = dict(opt.PARAMS, max_tokens=4096)
    key = hashlib.sha256(json.dumps(['audit', messages, params, 0], sort_keys=True).encode()).hexdigest()
    if calls.counts.get(key, 0) < 3:
        return False
    statuses = opt.load_jsonl(calls.out/'responses.jsonl')
    failed = [r for r in statuses if r['key'] == key]
    return len(failed) == 3 and all(r['status'] == 'error' and r.get('error') == 'Audit quotes must be real verbatim evidence' for r in failed)


def diagnose(out, calls, rd, current, rows, priority):
    preds = opt.predictions(current)
    fails, successes = opt.sample_cases(rows, preds, priority)
    chosen = fails + successes
    opt.save(rd/'sampling.json', [{'example_id':r['example_id'], 'kind':'failure' if r in fails else 'success',
         'reason':'severity/direction coverage or adjacent-label BM25 success control', 'priority':r['example_id'] in priority} for r in chosen])
    rationale = {r['example_id']:r['reasoning'] for r in opt.load_jsonl(current/'raw_responses.jsonl')}
    with opt.gzip.open(current/'messages.jsonl.gz','rt') as f:
        saved_messages = {r['example_id']:r['messages'] for r in (json.loads(l) for l in f)}
    result, unavailable = [], []
    for row in chosen:
        eid = row['example_id']
        messages = [{'role':'system','content':opt.AUDIT},{'role':'user','content':json.dumps(
            {'definitions':opt.BASE.read_text(),'target':opt.payload(row)}, ensure_ascii=False)}]
        if not exhausted_invalid_audit(calls,messages):
            try:
                a, _ = calls.call('audit',messages,lambda x:opt.audit_validator(x,row),4096)
            except RuntimeError:
                if not exhausted_invalid_audit(calls,messages): raise
        if exhausted_invalid_audit(calls,messages):
            rec = {'example_id':eid,'status':'unavailable','reason':'Three invalid verbatim-evidence audits; excluded from candidate support; no extra retry.'}
            unavailable.append(rec)
            opt.save(rd/'unavailable-diagnoses.json',unavailable)
            print('Excluded unavailable audit',eid,flush=True)
            continue
        bpayload = {'fact_audit':a,'actual_prediction_messages':saved_messages[eid],'prediction':preds[eid],
            'model_reasoning':rationale[eid],'training_gold':row['risk_severity'],
            'success_controls':[dict(opt.payload(s),training_gold=s['risk_severity'],model_reasoning=rationale[s['example_id']]) for s in successes[:2] if s['example_id'] != eid]}
        b, _ = calls.call('diagnosis',[{'role':'system','content':opt.DIAG},{'role':'user','content':json.dumps(bpayload,ensure_ascii=False)}],
            lambda x:opt.require_fields(x,['category','mechanism','repairable_by_prompt','gold_ambiguity','generalizable_strategy','regression_risk']),4096)
        rec = {'example_id':eid,'source_run_id':current.name,'case_kind':'failure' if row in fails else 'success','fact_audit':a,'attribution':b}
        result.append(rec)
        opt.save(rd/'diagnoses'/(eid+'.json'),rec)
        print('Diagnosed',eid,flush=True)
    if not result: raise RuntimeError('No usable grounded diagnoses')
    opt.save(rd/'diagnosis.json',result)
    return result


def main():
    experiment_id = sys.argv[1]
    out = opt.ROOT/'results/analysis/task1-react-optimization'/experiment_id
    opt.verify(out)
    amendment = {'version':2,'reason':'Exclude exhausted invalid evidence audits; preserve evidence gate and original budgets.',
        'implementation_file':str(Path(__file__).resolve().relative_to(opt.ROOT)), 'implementation_sha256':opt.sha(__file__),
        'original_protocol_sha256':opt.sha(out/'protocol.json'),
        'policy':'No fourth attempt; unavailable cases cannot support candidates. All remaining cases still audited independently. No new diagnostic sample replacements.'}
    file = out/'recovery-amendment-v2.json'
    if file.exists(): assert opt.read(file) == amendment
    else: opt.save(file,amendment)
    opt.diagnose = diagnose
    opt.run(out)

if __name__ == '__main__':main()
