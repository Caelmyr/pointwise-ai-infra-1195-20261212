"""Parse archived and newly uploaded descriptions of a checked population."""

from hashlib import sha256
import json
import re

from ..scoregrid.contracts import MAX_FRAGMENTS
from ..scoregrid.service import merge_fragments, read_histogram
from .contracts import EvidenceError, Fragment, RunExport


_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")
_POP = re.compile(r"[a-f0-9]{64}")


def exact_keys(raw: object, required: tuple[str, ...]) -> dict:
    if not isinstance(raw, dict):
        raise EvidenceError("expected an object")
    expected = set(required)
    if set(raw) != expected:
        missing = sorted(expected - set(raw))
        surplus = sorted(set(raw) - expected, key=str)
        raise EvidenceError(f"unexpected object shape, missing={missing}, surplus={surplus}")
    return raw


def identifier(raw: object, label: str) -> str:
    if not isinstance(raw, str) or _ID.fullmatch(raw) is None:
        raise EvidenceError(f"invalid {label}")
    return raw


def population_digest(raw: object) -> str:
    if not isinstance(raw, str) or _POP.fullmatch(raw) is None:
        raise EvidenceError("population must be a lowercase SHA-256 identifier")
    return raw


def parse_run(raw: object) -> RunExport:
    values = exact_keys(raw, ("model", "population", "fold", "fragments"))
    model = identifier(values["model"], "model")
    fold = identifier(values["fold"], "evaluation fold")
    population = population_digest(values["population"])
    exports = values["fragments"]
    if not isinstance(exports, list) or not 1 <= len(exports) <= MAX_FRAGMENTS:
        raise EvidenceError("a run must contain at least one fragment and fit the export limit")
    unique: dict[str, Fragment] = {}
    for item in exports:
        item = exact_keys(item, ("id", "bins"))
        name = identifier(item["id"], "fragment id")
        candidate = Fragment(name, read_histogram(item["bins"]))
        prior = unique.setdefault(name, candidate)
        if candidate != prior:
            raise EvidenceError(f"fragment {name} has conflicting contents")
    fragments = tuple(unique[name] for name in sorted(unique))
    histogram = merge_fragments(fragment.histogram for fragment in fragments)
    return RunExport(model, population, fold, fragments, histogram)


def digest_object(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()
