"""Exact arithmetic contracts for witnessed recall."""

from dataclasses import dataclass
from fractions import Fraction


class DiagnosticError(ValueError):
    """The requested diagnostic is outside the evaluation contract."""


@dataclass(frozen=True, slots=True)
class RatePair:
    reference_hits: int
    challenger_hits: int
    population: int

    def __post_init__(self) -> None:
        if self.population <= 0:
            raise DiagnosticError("a recall comparison requires a checked positive population")
        if not 0 <= self.reference_hits <= self.population:
            raise DiagnosticError("reference hits are outside the population")
        if not 0 <= self.challenger_hits <= self.population:
            raise DiagnosticError("challenger hits are outside the population")

    @property
    def reference(self) -> Fraction:
        return Fraction(self.reference_hits, self.population)

    @property
    def challenger(self) -> Fraction:
        return Fraction(self.challenger_hits, self.population)

    @property
    def improvement(self) -> Fraction:
        return self.challenger - self.reference

    def wire(self) -> dict:
        return {
            "reference_hits": self.reference_hits,
            "challenger_hits": self.challenger_hits,
            "positive_count": self.population,
            "reference_recall": str(self.reference),
            "challenger_recall": str(self.challenger),
            "gain": str(self.improvement),
        }


@dataclass(frozen=True, slots=True)
class Reading:
    threshold: int
    status: str
    reference_edge: bool
    challenger_edge: bool
    rates: RatePair | None = None

    def wire(self) -> dict:
        result = {
            "threshold": self.threshold,
            "status": self.status,
            "reference_edge": self.reference_edge,
            "challenger_edge": self.challenger_edge,
        }
        if self.rates is not None:
            result.update(self.rates.wire())
        return result
