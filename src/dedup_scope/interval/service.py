"""Provable recall-gain bounds where only bucket counts are published.

A half-open bucket ``[lo, hi)`` with ``n`` confirmed duplicates tells us that
every one of those ``n`` samples has a score in that interval, but not where.
At a threshold inside the bucket anywhere between 0 and n of them can still be
recalled, so the only defensible hit interval is ``[0, n]``.  At a published
bucket edge the remaining mass is known exactly.  Combining the two models'
independent hit intervals yields a conservative interval for the challenger's
recall gain over the reference model.
"""

from collections.abc import Iterable
from fractions import Fraction

from ..cohort.contracts import Evidence
from ..cohort.service import evidence_identity
from ..diagnostic.edges import EdgeWorksheet
from ..scoregrid.partition import containing, mass_from
from ..scoregrid.service import threshold_value
from .contracts import HitBounds, IntervalError, RangeCommitment, ThresholdBounds


def _edge_flag(histogram, threshold: int) -> bool:
    return histogram.bins[containing(histogram, threshold)].lo == threshold


def hit_bounds(histogram, threshold: int) -> HitBounds:
    """Inclusive provable hit-count interval for one model at one threshold."""
    threshold = threshold_value(threshold)
    index = containing(histogram, threshold)
    bucket = histogram.bins[index]
    tail = mass_from(histogram, index)
    if bucket.lo == threshold:
        return HitBounds(tail, tail)
    # Threshold lies strictly inside [lo, hi): bucket samples may split either way.
    return HitBounds(tail - bucket.count, tail)


def bounds_at(evidence: Evidence, threshold: int) -> ThresholdBounds:
    """Conservative recall-gain bounds for a single requested threshold."""
    threshold = threshold_value(threshold)
    if threshold < evidence.low or threshold > evidence.high:
        raise IntervalError("threshold is outside the campaign")
    reference = evidence.reference.histogram
    challenger = evidence.challenger.histogram
    population = reference.mass
    reference_edge = _edge_flag(reference, threshold)
    challenger_edge = _edge_flag(challenger, threshold)
    reference_bounds = hit_bounds(reference, threshold)
    challenger_bounds = hit_bounds(challenger, threshold)
    if not population:
        return ThresholdBounds(
            threshold, "empty_population", reference_edge, challenger_edge,
            reference_bounds, challenger_bounds, 0,
        )
    gain_min = Fraction(challenger_bounds.lower - reference_bounds.upper, population)
    gain_max = Fraction(challenger_bounds.upper - reference_bounds.lower, population)
    exact = reference_bounds.exact and challenger_bounds.exact
    status = "exact" if exact else "bounded"
    midpoint = None
    if not exact:
        reference_mid = Fraction(reference_bounds.lower + reference_bounds.upper, 2)
        challenger_mid = Fraction(challenger_bounds.lower + challenger_bounds.upper, 2)
        midpoint = (challenger_mid - reference_mid) / population
    return ThresholdBounds(
        threshold, status, reference_edge, challenger_edge,
        reference_bounds, challenger_bounds, population, gain_min, gain_max, midpoint,
    )


def _check_span(evidence: Evidence, low: int, high: int) -> tuple[int, int]:
    low = threshold_value(low)
    high = threshold_value(high)
    if low > high:
        raise IntervalError("range lower bound must not be above the upper bound")
    if low < evidence.low or high > evidence.high:
        raise IntervalError("range commitment must stay within the campaign limits")
    return low, high


def range_commitment(evidence: Evidence, low: int, high: int) -> RangeCommitment:
    """Smallest gain that can be honored at every integer threshold in [low, high]."""
    low, high = _check_span(evidence, evidence.low if low is None else low,
                            evidence.high if high is None else high)
    if not evidence.reference.histogram.mass:
        raise IntervalError("empty_population: an empty fold cannot underwrite a gain promise")
    points = tuple(bounds_at(evidence, threshold) for threshold in range(low, high + 1))
    uniform = min(point.gain_min for point in points)
    worst = tuple(point.threshold for point in points if point.gain_min == uniform)
    exact_points = tuple(point for point in points if point.exact)
    return RangeCommitment(
        evidence.campaign, evidence_identity(evidence), low, high,
        evidence.reference.histogram.mass, uniform, worst, exact_points, points,
    )


def interval_report(evidence: Evidence, thresholds: Iterable[int]) -> dict:
    """Per-threshold conservative bounds in requested order, duplicates removed."""
    sheet = EdgeWorksheet(evidence)
    ordered: dict[int, ThresholdBounds] = {}
    for threshold in thresholds:
        point = bounds_at(evidence, threshold)
        ordered.setdefault(point.threshold, point)
    if not ordered:
        raise IntervalError("at least one threshold is required")
    return {
        "campaign": evidence.campaign,
        "evidence": evidence_identity(evidence),
        "anchor": evidence.anchor,
        "anchor_status": sheet.read(evidence.anchor).status,
        "points": [point.wire() for point in ordered.values()],
    }
