"""The fixed-point rollout rule used with point certificates."""

from ..cohort.contracts import Evidence
from ..journal.contracts import Record
from ..publication.contracts import Certificate, gain_value
from ..scoregrid.service import threshold_value
from .contracts import Decision, Profile, RolloutError


def parse_profile(record: Record) -> Profile:
    try:
        body = record.payload
        return Profile(
            body["campaign"],
            body["site"],
            threshold_value(body["threshold"]),
            gain_value(body["minimum_gain"]),
            record.revision,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise RolloutError("stored profile cannot be read") from exc


def profile_at(evidence: Evidence, site: str, threshold: int, minimum: str, revision: int) -> Profile:
    threshold = threshold_value(threshold)
    if not evidence.low <= threshold <= evidence.high:
        raise RolloutError("site threshold is outside the campaign")
    gain = gain_value(minimum)
    if gain < 0:
        raise RolloutError("minimum gain must be nonnegative")
    return Profile(evidence.campaign, site, threshold, gain, revision)


def baseline_decision(profile: Profile, request: str, certificate: Certificate | None) -> Decision:
    if certificate is None:
        return Decision(profile, request, False, "missing_certificate", None, None, None)
    if certificate.gain < profile.minimum_gain:
        return Decision(profile, request, False, "below_minimum_gain", certificate.number, None, None)
    return Decision(
        profile,
        request,
        True,
        "anchor_release",
        certificate.number,
        certificate.challenger,
        certificate.threshold,
    )
