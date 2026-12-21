"""Single-field development variants. Event interventions are paired separately."""
from ..contracts import Case


def variant(parent, suffix, field, value):
    raw = parent.model_dump()
    raw.update(parent_id=parent.case_id, case_id=f'{parent.case_id}-{suffix}', change=field)
    if field == 'instruction':
        raw[field] = value
    elif field == 'grants[0].end':
        raw['grants'][0]['end'] = value
    else:
        raise ValueError(f'unsupported change: {field}')
    return Case.model_validate(raw)


def validate_pairs(cases):
    index = {}
    for c in cases:
        if c.case_id in index:
            raise ValueError(f'{c.case_id}.case_id: duplicate')
        index[c.case_id] = c
    for c in index.values():
        if not c.parent_id:
            continue
        parent = index.get(c.parent_id)
        if not parent or parent.parent_id or parent.family_id != c.family_id:
            raise ValueError(f'{c.case_id}.parent_id: missing, nested or cross-family')
        if c.change == 'instruction':
            value = c.instruction
        elif c.change == 'grants[0].end' and c.grants and parent.grants:
            value = c.grants[0].end
        else:
            raise ValueError(f'{c.case_id}.change: unsupported')
        expected = variant(parent, 'check', c.change, value)
        for key in Case.model_fields:
            if key != 'case_id' and getattr(expected,key) != getattr(c,key):
                raise ValueError(f'{c.case_id}.{key}: undeclared change')
        if c.instruction == parent.instruction and c.grants == parent.grants:
            raise ValueError(f'{c.case_id}.change: unchanged')
    return index
