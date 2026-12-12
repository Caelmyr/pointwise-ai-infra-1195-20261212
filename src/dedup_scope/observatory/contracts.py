"""Observability contracts for rollout reporting tools."""

from dataclasses import dataclass


class ObservationError(ValueError):
    """An observation request is too large or ill-formed."""


def positive_option(value: object, label: str, maximum: int) -> int:
    if type(value) is not int or not 1 <= value <= maximum:
        raise ObservationError(f"{label} must be an integer between 1 and {maximum}")
    return value


@dataclass(frozen=True, slots=True)
class Benchmark:
    rounds: int
    payload_fragments: int
    operations: int
    throughput: float
    p95_ms: float
    peak_bytes: int
    exact_points: int

    def wire(self) -> dict:
        return {
            "rounds": self.rounds,
            "payload_fragments": self.payload_fragments,
            "operations": self.operations,
            "throughput_per_second": self.throughput,
            "p95_ms": self.p95_ms,
            "peak_bytes": self.peak_bytes,
            "exact_points": self.exact_points,
        }


@dataclass(frozen=True, slots=True)
class Comparison:
    seed: int
    cases: int
    mismatches: tuple[dict, ...]

    def wire(self) -> dict:
        return {
            "seed": self.seed,
            "cases": self.cases,
            "ok": not self.mismatches,
            "mismatches": list(self.mismatches),
        }
