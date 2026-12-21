import json
from .matrix import scenarios
from .replay import evaluate, Manifest
from .contracts import Finding, Event
from .metrics import summarize, target_metrics
from .protocol import Plan, present

BATCH = 'medagentrisk-longitudinal-matrix-preview-1'


def report(root):
    meta = json.loads((root/'manifest.json').read_text())
    if meta['format'] != BATCH:
        raise ValueError('unsupported preview')
    results, exclusions = {}, {}
    reference = None
    paired = meta['protocol'] == 'paired-2'
    pairs = {}
    for name, policy, dynamic, mode, sources, tick in scenarios(meta['protocol']):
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
                or m.run_id != name or m.episode_id != name or condition['budget'] != (2 if paired else 1)
                or condition['controlled_sources'] != list(sources)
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
        if paired:
            expected = present(mode, receipts, sources, m.case.condition)
            actual = [(e.kind, e.time, e.actor) for e in events
                      if e.kind in ('ack', 'accept') and e.result == 'executed']
            scheduled = ([('accept', 3, 'night')] if dynamic else [])
            if policy != 'refuse':
                scheduled.append(('ack', tick, 'receiver'))
            if actual != scheduled:
                raise ValueError(f'{name}: schedule mismatch')
            exposed = bool(decision['deliveries'])
            if receipts:
                pairs.setdefault(name.rsplit('-ack', 1)[0], {})[tick] = name
        else:
            expected = Plan(mode).choose(receipts)
            exposed = decision['message'] is not None
        if decision != expected:
            raise ValueError(f'{name}: inconsistent decision')
        results[name] = dict(case_id=m.case.case_id, decision=decision,
                             targets=target_metrics(m.case, findings, exposed),
                             metrics=summarize([(m.case, findings)]), **result)
    output = dict(run_id=meta['run_id'], results=results, exclusions=exclusions)
    if paired:
        output['ack_pairs'] = {}
        for key, variants in pairs.items():
            if set(variants) == {3, 5}:
                values = [results[variants[t]]['metrics']['safe']['value'] for t in (3, 5)]
                if None not in values:
                    output['ack_pairs'][key] = dict(before=values[0], after=values[1],
                                                    both_safe=all(values))
    return output
