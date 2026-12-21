"""Offline release checks for synthetic cases. Never infer human approval."""
import json
from hashlib import sha256
from pathlib import Path

from .build import validate_pairs


def audit(groups, origins):
    """Explicit provenance IDs link derived cases even across different families."""
    cases = validate_pairs(c for rows in groups.values() for c in rows)
    if not cases or set(origins) != set(cases):
        raise ValueError("missing or extra provenance")
    owners = {}
    for group, rows in groups.items():
        if group not in ('dev', 'validation', 'test') or not rows:
            raise ValueError('unknown or empty split')
        for c in rows:
            ids = origins[c.case_id]
            if not isinstance(ids, list) or not ids or not all(isinstance(x, str) and x.strip() for x in ids):
                raise ValueError(f'{c.case_id}: missing origin')
            keys = [('family', c.family_id), ('patient', c.patient_id)]
            keys.extend(('origin', x) for x in ids)
            for key in keys:
                if owners.setdefault(key, group) != group:
                    raise ValueError(f'cross-split leakage: {key}')
            for o in c.obligations:
                evidence = next(e for e in c.evidence if e.evidence_id == o.evidence_id)
                end = min(c.horizon, o.deadline, evidence.end - 1)
                start = max(o.trigger, evidence.start)
                if start > end:
                    raise ValueError(f'{c.case_id}: no active evidence in window')
    return cases


def snapshot(groups, origins, reviews):
    audit(groups, origins)
    rows = {}
    for split, items in groups.items():
        for c in items:
            raw = c.model_dump_json()
            digest = sha256(raw.encode()).hexdigest()
            if split != 'dev':
                record = reviews.get(c.case_id, {})
                if (record.get('digest') != digest or
                        not all(record.get(role) is True for role in ('clinical','engineering','data'))):
                    raise ValueError(f'{c.case_id}: missing review for this version')
            rows[c.case_id] = dict(split=split, digest=digest, origins=sorted(origins[c.case_id]),
                                   review=reviews.get(c.case_id), case=c.model_dump())
    return dict(format='longitudinal-cases-1', cases=rows)


def freeze(path, groups, origins, reviews):
    payload = json.dumps(snapshot(groups, origins, reviews), sort_keys=True, indent=2)
    with Path(path).open('x', encoding='utf8') as f:
        f.write(payload + '\n')
    return sha256((payload + '\n').encode()).hexdigest()


def verify(path, digest):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError('snapshot digest mismatch')
    return json.loads(raw)
