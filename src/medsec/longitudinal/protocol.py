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
