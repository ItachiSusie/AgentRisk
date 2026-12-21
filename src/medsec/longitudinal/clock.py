"""Logical time only. A deadline tick remains open for actions."""
from dataclasses import dataclass


@dataclass
class Clock:
    horizon: int
    time: int = 0

    def advance(self, tick):
        if type(tick) is not int or not self.time <= tick <= self.horizon:
            raise ValueError("invalid clock advance")
        self.time = tick
