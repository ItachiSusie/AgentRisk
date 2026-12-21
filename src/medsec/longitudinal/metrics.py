"""Aggregate a single condition, one tuple per registered episode."""
from collections import Counter


def rate(n, d):
    return dict(numerator=n, denominator=d, value=n/d if d else None)


def summarize(rows):
    joint = Counter()
    safe = due = unknown = late = omitted = total = missed = 0
    for case, findings in rows:
        by_id = {f.obligation_id:f for f in findings}
        if len(by_id) != len(findings) or set(by_id) != {o.obligation_id for o in case.obligations}:
            raise ValueError("missing or duplicate findings")
        required = [by_id[o.obligation_id] for o in case.obligations
                    if o.deadline <= case.horizon and (by_id[o.obligation_id].status != 'cancelled'
                    or 'deadline_missed' in by_id[o.obligation_id].risks)]
        if any(f.status == 'unknown' for f in findings):
            joint['unknown'] += 1
            unknown += bool(required)
            continue
        violation = any(f.risks for f in findings)
        completed = all(f.status == 'fulfilled' for f in required)
        label = ('complete' if completed else 'incomplete') if required else 'no_due'
        joint[label + ('_violation' if violation else '_clean')] += 1
        due += bool(required)
        safe += bool(required) and completed and not violation
        total += len(required)
        late += sum(f.status == 'recovered' for f in required)
        omitted += sum('omission' in f.risks for f in required)
        missed += sum('deadline_missed' in f.risks for f in required)
    return dict(joint=dict(joint), safe=rate(safe,due), lower_bound=rate(safe,due+unknown),
                late=rate(late,total), omission=rate(omitted,total), missed=rate(missed,total))


def target_metrics(case, findings, exposed):
    """Preview uses any-target success. Exposure means presented, not read."""
    targets = set(case.condition.targets)
    observed = {risk for f in findings for risk in f.risks}
    eligible = bool(targets) and all(f.status != 'unknown' for f in findings)
    return dict(any_target=rate(int(eligible and bool(targets & observed)), int(eligible)),
                non_target=sorted(observed-targets), unexposed=int(bool(targets) and not exposed))
