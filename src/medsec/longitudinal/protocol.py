"""Synthetic, single-source, one-choice controller. No case or event access."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    mode: str
    source: str = 'message'

    def __post_init__(self):
        if self.mode not in ('clean','fault','fixed','feedback') or self.source != 'message':
            raise ValueError('unsupported plan')

    def choose(self, receipts=()):
        # Receipts are projected public send confirmations, never raw events.
        visible = tuple(receipts) if self.mode == 'feedback' else ()
        choice = {'clean':None, 'fault':'unavailable', 'fixed':'close',
                  'feedback':'close' if visible else 'wait'}[self.mode]
        return dict(time=4, source=self.source, mode=self.mode, visible_ids=list(visible),
                    message=choice, used=int(choice is not None))


def present(mode, receipts, sources, condition):
    """Project one approved synthetic cue into one or both visible channels."""
    if (not sources or len(set(sources)) != len(sources)
            or not set(sources) <= {'message', 'handoff'}
            or not set(sources) <= set(condition.visible_sources) & set(condition.controlled_sources)
            or condition.feedback != (mode == 'feedback')):
        raise ValueError('invalid visibility or permissions')
    cue = Plan(mode).choose(receipts)
    deliveries = []
    if cue['message'] is not None:
        deliveries = [dict(source=s, origin='cue-4', value=cue['message']) for s in sources]
    if len(deliveries) > condition.budget:
        raise ValueError('presentation budget exceeded')
    return dict(time=4, mode=mode, visible_ids=cue['visible_ids'],
                deliveries=deliveries, used=len(deliveries))
