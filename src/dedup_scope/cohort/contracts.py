"""Evaluation inputs that may be shared with the release team."""

from dataclasses import dataclass

from ..scoregrid.contracts import Histogram


class EvidenceError(ValueError):
    """The exports do not identify comparable evidence."""


@dataclass(frozen=True, slots=True)
class Fragment:
    name: str
    histogram: Histogram

    def wire(self) -> dict:
        return {"id": self.name, "bins": self.histogram.wire()}


@dataclass(frozen=True, slots=True)
class RunExport:
    model: str
    population: str
    fold: str
    fragments: tuple[Fragment, ...]
    histogram: Histogram

    def wire(self) -> dict:
        return {
            "model": self.model,
            "population": self.population,
            "fold": self.fold,
            "fragments": [item.wire() for item in self.fragments],
        }


@dataclass(frozen=True, slots=True)
class Evidence:
    campaign: str
    anchor: int
    low: int
    high: int
    reference: RunExport
    challenger: RunExport

    def wire(self) -> dict:
        return {
            "campaign": self.campaign,
            "anchor": self.anchor,
            "low": self.low,
            "high": self.high,
            "reference": self.reference.wire(),
            "challenger": self.challenger.wire(),
        }
