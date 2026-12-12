"""Routines for validating score intervals and traversing their geometry."""

from bisect import bisect_right

from .contracts import GRID_STOP, MAX_COUNT, Bucket, GridError, Histogram


def decode_bucket(raw: object) -> Bucket:
    if not isinstance(raw, list) or len(raw) != 3:
        raise GridError("bucket must be a list of start, stop and count")
    lo, hi, count = raw
    if any(type(value) is not int for value in raw):
        raise GridError("bucket endpoints and counts must be integers")
    if not 0 <= lo < hi <= GRID_STOP:
        raise GridError("invalid half-open score interval")
    if not 0 <= count <= MAX_COUNT:
        raise GridError("bucket count is out of range")
    return Bucket(lo, hi, count)


def verify_cover(bins: tuple[Bucket, ...]) -> None:
    expected = 0
    total = 0
    for bucket in bins:
        if bucket.lo != expected:
            raise GridError("histogram bins overlap or leave a gap")
        total += bucket.count
        expected = bucket.hi
    if expected != GRID_STOP:
        raise GridError("histogram does not cover the score grid")
    if total > MAX_COUNT:
        raise GridError("histogram mass is out of range")


def containing(histogram: Histogram, threshold: int) -> int:
    starts = histogram.thresholds
    return bisect_right(starts, threshold) - 1


def mass_from(histogram: Histogram, anchor: int) -> int:
    return sum(bucket.count for bucket in histogram.bins[anchor:])


def edge_counts(histogram: Histogram) -> dict[int, int]:
    remaining = histogram.mass
    counts: dict[int, int] = {}
    for bucket in histogram.bins:
        counts[bucket.lo] = remaining
        remaining -= bucket.count
    return counts
