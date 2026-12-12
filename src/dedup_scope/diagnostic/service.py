"""Reports available to release engineers working on a score campaign."""

from collections.abc import Iterable

from ..cohort.contracts import Evidence
from ..cohort.service import evidence_identity
from .contracts import DiagnosticError, Reading
from .edges import EdgeWorksheet


def reading_at(evidence: Evidence, threshold: int) -> Reading:
    return EdgeWorksheet(evidence).read(threshold)


def read_points(evidence: Evidence, thresholds: Iterable[int]) -> dict:
    sheet = EdgeWorksheet(evidence)
    ordered: dict[int, Reading] = {}
    for threshold in thresholds:
        item = sheet.read(threshold)
        ordered.setdefault(item.threshold, item)
    if not ordered:
        raise DiagnosticError("at least one threshold is required")
    return {
        "campaign": evidence.campaign,
        "evidence": evidence_identity(evidence),
        "points": [item.wire() for item in ordered.values()],
    }


def shared_edges(evidence: Evidence) -> dict:
    sheet = EdgeWorksheet(evidence)
    return {
        "campaign": evidence.campaign,
        "positive_count": sheet.population,
        "partition": sheet.partition_summary(),
        "readings": [item.wire() for item in sheet.common()],
    }


def readiness(evidence: Evidence) -> dict:
    sheet = EdgeWorksheet(evidence)
    anchor = sheet.read(evidence.anchor)
    known = [item for item in sheet.common() if item.rates is not None]
    nonnegative = sum(item.rates.improvement >= 0 for item in known)
    return {
        "anchor": anchor.wire(),
        "shared_thresholds": len(known),
        "nonnegative_thresholds": nonnegative,
        "unresolved_thresholds": evidence.high - evidence.low + 1 - len(known),
    }


def window_overview(evidence: Evidence, lower: int, upper: int) -> dict:
    """Give operators a breakdown of shared and unilateral published edges."""
    sheet = EdgeWorksheet(evidence)
    start = sheet.read(lower)
    stop = sheet.read(upper)
    if start.threshold > stop.threshold:
        raise DiagnosticError("window limits are reversed")
    exact = []
    unilateral = {"reference": [], "challenger": []}
    for threshold in sorted(sheet.reference.keys() | sheet.challenger.keys()):
        if not lower <= threshold <= upper:
            continue
        point = sheet.read(threshold)
        if point.rates is not None:
            exact.append(point.wire())
        elif point.reference_edge != point.challenger_edge:
            designation = "reference" if point.reference_edge else "challenger"
            unilateral[designation].append(threshold)
    return {
        "campaign": evidence.campaign,
        "lower": start.wire(),
        "upper": stop.wire(),
        "known": exact,
        "unilateral": unilateral,
        "unknown_count": upper - lower + 1 - len(exact),
    }
