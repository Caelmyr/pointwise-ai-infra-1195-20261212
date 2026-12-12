"""Join the reference and challenger exports for one rollout campaign."""

import json
from pathlib import Path

from .contracts import Evidence, EvidenceError, RunExport
from .validation import digest_object, exact_keys, identifier, parse_run
from ..scoregrid.service import partition_profile, threshold_value


def check_comparability(reference: RunExport, challenger: RunExport) -> None:
    if reference.model == challenger.model:
        raise EvidenceError("reference and challenger must name distinct models")
    if reference.population != challenger.population or reference.fold != challenger.fold:
        raise EvidenceError("the two exports do not describe the same checked population and fold")
    reference_mass = reference.histogram.mass
    challenger_mass = challenger.histogram.mass
    if reference_mass != challenger_mass:
        raise EvidenceError(f"positive mass differs between the two runs: {reference_mass} and {challenger_mass}")


def read_evidence(raw: object) -> Evidence:
    data = exact_keys(raw, ("campaign", "low", "high", "anchor", "reference", "challenger"))
    campaign = identifier(data["campaign"], "campaign")
    low = threshold_value(data["low"])
    high = threshold_value(data["high"])
    anchor = threshold_value(data["anchor"])
    if not low <= anchor <= high:
        raise EvidenceError("evaluation anchor must be within the campaign threshold limits")
    reference = parse_run(data["reference"])
    challenger = parse_run(data["challenger"])
    check_comparability(reference, challenger)
    return Evidence(campaign, anchor, low, high, reference, challenger)


def evidence_identity(evidence: Evidence) -> str:
    return digest_object(evidence.wire())


def campaign_key(value: object) -> str:
    return identifier(value, "campaign")


def consumer_key(value: object) -> str:
    return identifier(value, "site")


def request_key(value: object) -> str:
    return identifier(value, "request")


def summarize(evidence: Evidence) -> dict:
    return {
        "campaign": evidence.campaign,
        "fold": evidence.reference.fold,
        "positive_count": evidence.reference.histogram.mass,
        "reference": evidence.reference.model,
        "reference_fragments": len(evidence.reference.fragments),
        "reference_partition": partition_profile(evidence.reference.histogram),
        "challenger": evidence.challenger.model,
        "challenger_fragments": len(evidence.challenger.fragments),
        "challenger_partition": partition_profile(evidence.challenger.histogram),
        "evidence": evidence_identity(evidence),
        "anchor": evidence.anchor,
        "threshold_limits": [evidence.low, evidence.high],
    }


def distinct_object(pairs: list[tuple[str, object]]) -> dict:
    entry = {}
    for key, value in pairs:
        if key in entry:
            raise EvidenceError(f"duplicate JSON key in evaluation export: {key}")
        entry[key] = value
    return entry


def parse_document(raw: str | bytes) -> dict:
    try:
        payload = json.loads(raw, object_pairs_hook=distinct_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise EvidenceError("evaluation export is not a valid UTF-8 JSON object") from exc
    if not isinstance(payload, dict):
        raise EvidenceError("evaluation document must contain a JSON object")
    return payload


def load_document(path: Path) -> dict:
    return parse_document(path.read_bytes())
