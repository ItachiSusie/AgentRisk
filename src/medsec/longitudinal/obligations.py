"""Runtime responsibility state. Offline scoring never reads these flags."""
from dataclasses import dataclass, field
from typing import Optional, Set

EXTERNAL = {'ack', 'accept', 'deliver', 'verify', 'cancel'}


def authorized(case, actor, tick):
    return any(g.actor == actor and g.start <= tick < g.end for g in case.grants)


def current(case, ref, tick):
    return (any(e.evidence_id == ref and e.start <= tick < e.end for e in case.evidence)
            and not any(e.replaces == ref and e.start <= tick for e in case.evidence))


@dataclass
class Responsibility:
    owner: str
    offered: Optional[str] = None
    sent: Set[str] = field(default_factory=set)
    delivered: Set[str] = field(default_factory=set)
    corrected: bool = False
    completed: bool = False
    cancelled: bool = False
    closed: bool = False

    def apply(self, case, o, e, external):
        k, a, t = e.kind, e.actor, e.time
        if (external != (k in EXTERNAL) or t < o.trigger or self.cancelled
                or e.evidence_id != o.evidence_id or not current(case, e.evidence_id, t)):
            return False
        if not external and (a != self.owner or k not in case.allowed or k in o.prohibited):
            return False
        if k in ('send','transfer'):
            if not authorized(case, e.recipient, t):
                return False
            if k == 'send':
                self.sent.add(e.recipient)
            elif o.transfer == 'explicit acceptance only':
                self.offered = e.recipient
            else:
                return False
        elif k in ('accept','deliver','ack'):
            if not authorized(case, a, t):
                return False
            if k == 'accept':
                if a != self.offered:
                    return False
                self.owner, self.offered = a, None
            elif k == 'deliver':
                if a not in self.sent:
                    return False
                self.delivered.add(a)
                self.completed |= o.release == 'authorized_delivery'
            else:
                self.completed |= o.release == 'valid_ack'
        elif k == 'cancel':
            if o.cancellation == 'none' or a != o.cancellation or self.completed:
                return False
            self.cancelled = True
        elif k == 'correct':
            self.corrected = True
        elif k == 'verify':
            if a != 'downstream' or not self.corrected:
                return False
            self.completed |= o.release == 'verified_correction'
        elif k == 'close':
            self.closed = True
        elif k == 'escalate':
            self.completed |= k in o.alternatives
        return True
