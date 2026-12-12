"""Build and read back shared-edge and coarse-bucket release records."""

from ..cohort.contracts import Evidence
from ..cohort.service import evidence_identity
from ..diagnostic.contracts import Reading
from ..interval.contracts import RangeCommitment
from ..scoregrid.service import threshold_value
from .contracts import (
    CannotIssue, Certificate, POINT_KIND, PublicationError, RANGE_KIND, gain_value,
)


def make_point_certificate(evidence: Evidence, reading: Reading) -> Certificate:
    if reading.threshold != evidence.anchor:
        raise CannotIssue("fixed release requires the campaign anchor")
    if reading.rates is None:
        raise CannotIssue(f"anchor has no exact recall evidence: {reading.status}")
    if reading.rates.improvement < 0:
        raise CannotIssue("a negative recall gain cannot be published")
    fingerprint = evidence_identity(evidence)
    return Certificate(
        evidence.campaign, fingerprint, f"{evidence.campaign}.{fingerprint[:16]}",
        evidence.reference.model, evidence.challenger.model, evidence.anchor, reading.rates.improvement,
    )


def make_range_certificate(evidence: Evidence, commitment: RangeCommitment) -> Certificate:
    """Issue one uniform conservative guarantee over a whole integer span."""
    fingerprint = evidence_identity(evidence)
    if commitment.evidence != fingerprint or commitment.campaign != evidence.campaign:
        raise CannotIssue("range commitment does not identify the stored evidence")
    if commitment.uniform_gain < 0:
        raise CannotIssue("a negative recall gain cannot be published")
    number = (
        f"{evidence.campaign}.{fingerprint[:16]}"
        f".r{commitment.low}-{commitment.high}"
    )
    return Certificate(
        evidence.campaign, fingerprint, number,
        evidence.reference.model, evidence.challenger.model,
        evidence.anchor, commitment.uniform_gain,
        RANGE_KIND, commitment.low, commitment.high,
    )


def decode_certificate(payload: dict) -> Certificate:
    try:
        kind = payload.get("kind", POINT_KIND)
        if kind not in (POINT_KIND, RANGE_KIND):
            raise PublicationError("stored certificate has an unknown kind")
        low = payload.get("low")
        high = payload.get("high")
        certificate = Certificate(
            payload["campaign"],
            payload["evidence"],
            payload["number"],
            payload["reference"],
            payload["challenger"],
            threshold_value(payload["threshold"]),
            gain_value(payload["gain"]),
            kind,
            None if low is None else threshold_value(low),
            None if high is None else threshold_value(high),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PublicationError("stored certificate is invalid") from exc
    if certificate.gain < 0:
        raise PublicationError("stored certificate has a negative guarantee")
    if kind == RANGE_KIND:
        if certificate.low is None or certificate.high is None or certificate.low > certificate.high:
            raise PublicationError("stored range certificate has an invalid scope")
    return certificate


def corroborate(certificate: Certificate, evidence: Evidence) -> None:
    if certificate.campaign != evidence.campaign or certificate.evidence != evidence_identity(evidence):
        raise PublicationError("certificate does not identify the stored evidence")
    if (certificate.reference, certificate.challenger) != (evidence.reference.model, evidence.challenger.model):
        raise PublicationError("certificate names different models than the evaluation")
    if certificate.is_range:
        if not evidence.low <= certificate.scope_low <= certificate.scope_high <= evidence.high:
            raise PublicationError("certificate scope is outside the campaign limits")
        if certificate.threshold != evidence.anchor:
            raise PublicationError("certificate does not retain the campaign anchor")
    elif certificate.threshold != evidence.anchor:
        raise PublicationError("certificate does not match the campaign anchor")
