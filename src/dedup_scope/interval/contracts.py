"""Conservative recall-gain contracts derived from coarse score buckets."""

from dataclasses import dataclass
from fractions import Fraction


class IntervalError(ValueError):
    """A range commitment cannot be derived from the available evidence."""


@dataclass(frozen=True, slots=True)
class HitBounds:
    """Inclusive [lower, upper] hit counts still provable at one threshold."""

    lower: int
    upper: int

    @property
    def exact(self) -> bool:
        return self.lower == self.upper

    def wire(self) -> list[int]:
        return [self.lower, self.upper]


@dataclass(frozen=True, slots=True)
class ThresholdBounds:
    threshold: int
    status: str
    reference_edge: bool
    challenger_edge: bool
    reference_hits: HitBounds
    challenger_hits: HitBounds
    population: int
    gain_min: Fraction | None = None
    gain_max: Fraction | None = None
    midpoint_gain: Fraction | None = None

    @property
    def exact(self) -> bool:
        return self.reference_hits.exact and self.challenger_hits.exact

    def wire(self) -> dict:
        result = {
            "threshold": self.threshold,
            "status": self.status,
            "reference_edge": self.reference_edge,
            "challenger_edge": self.challenger_edge,
            "reference_hits": self.reference_hits.wire(),
            "challenger_hits": self.challenger_hits.wire(),
            "positive_count": self.population,
        }
        if self.gain_min is not None:
            result["gain_min"] = str(self.gain_min)
            result["gain_max"] = str(self.gain_max)
            if self.exact:
                result["gain"] = str(self.gain_min)
        if self.midpoint_gain is not None:
            # Explicitly non-guaranteed: a bucket midpoint is never evidence.
            result["illustrative_midpoint_gain"] = str(self.midpoint_gain)
        return result


@dataclass(frozen=True, slots=True)
class RangeCommitment:
    campaign: str
    evidence: str
    low: int
    high: int
    population: int
    uniform_gain: Fraction
    worst_thresholds: tuple[int, ...]
    exact_points: tuple[ThresholdBounds, ...]
    points: tuple[ThresholdBounds, ...]

    def wire(self) -> dict:
        return {
            "campaign": self.campaign,
            "evidence": self.evidence,
            "scope": [self.low, self.high],
            "positive_count": self.population,
            "uniform_gain": str(self.uniform_gain),
            "worst_thresholds": list(self.worst_thresholds),
            "exact_points": [point.wire() for point in self.exact_points],
            "points": [point.wire() for point in self.points],
        }
