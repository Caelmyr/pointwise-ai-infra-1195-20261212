"""Operations exposed by sites that share integer score histograms."""

from collections.abc import Iterable

from .contracts import GRID_STOP, MAX_FRAGMENTS, MAX_SCORE, Bucket, GridError, Histogram
from .partition import containing, decode_bucket, edge_counts, mass_from, verify_cover


def threshold_value(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_SCORE:
        raise GridError(f"threshold must be an integer between 0 and {MAX_SCORE}")
    return value


def read_histogram(raw: object) -> Histogram:
    if not isinstance(raw, list) or not 1 <= len(raw) <= GRID_STOP:
        raise GridError("histogram must be a nonempty list of score buckets")
    bins = tuple(decode_bucket(item) for item in raw)
    verify_cover(bins)
    return Histogram(bins)


def merge_fragments(fragments: Iterable[Histogram]) -> Histogram:
    fragments = iter(fragments)
    first = next(fragments, None)
    if first is None:
        raise GridError("export has no fragments")
    counts = [bucket.count for bucket in first.bins]
    geometry = tuple((bucket.lo, bucket.hi) for bucket in first.bins)
    for number, fragment in enumerate(fragments, start=2):
        if number > MAX_FRAGMENTS:
            raise GridError("too many histogram fragments")
        if tuple((b.lo, b.hi) for b in fragment.bins) != geometry:
            raise GridError("a producer's fragments must use the same partition")
        for i, bucket in enumerate(fragment.bins):
            counts[i] += bucket.count
    merged = tuple(Bucket(lo, hi, count) for (lo, hi), count in zip(geometry, counts, strict=True))
    verify_cover(merged)
    return Histogram(merged)


def known_at(histogram: Histogram, threshold: int) -> int | None:
    """Return the known count at a published bin edge."""
    threshold = threshold_value(threshold)
    index = containing(histogram, threshold)
    if histogram.bins[index].lo != threshold:
        return None
    return mass_from(histogram, index)


def exact_edges(histogram: Histogram) -> dict[int, int]:
    return edge_counts(histogram)


def coarsen(histogram: Histogram, retained: Iterable[int]) -> Histogram:
    cuts = set(retained)
    if 0 not in cuts or not cuts <= set(histogram.thresholds):
        raise GridError("coarsening must preserve the origin and use existing edges")
    combined: list[Bucket] = []
    for bucket in histogram.bins:
        if bucket.lo in cuts:
            combined.append(bucket)
            continue
        current = combined[-1]
        combined[-1] = Bucket(current.lo, bucket.hi, current.count + bucket.count)
    return Histogram(tuple(combined))


def partition_profile(histogram: Histogram) -> dict:
    """Describe the resolution of an export without expanding its counts."""
    occupied = [bucket for bucket in histogram.bins if bucket.count]
    widest = None
    if occupied:
        candidate = max(occupied, key=lambda bucket: (bucket.hi - bucket.lo, bucket.count, -bucket.lo))
        widest = candidate.wire()
    single_score_mass = sum(bucket.count for bucket in occupied if bucket.hi - bucket.lo == 1)
    return {
        "buckets": len(histogram.bins),
        "occupied_buckets": len(occupied),
        "mass": histogram.mass,
        "single_score_mass": single_score_mass,
        "widest_occupied": widest,
    }


def exact_window_mass(histogram: Histogram, start: int, stop: int) -> int | None:
    """A score window's mass is available when both endpoints are known."""
    start = threshold_value(start)
    if type(stop) is not int or not start < stop <= GRID_STOP:
        raise GridError("window stop must be above the start and within the score grid")
    lookup = exact_edges(histogram)
    lookup[GRID_STOP] = 0
    if start not in lookup or stop not in lookup:
        return None
    return lookup[start] - lookup[stop]


def grouped_windows(histogram: Histogram, edges: Iterable[int]) -> list[dict]:
    """Read adjacent exact windows for a producer's public worksheet."""
    boundaries = list(edges)
    if len(boundaries) < 2 or boundaries != sorted(set(boundaries)):
        raise GridError("window edges must be strictly ordered")
    result = []
    for start, stop in zip(boundaries, boundaries[1:]):
        count = exact_window_mass(histogram, start, stop)
        result.append({"start": start, "stop": stop, "mass": count})
    return result
