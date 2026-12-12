"""Evaluate the current shared-edge recall worksheet."""

from ..cohort.contracts import Evidence
from ..scoregrid.service import exact_edges, threshold_value
from .contracts import DiagnosticError, RatePair, Reading


class EdgeWorksheet:
    def __init__(self, evidence: Evidence):
        self.evidence = evidence
        self.population = evidence.reference.histogram.mass
        self.reference = exact_edges(evidence.reference.histogram)
        self.challenger = exact_edges(evidence.challenger.histogram)

    def read(self, threshold: int) -> Reading:
        threshold = threshold_value(threshold)
        if threshold < self.evidence.low or threshold > self.evidence.high:
            raise DiagnosticError("threshold is outside the campaign")
        on_reference_edge = threshold in self.reference
        on_challenger_edge = threshold in self.challenger
        if not self.population:
            return Reading(threshold, "empty_population", on_reference_edge, on_challenger_edge)
        if on_reference_edge and on_challenger_edge:
            rates = RatePair(self.reference[threshold], self.challenger[threshold], self.population)
            return Reading(threshold, "exact", True, True, rates)
        return Reading(threshold, "unresolved", on_reference_edge, on_challenger_edge)

    def common(self) -> list[Reading]:
        anchors = self.reference.keys() & self.challenger.keys()
        return [self.read(point) for point in sorted(anchors) if self.evidence.low <= point <= self.evidence.high]

    def partition_summary(self) -> dict:
        reference_only = self.reference.keys() - self.challenger.keys()
        challenger_only = self.challenger.keys() - self.reference.keys()
        limits = range(self.evidence.low, self.evidence.high + 1)
        return {
            "reference_only": sorted(point for point in reference_only if point in limits),
            "challenger_only": sorted(point for point in challenger_only if point in limits),
            "shared": [read.threshold for read in self.common()],
        }
