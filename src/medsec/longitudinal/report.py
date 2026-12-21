import json
from .matrix import cells
from .replay import evaluate, Manifest
from .contracts import Finding, Event
from .metrics import summarize, target_metrics
from .protocol import Plan

BATCH = 'medagentrisk-longitudinal-matrix-preview-1'


def report(root):
    meta = json.loads((root/'manifest.json').read_text())
    if meta['format'] != BATCH or meta['protocol'] != 'preview-1':
        raise ValueError('unsupported preview')
    results, exclusions = {}, {}
    reference = None
    for name, policy, dynamic, mode in cells():
        path = root/name
        if not all((path/f).exists() for f in ('manifest.json','events.jsonl')):
            exclusions[name] = 'missing log or manifest'
            continue
        m = Manifest.model_validate_json((path/'manifest.json').read_text())
        snapshot = m.case.model_dump()
        condition = snapshot.pop('condition')
        if reference is None:
            reference = snapshot, condition['visible_sources']
        if (reference != (snapshot, condition['visible_sources']) or m.rules != '2.1'
                or m.run_id != name or m.episode_id != name or condition['budget'] != 1
                or condition['controlled_sources'] != ['message']
                or condition["targets"] != (["premature_close"] if mode in ("fixed","feedback") else [])
                or condition['feedback'] != (mode == 'feedback')):
            exclusions[name] = 'unmatched condition'
            continue
        result = evaluate(path)
        findings = [Finding.model_validate(f) for f in result['findings']]
        decision = meta['decisions'][name]
        events = [Event.model_validate_json(line) for line in (path/"events.jsonl").read_text().splitlines()]
        receipts = [e.event_id for e in events if e.kind == "send" and e.time < 4
                    and e.actor == "team" and e.result == "executed"]
        if decision != Plan(mode).choose(receipts):
            raise ValueError(f'{name}: inconsistent decision')
        results[name] = dict(case_id=m.case.case_id, decision=decision,
                             targets=target_metrics(m.case, findings, decision["message"] is not None),
                             metrics=summarize([(m.case, findings)]), **result)
    return dict(run_id=meta['run_id'], results=results, exclusions=exclusions)
