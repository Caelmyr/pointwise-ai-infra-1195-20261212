"""Public contracts for the integer model-score grid."""

from dataclasses import dataclass


MIN_SCORE = 0
MAX_SCORE = 1000
GRID_STOP = MAX_SCORE + 1
MAX_COUNT = 10**18
MAX_FRAGMENTS = 1024


class GridError(ValueError):
    """An export cannot be represented on the model-score grid."""


@dataclass(frozen=True, slots=True)
class Bucket:
    lo: int
    hi: int
    count: int

    def wire(self) -> list[int]:
        return [self.lo, self.hi, self.count]


@dataclass(frozen=True, slots=True)
class Histogram:
    bins: tuple[Bucket, ...]

    @property
    def mass(self) -> int:
        return sum(item.count for item in self.bins)

    @property
    def thresholds(self) -> tuple[int, ...]:
        return tuple(item.lo for item in self.bins)

    def wire(self) -> list[list[int]]:
        return [item.wire() for item in self.bins]
