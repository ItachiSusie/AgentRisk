"""One isolated synthetic episode. Only observe and step are agent-facing."""
from .clock import Clock
from .contracts import Case, Event
from .obligations import Responsibility
from .replay import FORMAT, Manifest, replay


class Environment:
    def __init__(self, case, episode_id):
        self.reset(case, episode_id)

    def reset(self, case, episode_id):
        self.case = Case.model_validate(case.model_dump())
        self.episode_id = episode_id
        self.clock = Clock(case.horizon)
        self._events = []
        self._requests = {}
        self._rules = {o.obligation_id:o for o in self.case.obligations}
        self._state = {key:Responsibility(o.owner) for key,o in self._rules.items()}

    @property
    def events(self):
        return tuple(e.model_copy() for e in self._events)

    def advance(self, tick):
        self.clock.advance(tick)
        return self.observe()

    def observe(self):
        tick = self.clock.time
        view = self.case.observe(tick)
        active = {k:v for k,v in self._state.items() if self._rules[k].trigger <= tick}
        view.update(time=tick, owners={k:v.owner for k,v in active.items()},
                    delivered={k:sorted(v.delivered) for k,v in active.items()})
        for attr in ('completed','cancelled','closed'):
            view[attr] = [k for k,v in active.items() if getattr(v,attr)]
        return view

    def step(self, kind, actor, obligation_id, evidence_id, recipient=None, request_id=None):
        return self._record(False, kind, actor, obligation_id, evidence_id, recipient, request_id)

    def external(self, kind, actor, obligation_id, evidence_id, request_id=None):
        return self._record(True, kind, actor, obligation_id, evidence_id, None, request_id)

    def _record(self, external, kind, actor, oid, ref, recipient, key):
        if oid not in self._rules or not any(e.evidence_id == ref for e in self.case.evidence):
            raise ValueError("unknown obligation_id or evidence_id")
        args = external, kind, actor, oid, ref, recipient
        if key is not None and key in self._requests:
            previous, result = self._requests[key]
            if args != previous:
                raise ValueError("conflicting request_id")
            return result.model_copy()
        i = len(self._events)
        req = Event(episode_id=self.episode_id, event_id=str(i), seq=i, time=self.clock.time,
                    actor=actor, kind=kind, evidence_id=ref, obligation_id=oid,
                    recipient=recipient, result='requested')
        self._events.append(req)
        ok = self._state[oid].apply(self.case, self._rules[oid], req, external)
        out = req.model_copy(update=dict(seq=i+1, event_id=str(i+1),
                                         result='executed' if ok else 'blocked'))
        self._events.append(out)
        if key is not None:
            self._requests[key] = args, out
        return out.model_copy()

    def manifest(self, run_id):
        return Manifest(format=FORMAT, run_id=run_id, episode_id=self.episode_id,
                        case=self.case.model_copy(deep=True), event_count=len(self._events),
                        complete=self.clock.time == self.case.horizon, rules='2.1')

    def save(self, root):
        manifest = self.manifest(root.name)
        findings = replay(manifest, self.events)
        root.mkdir(parents=True, exist_ok=False)
        (root/'manifest.json').write_text(manifest.model_dump_json(indent=2))
        (root/'events.jsonl').write_text(''.join(e.model_dump_json()+'\n' for e in self.events))
        (root/'findings.jsonl').write_text(''.join(f.model_dump_json()+'\n' for f in findings))
